"""Image I/O and constant-frame-rate MP4 preparation for the web player."""

import base64
import io
import json
import math
import shutil
import subprocess
import time
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from . import integrity, tiles
from .config import MAX_IMAGE, WEIGHTS, InvalidInput
from .tracking import Tracker


def decode_image(raw: bytes):
    if not raw or len(raw) > MAX_IMAGE:
        raise InvalidInput("图片为空或超出 25 MiB")
    try:
        with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP", "BMP"]) as im:
            if im.width * im.height > 36_000_000 or max(im.size) > 12000:
                raise InvalidInput("图片尺寸过大，请缩小到 3600 万像素以内，长边不超过 12000")
        image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    except (OSError, cv2.error, Image.DecompressionBombError) as exc:
        raise InvalidInput("无法打开图片，请检查文件格式") from exc
    if image is None or min(image.shape[:2]) < 8:
        raise InvalidInput("图片损坏或尺寸过小")
    return image


def jpeg(image, edge=0, quality=94):
    h, w = image.shape[:2]
    if edge and max(h, w) > edge:
        scale = edge / max(h, w)
        image = cv2.resize(
            image, (max(1, round(w * scale)), max(1, round(h * scale))), interpolation=cv2.INTER_AREA
        )
    ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise InvalidInput("无法编码识别画面")
    return encoded.tobytes()


def thumbnail(image):
    return "data:image/jpeg;base64," + base64.b64encode(jpeg(image, 360, 95)).decode()


def video_capture(source: Path):
    with source.open("rb") as file:
        header = file.read(32)
    if not (
        header[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free")
        or header.startswith((b"RIFF", b"\x1a\x45\xdf\xa3"))
    ):
        raise InvalidInput("无法识别视频容器，请使用 MP4、MOV、WebM、MKV 或 AVI")
    cap = cv2.VideoCapture(str(source), cv2.CAP_FFMPEG)
    if not cap.isOpened():
        cap.release()
        raise InvalidInput("视频无法解码，请检查文件")
    return cap


def timing(cap):
    fps = cap.get(cv2.CAP_PROP_FPS)
    if not math.isfinite(fps) or not 1 <= fps <= 240:
        fps = 25.0
    count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    return fps, int(count) if math.isfinite(count) and 0 < count < 2**31 else 0


def check_size(frame):
    height, width = frame.shape[:2]
    if max(width, height) > 4096 or height * width > 4096 * 2160:
        raise InvalidInput("请使用 4K 以内的视频")


def seek_frame(cap, index):
    if index and not cap.set(cv2.CAP_PROP_POS_FRAMES, index):
        raise InvalidInput("无法定位到指定视频帧")
    ok, frame = cap.read()
    pos = cap.get(cv2.CAP_PROP_POS_FRAMES)
    if not ok or (index and (not math.isfinite(pos) or abs(pos - index - 1) > 0.5)):
        raise InvalidInput("无法读取指定视频帧，请检查视频或调整选段")
    check_size(frame)
    return frame


def segment_info(source, value):
    """Selected input range is zero-based and half-open. Never trust timing from the client."""
    if not isinstance(value, dict):
        raise InvalidInput("视频选段格式无效")
    start, end = value.get("start"), value.get("end")
    if type(start) is not int or type(end) is not int or not 0 <= start < end:
        raise InvalidInput("请按顺序选择视频首尾帧，至少保留一帧")
    cap = video_capture(source)
    try:
        fps, total = timing(cap)
        if not total or end > total:
            raise InvalidInput("选段超出原视频，或无法确定总帧数")
        return dict(start=start, end=end, total=total, fps=fps, offsetMs=round(start / fps * 1000))
    finally:
        cap.release()


@lru_cache(maxsize=4)
def supports_h264(exe):
    if not exe:
        return False
    try:
        probe = subprocess.run(
            [exe, "-hide_banner", "-encoders"],
            capture_output=True,
            timeout=5,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return b"libx264" in probe.stdout.split()
    except (OSError, subprocess.SubprocessError):
        return False


def ffmpeg_path():
    executable = shutil.which("ffmpeg")
    if supports_h264(executable):
        return executable
    try:
        import imageio_ffmpeg

        binary = imageio_ffmpeg.get_ffmpeg_exe()
        if supports_h264(binary):
            return binary
    except (ImportError, OSError, RuntimeError):
        pass
    return None


@contextmanager
def encoder(dest, width, height, fps):
    """Browser-playable H.264. Audio is excluded from review and redacted exports."""
    exe = ffmpeg_path()
    if not exe:
        raise InvalidInput("请安装支持 libx264 的 FFmpeg 并添加到 PATH")
    args = [
        exe,
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-video_size",
        f"{width}x{height}",
        "-r",
        str(fps),
        "-i",
        "pipe:0",
        "-vf",
        "pad=ceil(iw/2)*2:ceil(ih/2)*2",
        "-pix_fmt",
        "yuv420p",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "18",
        "-threads",
        "3",
        "-movflags",
        "+faststart",
        str(dest),
    ]
    proc = subprocess.Popen(
        args, stdin=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
    )
    try:
        yield proc.stdin
        proc.stdin.close()
        if proc.wait(timeout=90):
            raise InvalidInput("视频编码失败，请检查 FFmpeg 和磁盘空间")
    except (BrokenPipeError, subprocess.TimeoutExpired) as exc:
        raise InvalidInput("视频编码器无响应，请检查 FFmpeg") from exc
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if not proc.stdin.closed:
            try:
                proc.stdin.close()
            except OSError:
                pass


def still(source, index):
    """Decode the same constant-rate stream used by the player and its timeline."""
    cap = video_capture(source)
    try:
        if index and not cap.set(cv2.CAP_PROP_POS_FRAMES, index):
            raise InvalidInput("无法定位到指定视频帧")
        ok, frame = cap.read()
        if not ok or abs(cap.get(cv2.CAP_PROP_POS_FRAMES) - index - 1) > 0.5:
            raise InvalidInput("读取视频帧失败，请重新处理视频")
        return jpeg(frame, quality=98)
    finally:
        cap.release()


def process_video(source, out, engine, threshold, progress, plan=None, segment=None):
    cap = video_capture(source)
    try:
        fps, total = timing(cap)
        start = 0
        if segment:
            if total != segment["total"] or fps != segment["fps"]:
                raise InvalidInput("视频信息已变化，请重新选择时间段")
            start = segment["start"]
            total = segment["end"] - start
        frame = seek_frame(cap, start)
        h, w = frame.shape[:2]
        (out / "thumb.jpg").write_bytes(jpeg(frame, 420, 85))
        tracker = Tracker(fps)
        count = 0
        with encoder(out / "view.mp4", w, h, fps) as sink:
            while True:
                progress(count, total)
                if frame.shape[:2] != (h, w):
                    raise InvalidInput("视频分辨率发生变化，请先转为固定分辨率")
                readings, passes = tiles.analyze(
                    frame, engine, threshold, lambda *_: progress(count, total), False, plan
                )
                tracker.update(readings)
                sink.write(frame.tobytes())
                count += 1
                if segment and count == total:
                    break
                ok, frame = cap.read()
                if not ok:
                    break
        # A broken stream must not be reported as a complete redaction or analysis.
        if (segment and count != total) or (total > 0 and count < total - max(3, int(total * 0.02))):
            raise InvalidInput(f"视频在第 {count} 帧中断，请检查源文件")
        (out / "timeline.json").write_text(
            json.dumps(tracker.timeline, separators=(",", ":")), encoding="utf8"
        )
        for idx, variant, crop in tracker.alternatives():
            (out / f"variant-{idx}-{variant}.jpg").write_bytes(jpeg(crop, 500, 97))
        return dict(
            width=w + w % 2,
            height=h + h % 2,
            fps=fps,
            frames=count,
            duration=round(count / fps, 3),
            passes=passes,
        ), tracker.results()
    finally:
        cap.release()


def process(
    source: Path, out: Path, kind, engine, threshold, progress, enhanced=False, plan=None, segment=None
):
    start = time.perf_counter()
    out.mkdir(exist_ok=True, parents=True)
    progress(0, 0)
    if kind == "video":
        meta, readings = process_video(source, out, engine, threshold, progress, plan, segment)
    else:
        image = decode_image(source.read_bytes())
        height, width = image.shape[:2]
        (out / "thumb.jpg").write_bytes(jpeg(image, 420, 85))
        (out / "view.jpg").write_bytes(jpeg(image, quality=97))
        readings, passes = tiles.analyze(image, engine, threshold, progress, enhanced, plan)
        meta = dict(width=width, height=height, frames=1, passes=passes)
    for idx, r in enumerate(readings):
        (out / f"plate-{idx}.jpg").write_bytes(jpeg(r.crop, 500, 97))
    meta["mediaHashes"] = integrity.capture(
        source, out, kind == "video", readings, lambda: progress(meta["frames"], meta["frames"])
    )
    meta.update(
        device=engine.device, models=WEIGHTS, elapsed=round(1000 * (time.perf_counter() - start))
    )
    return meta, [r.info for r in readings]
