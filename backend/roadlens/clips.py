"""Frame-bounded event clips from the existing, silent playback video."""

import tempfile
from collections import defaultdict
from pathlib import Path

from . import exports, integrity
from .config import InvalidInput, StaleRecord


def interval(job, raw):
    """Convert the half-open, zero-based API interval to a verified tuple."""
    if job["kind"] != "video" or job["state"] != "done" or not isinstance(raw, dict):
        raise InvalidInput("仅已完成的视频支持剪辑")
    start, end = raw.get("start"), raw.get("end")
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= job["frames"]:
        raise InvalidInput("请设置有效的起止帧，片段至少包含一帧")
    checks = raw.get("tracks", [])
    if not isinstance(checks, list) or len(checks) > 100:
        raise InvalidInput("片段的轨迹信息无效")
    for entry in checks:
        if not isinstance(entry, list) or len(entry) != 2 or not all(type(v) is int for v in entry):
            raise InvalidInput("片段的轨迹信息无效")
        idx, version = entry
        if not 0 <= idx < len(job["plates"]):
            raise StaleRecord("轨迹已变化，请重新分析")
        plate = job["plates"][idx]
        if plate["decision"] == "ignored" or plate["version"] != version:
            raise StaleRecord("车牌已经重新复核，请重新分析")
        if start > plate.get("last", job["frames"] - 1) or end <= plate.get("first", 0):
            raise InvalidInput("片段没有包含指定轨迹")
    return start, end


def plan(queue, rows, mode):
    if mode not in ("redacted", "annotated"):
        raise InvalidInput("请选择遮挡或标注片段")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 100:
        raise InvalidInput("每次请选择 1 至 100 个片段")
    jobs, spans = {}, defaultdict(list)
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise InvalidInput("请选择已保存的视频")
        key = row["id"]
        if key not in jobs:
            if key in queue.bundles.busy:
                raise StaleRecord("任务正在导出，请稍后再试")
            job = queue.catalog.get(key, False)
            if job["sample"]:
                raise StaleRecord("批量剪辑前请先保存示例")
            jobs[key] = job
        start, end = interval(jobs[key], row)
        spans[key].append((i, start, end))
    return list(jobs.values()), dict(spans)


def write(archive, jobs, spans, root, mask, progress):
    # Use a single timeline per input file. Do not put plate numbers, source names
    # or a catalog in the ZIP. The clip numbers match the separately exported CSV.
    total = sum(end - start for parts in spans.values() for _, start, end in parts)
    finished = 0
    with tempfile.TemporaryDirectory(dir=root) as temp:
        target = Path(temp) / "clip.mp4"
        for job in jobs:
            progress(0, finished / total)
            folder = root / "jobs" / job["id"] / "results"
            timeline = exports.timeline(folder, job)
            integrity.verify_video(job, folder, lambda: progress(0, finished / total))
            for i, start, end in spans[job["id"]]:

                def step(pos, _total, offset=finished):
                    progress(0, (offset + pos) / total)

                exports.render_video(
                    job, folder, mask, target, progress=step, span=(start, end), frames=timeline
                )
                finished += end - start
                progress(0, finished / total)
                archive.write(target, f"clip-{i:03d}.mp4")
