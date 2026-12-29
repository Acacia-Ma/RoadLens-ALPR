"""Compare local media against its original bytes. Legacy records may have no baseline."""

import hashlib
import json
import re
from pathlib import Path

from .config import InvalidInput


def digest(path: Path, tick=None):
    try:
        with path.open("rb") as stream:
            if not tick:
                return hashlib.file_digest(stream, "sha256").hexdigest()
            result = hashlib.sha256()
            while chunk := stream.read(4 * 1024**2):
                result.update(chunk)
                tick()
            return result.hexdigest()
    except OSError as exc:
        raise InvalidInput("无法读取媒体文件，请在「存储与备份」中检查文件") from exc


def capture(source, folder, video, readings, tick):
    # Only index names created by this processing run. Never enumerate a user's folder.
    names = ["thumb.jpg", "view.mp4" if video else "view.jpg"]
    if video:
        names.append("timeline.json")
    for idx, item in enumerate(readings):
        names.append(f"plate-{idx}.jpg")
        variants = item.info.get("variants", [])
        if len(variants) > 1:
            names.extend(f"variant-{idx}-{n}.jpg" for n in range(len(variants)))
    hashes = {"input": digest(source, tick)}
    for name in names:
        hashes["results/" + name] = digest(folder / name, tick)
    return hashes


def baselines(jobs):
    # Only look up names from the file manifest. Stored metadata never chooses a path.
    values = {}
    try:
        for job in jobs:
            hashes = json.loads(job["meta"]).get("mediaHashes", {})
            if not isinstance(hashes, dict) or any(
                not isinstance(value, str) or not re.fullmatch("[a-f0-9]{64}", value)
                for value in hashes.values()
            ):
                raise ValueError
            values[job["id"]] = hashes
    except (TypeError, ValueError, AttributeError) as exc:
        raise InvalidInput("任务中的文件摘要记录异常") from exc
    return values


def compare(name, actual, known):
    if name in known and actual != known[name]:
        raise InvalidInput(f"{name} 与识别时的内容不一致，请先核对文件或从可信备份恢复")


def verify_video(job, folder, tick=None):
    known = job.get("mediaHashes", {})
    if "results/view.mp4" in known:
        compare("results/view.mp4", digest(folder / "view.mp4", tick), known)


def read_result(job, folder, name):
    try:
        raw = (folder / name).read_bytes()
    except OSError as exc:
        raise InvalidInput("媒体文件缺失或无法读取，请检查任务文件") from exc
    known = job.get("mediaHashes", {})
    if "results/" + name in known:
        compare("results/" + name, hashlib.sha256(raw).hexdigest(), known)
    return raw
