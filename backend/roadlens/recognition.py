"""Local adapter for the supplied YOLO26 plate pose + plate_rec_color pair."""

import hashlib
import logging
import os
import threading
from dataclasses import dataclass
from functools import cached_property

import cv2
import numpy as np

from .config import MODELS, WEIGHTS, InvalidInput

log = logging.getLogger(__name__)


@dataclass
class Reading:
    info: dict
    crop: np.ndarray


def rectify(image, points):
    """Rectify the four plate corners before OCR, as in the supplied runtime."""
    xy = np.asarray(points[:4], dtype=np.float32)
    if xy.shape != (4, 2) or not np.isfinite(xy).all():
        return None
    sums = xy.sum(axis=1)
    diff = xy[:, 1] - xy[:, 0]
    indices = [sums.argmin(), diff.argmin(), sums.argmax(), diff.argmax()]
    if len(set(indices)) < 4:
        # A foreshortened plate may have the same extreme on two axes.
        if not cv2.isContourConvex(xy):
            return None
        corners = xy
    else:
        corners = xy[indices]
    return warp_corners(image, corners)


def warp_corners(image, corners):
    """Preserve user-selected TL, TR, BR, BL order, including a tilted plate."""
    tl, tr, br, bl = corners
    w = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
    h = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
    if min(w, h) < 3 or max(w, h) > max(image.shape[:2]) * 2:
        return None
    target = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
    return cv2.warpPerspective(image, cv2.getPerspectiveTransform(corners, target), (w, h))


def needs_attention(info):
    reasons = []
    if not 7 <= len(info["number"]) <= 8:
        reasons.append("号码长度异常")
    if info["score"] is not None and info["score"] < 0.7:
        reasons.append("检测分数较低")
    if min(info["chars"], default=0) < 0.8:
        reasons.append("字符不清晰")
    if len(info.get("variants", [])) > 1:
        reasons.append("多帧读数不一致")
    if 0 < info.get("hits", 0) < 3:
        reasons.append("出现帧数较少")
    return reasons


class Engine:
    def __init__(self, root, device="auto", model_folder=MODELS):
        self.folder = model_folder
        self.requested = device
        self.device = ""
        self.device_name = ""
        self.state = "idle"
        self.error = ""
        self._lock = threading.Lock()
        cache = root / "model-cache"
        cache.mkdir(parents=True, exist_ok=True)
        os.environ["YOLO_CONFIG_DIR"] = str(cache)
        os.environ["YOLO_OFFLINE"] = "true"
        os.environ["YOLO_AUTOINSTALL"] = "false"

    @cached_property
    def checks(self):
        result = {}
        for name, expected in WEIGHTS.items():
            try:
                with (self.folder / name).open("rb") as file:
                    digest = hashlib.file_digest(file, "sha256").hexdigest()
            except OSError:
                digest = ""
            result[name] = {"valid": digest == expected, "digest": digest}
        return result

    def status(self):
        return dict(
            state=self.state,
            device=self.device,
            hardware=self.device_name,
            requested=self.requested,
            error=self.error,
            weights=self.checks,
        )

    def _load(self):
        if self.state == "ready":
            return
        self.state = "loading"
        try:
            for name, check in self.checks.items():
                if not check["valid"]:
                    raise InvalidInput(f"模型缺失或校验不匹配，请恢复 backend/model/{name}")
            import torch
            from plate_recognition.plate_rec import init_model
            from ultralytics import YOLO

            target = self.requested
            if target == "auto":
                target = "cuda:0" if torch.cuda.is_available() else "cpu"
            if target.startswith("cuda") and not torch.cuda.is_available():
                raise InvalidInput("CUDA 不可用，请改用 auto 或 cpu")
            device = torch.device(target)
            self.device_name = torch.cuda.get_device_name(device) if device.type == "cuda" else "CPU"
            if device.type == "cpu":
                torch.set_num_threads(min(8, os.cpu_count() or 1))
            net = YOLO(str(self.folder / "yolo26s-plate-detect.pt"))
            net.to(target)
            net.eval()
            self.ocr = init_model(device, str(self.folder / "plate_rec_color.pth"), is_color=True)
            self.detector = net
            self.device = str(device)
            self.state, self.error = "ready", ""
        except Exception as exc:
            self.state = "error"
            self.error = str(exc) if isinstance(exc, InvalidInput) else "模型加载失败，请检查运行环境"
            log.exception("Loading the detector and OCR network failed")
            raise InvalidInput(self.error) from exc

    def _recognize(self, crop, double, coords, points, score):
        from plate_recognition.double_plate_split_merge import get_split_merge
        from plate_recognition.plate_rec import get_plate_result

        if min(crop.shape[:2]) < 3:
            # Retain even unreadable boxes for privacy exports.
            text, probs, color, color_score = "", [], "未知", 0
        else:
            region = get_split_merge(crop) if double else crop
            text, probs, color, color_score = get_plate_result(
                region, self.device, self.ocr, is_color=True
            )
        info = dict(
            number=text,
            color=color,
            layout="双层" if double else "单层",
            score=score,
            ocr=round(float(np.mean(probs)), 5) if len(probs) else 0,
            chars=[round(float(p), 5) for p in probs],
            colorScore=round(float(color_score), 5),
            box=coords,
            points=points,
        )
        info["reasons"] = needs_attention(info)
        return Reading(info, crop)

    def read_region(self, image, points, coords, layout):
        crop = warp_corners(image, np.float32(points))
        if crop is None:
            raise InvalidInput("选区太小，请放大后重新框选")
        with self._lock:
            self._load()
            return self._recognize(crop, layout == "双层", coords, points, None)

    def read(self, image, threshold):
        # Ultralytics' predictor mutates its argument cache. Camera and queue share it.
        with self._lock:
            self._load()
            frame = self.detector(image, conf=threshold, iou=0.5, verbose=False, device=self.device)[
                0
            ].cpu()
            if frame.boxes is None or not len(frame.boxes):
                return []
            if frame.keypoints is None:
                raise InvalidInput("模型未输出车牌四角关键点")
            readings = []
            for box, kpts in zip(frame.boxes, frame.keypoints.xy.numpy()):
                coords = box.xyxy[0].numpy().astype(int).tolist()
                x1, y1, x2, y2 = coords
                if x2 <= x1 or y2 <= y1:
                    continue
                points = kpts[:4].astype(int).tolist()
                crop = rectify(image, points)
                if crop is None:
                    crop = image[max(0, y1) : y2, max(0, x1) : x2]
                double = int(box.cls.item()) == 1
                readings.append(
                    self._recognize(crop, double, coords, points, round(box.conf.item(), 5))
                )
            return sorted(readings, key=lambda p: p.info["box"][0])
