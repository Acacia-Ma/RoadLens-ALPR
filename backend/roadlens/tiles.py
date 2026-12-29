"""Keep full-frame detection and optionally scan tiles or a selected view a second time."""

import json

import cv2
import numpy as np

from .config import InvalidInput
from .recognition import Reading


def strategy(value):
    """A focus rectangle uses normalized integer coordinates, independent of resolution."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, RecursionError):
            raise InvalidInput("识别方案格式错误") from None
    if not isinstance(value, dict) or set(value) - {"light", "focus"}:
        raise InvalidInput("识别方案参数无效")
    light = value.get("light", False)
    if type(light) is not bool:
        raise InvalidInput("暗光增强选项无效")
    result = {"light": True} if light else {}
    box = value.get("focus")
    if box is not None:
        if (
            not isinstance(box, list)
            or len(box) != 4
            or any(type(n) is not int or not 0 <= n <= 10000 for n in box)
            or box[2] - box[0] < 500
            or box[3] - box[1] < 500
        ):
            raise InvalidInput("请在画面内选择重点区域，宽高均需达到画面的 5%")
        result["focus"] = box
    return result


def focus_rect(strategy, width, height):
    if "focus" not in strategy:
        return (0, 0, width, height)
    x, y, right, bottom = strategy["focus"]
    rect = (
        x * width // 10000,
        y * height // 10000,
        (right * width + 9999) // 10000,
        (bottom * height + 9999) // 10000,
    )
    if min(rect[2] - rect[0], rect[3] - rect[1]) < 8:
        raise InvalidInput("重点区域过小，宽高至少为 8 像素")
    return rect


def illuminate(image):
    # Lift shadows on luminance only. Keep the original pixels for playback and export.
    ycc = cv2.cvtColor(image, cv2.COLOR_BGR2YCrCb)
    y = ycc[:, :, 0]
    curve = np.rint(255 * (np.arange(256) / 255.0) ** 0.65).astype(np.uint8)
    lifted = cv2.LUT(y, curve)
    contrast = cv2.createCLAHE(clipLimit=2, tileGridSize=(8, 8)).apply(lifted)
    ycc[:, :, 0] = cv2.addWeighted(lifted, 0.55, contrast, 0.45, 0)
    return cv2.cvtColor(ycc, cv2.COLOR_YCrCb2BGR)


def coverage(a, b):
    width = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    height = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    intersection = width * height
    first = (a[2] - a[0]) * (a[3] - a[1])
    second = (b[2] - b[0]) * (b[3] - b[1])
    return (
        intersection / max(1, first + second - intersection),
        intersection / max(1, min(first, second)),
    )


def tiles(width, height):
    """Each internal seam is covered by overlapping views on both sides."""
    yield 0, 0, width, height
    if max(width, height) < 480:
        return

    def ranges(length):
        if length < 280:
            return [(0, length)]
        span = round(length * 0.62)
        return [(0, span), (length - span, length)]

    for x1, x2 in ranges(width):
        for y1, y2 in ranges(height):
            yield x1, y1, x2, y2


def analyze(image, engine, threshold, progress, enhanced=True, plan=None):
    if not enhanced and not plan:
        return engine.read(image, threshold), 1
    height, width = image.shape[:2]
    full = (0, 0, width, height)
    views = [(full, "full")]
    if enhanced:
        views.extend((rect, "tile") for rect in tiles(width, height) if rect != full)
    if plan:
        rect = focus_rect(plan, width, height)
        if plan.get("light"):
            views.append((rect, "focus-light" if "focus" in plan else "light"))
        elif all(rect != other for other, _ in views):
            views.append((rect, "focus"))
    candidates = []
    for step, ((x1, y1, x2, y2), method) in enumerate(views):
        progress(step, len(views))
        region = np.ascontiguousarray(image[y1:y2, x1:x2])
        if method in ("light", "focus-light"):
            region = illuminate(region)
        for reading in engine.read(region, threshold):
            info = reading.info
            left, top, right, bottom = info["box"]
            cut = (
                (x1 and left <= 2)
                or (y1 and top <= 2)
                or (x2 < width and right >= x2 - x1 - 2)
                or (y2 < height and bottom >= y2 - y1 - 2)
            )
            rank = (not cut, 7 <= len(info["number"]) <= 8, info["score"] * (0.4 + 0.6 * info["ocr"]))
            translated = dict(
                info,
                method=method,
                box=[left + x1, top + y1, right + x1, bottom + y1],
                points=[[x + x1, y + y1] for x, y in info["points"]],
                window=[x1, y1, x2, y2],
            )
            candidates.append((rank, Reading(translated, reading.crop)))
    chosen = []
    for _, reading in sorted(candidates, key=lambda pair: pair[0], reverse=True):
        box = reading.info["box"]
        for existing in chosen:
            iou, fraction = coverage(box, existing.info["box"])
            if iou >= 0.38 or fraction >= 0.75:
                # Keep a union of the overlapping detections for redaction.
                other = existing.info.get("maskBox", existing.info["box"])
                existing.info["maskBox"] = [
                    min(box[0], other[0]),
                    min(box[1], other[1]),
                    max(box[2], other[2]),
                    max(box[3], other[3]),
                ]
                break
        else:
            chosen.append(reading)
    return sorted(chosen, key=lambda r: r.info["box"][0]), len(views)
