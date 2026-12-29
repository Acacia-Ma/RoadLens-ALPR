"""Render current reviewed labels, or conceal *all* boxes, including ignored ones."""

import json
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import integrity
from .config import FONTS, InvalidInput
from .media import encoder, jpeg, video_capture


@lru_cache(maxsize=32)
def font(size):
    face = ImageFont.truetype(str(FONTS / "NotoSansSC.ttf"), size)
    # The variable font defaults to Thin. Use a legible label weight at video resolution.
    face.set_variation_by_axes([500])
    return face


def mask_bounds(box, width, height):
    x1, y1, x2, y2 = box
    dx = max(5, round((x2 - x1) * 0.15))
    dy = max(5, round((y2 - y1) * 0.35))
    return max(0, x1 - dx), max(0, y1 - dy), min(width, x2 + dx), min(height, y2 + dy)


def extra_regions(raw, width, height):
    """Only integer, in-frame rectangles drawn by the user for this download."""
    if not isinstance(raw, list) or len(raw) > 50:
        raise InvalidInput("最多补充 50 个遮挡区域")
    for region in raw:
        if (
            not isinstance(region, list)
            or len(region) != 4
            or any(type(coord) is not int for coord in region)
        ):
            raise InvalidInput("遮挡区域格式无效")
        x1, y1, x2, y2 = region
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise InvalidInput("遮挡区域超出画面")
    return raw


def render(frame, boxes, plates, mask, regions=()):
    if not boxes and not regions:
        return frame
    height, width = frame.shape[:2]
    if mask:
        hidden = frame.copy()
        for _, *box in boxes:
            x1, y1, x2, y2 = mask_bounds(box, width, height)
            hidden[y1:y2, x1:x2] = 22
        for x1, y1, x2, y2 in regions:
            hidden[y1:y2, x1:x2] = 22
        return hidden
    image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(image)
    size = max(14, min(42, int(height / 35)))
    face = font(size)
    pad = max(4, size // 4)
    line = max(2, size // 8)
    for i, x1, y1, x2, y2 in boxes:
        plate = plates[i]
        if plate["decision"] == "ignored":
            continue
        text = plate["number"] or "未识别"
        color = "#ff702d"
        box = [max(0, x1 - pad), max(0, y1 - pad), min(width, x2 + pad), min(height, y2 + pad)]
        draw.rectangle(box, outline=color, width=line)
        left, top, right, bottom = draw.textbbox((0, 0), text, font=face)
        w, h = right - left + pad * 3, bottom - top + pad * 2
        x = max(0, min(box[0], width - w))
        y = box[1] - h if box[1] >= h else max(0, min(box[3], height - h))
        draw.rectangle([x, y, x + w, y + h], fill="#17212a")
        draw.rectangle([x, y, x + line, y + h], fill=color)
        draw.text((x + pad * 1.5 - left, y + pad - top), text, font=face, fill="white")
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)


def timeline(folder: Path, job, *, raw=False):
    """Do not emit an unmasked frame if a track was lost from the saved timeline."""
    content = integrity.read_result(job, folder, "timeline.json")
    try:
        frames = json.loads(content)
    except (ValueError, RecursionError) as exc:
        raise InvalidInput("无法读取轨迹，请重新识别这段视频") from exc
    if not isinstance(frames, list) or len(frames) != job["frames"]:
        raise InvalidInput("轨迹与视频长度不一致，无法使用这段视频")
    if not job.get("mediaHashes", {}).get("results/timeline.json"):
        # Original trackers also filled every gap for masking. Check older files
        # against the catalog before trusting their coordinates, including ignored tracks.
        validate_boxes(job, frames)
    return content if raw else frames


def validate_boxes(job, frames):
    plates = job["plates"]
    first = [p.get("first") for p in plates]
    last = [p.get("last") for p in plates]
    error = "视频轨迹缺失或位置异常，请重新识别"
    if any(
        type(a) is not int or type(b) is not int or not 0 <= a <= b < len(frames)
        for a, b in zip(first, last)
    ):
        raise InvalidInput(error)
    for n, row in enumerate(frames):
        if not isinstance(row, list):
            raise InvalidInput(error)
        for box in row:
            if not isinstance(box, list) or len(box) != 5 or any(type(v) is not int for v in box):
                raise InvalidInput(error)
            idx, x, y, r, b = box
            if not (
                0 <= idx < len(first)
                and first[idx] == n <= last[idx]
                and 0 <= x < r <= job["width"]
                and 0 <= y < b <= job["height"]
            ):
                raise InvalidInput(error)
            first[idx] += 1
    if any(a != b + 1 for a, b in zip(first, last)):
        raise InvalidInput(error)


def render_image(job, folder, mask, regions=()):
    source = np.frombuffer(integrity.read_result(job, folder, "view.jpg"), np.uint8)
    frame = cv2.imdecode(source, cv2.IMREAD_COLOR)
    positions = [[p["idx"], *(p.get("maskBox", p["box"]) if mask else p["box"])] for p in job["plates"]]
    return jpeg(render(frame, positions, job["plates"], mask, regions), quality=97)


def render_video(job, folder, mask, target, regions=(), progress=None, *, span=None, frames=None):
    if frames is None:
        frames = timeline(folder, job)
        integrity.verify_video(job, folder, (lambda: progress(0, 1)) if progress else None)
    if len(frames) != job["frames"]:
        raise InvalidInput("轨迹与视频长度不一致，无法导出")
    start, end = span or (0, len(frames))
    if not 0 <= start < end <= len(frames):
        raise InvalidInput("视频片段范围无效")
    cap = video_capture(folder / "view.mp4")
    try:
        if start and not cap.set(cv2.CAP_PROP_POS_FRAMES, start):
            raise InvalidInput("无法定位到片段起点")
        with encoder(target, job["width"], job["height"], job["fps"]) as sink:
            for i in range(start, end):
                if progress:
                    progress(i - start, end - start)
                ok, frame = cap.read()
                if not ok or (
                    i == start and span and abs(cap.get(cv2.CAP_PROP_POS_FRAMES) - i - 1) > 0.5
                ):
                    raise InvalidInput("画面不完整或起始帧定位失败，无法导出视频")
                if frame.shape[:2] != (job["height"], job["width"]):
                    raise InvalidInput("画面尺寸与记录不一致，无法导出")
                sink.write(render(frame, frames[i], job["plates"], mask, regions).tobytes())
    finally:
        cap.release()
