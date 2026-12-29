"""Short-lived source previews and read-only checks against completed jobs."""

import base64
import hashlib
import re
import tempfile
import threading
import time
import uuid
from pathlib import Path

from . import backup, integrity, media, tiles
from .config import EXAMPLES, IMAGE_TYPES, MAX_IMAGE, MAX_VIDEO, VIDEO_TYPES, InvalidInput, StaleRecord


def source_type(name):
    ext = Path(name).suffix.lower()
    if ext not in IMAGE_TYPES | VIDEO_TYPES:
        raise InvalidInput("请先选择支持的图片或视频")
    return "video" if ext in VIDEO_TYPES else "image"


def fingerprint(stream, kind, target=None):
    limit = MAX_VIDEO if kind == "video" else MAX_IMAGE
    size = 0
    digest = hashlib.sha256()
    while chunk := stream.read(1024**2):
        size += len(chunk)
        if size > limit:
            raise InvalidInput(f"文件超过 {limit // 1024**2} MiB")
        digest.update(chunk)
        if target is not None:
            target.write(chunk)
    if not size:
        raise InvalidInput("文件为空")
    return size, digest.hexdigest()


def matches(queue, upload):
    """Compare the current bytes too. Never skip a file solely on an old digest."""
    size, sha = fingerprint(upload.stream, source_type(upload.filename))
    with queue.catalog.db() as db:
        rows = list(
            db.execute(
                """SELECT id, name, created, json_extract(meta,'$.mediaHashes.input') AS sha,
                      json_extract(meta,'$.segment.start') AS first,
                      json_extract(meta,'$.segment.end') AS last
               FROM jobs WHERE state='done' AND sample IS NULL AND size=?
                 AND id NOT IN (SELECT job FROM trash)
               ORDER BY created DESC,rowid DESC""",
                (size,),
            )
        )
    found, unavailable = [], 0
    for row in rows:
        if row["sha"] and row["sha"] != sha:
            continue
        try:
            src = queue.path / row["id"] / "input"
            if src.resolve() != queue.path.resolve() / row["id"] / "input":
                raise InvalidInput("路径异常")
            current = integrity.digest(src)
            if current == sha:
                found.append(
                    dict(
                        id=row["id"],
                        name=row["name"],
                        created=row["created"],
                        start=row["first"],
                        end=row["last"],
                    )
                )
            elif row["sha"]:
                unavailable += 1
        except (InvalidInput, OSError, RuntimeError):
            unavailable += 1
    return dict(matches=found, unavailable=unavailable)


def inspect(path, kind, index):
    if type(index) is not int or index < 0:
        raise InvalidInput("请选择有效的预览帧")
    if kind == "video":
        cap = media.video_capture(path)
        try:
            fps, frames = media.timing(cap)
            if index and index >= frames:
                raise InvalidInput("预览帧超过视频长度")
            image = media.seek_frame(cap, index)
        finally:
            cap.release()
    else:
        if index:
            raise InvalidInput("静态图片只有一帧")
        fps, frames = None, 1
        image = media.decode_image(path.read_bytes())
    h, w = image.shape[:2]
    return image, dict(kind=kind, width=w, height=h, fps=fps, frames=frames, index=index)


def show(image):
    raw = media.jpeg(image, 1280, 90)
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")


def overview(path, start, end):
    """Sample a bounded number of frames. Decode one at a time without running the model."""
    if type(start) is not int or type(end) is not int or not 0 <= start < end:
        raise InvalidInput("预览范围需要有效的首尾帧")
    cap = media.video_capture(path)
    try:
        _, total = media.timing(cap)
        if not total or end > total:
            raise InvalidInput("预览范围超过原视频长度")
        count = min(6, end - start)
        step = (end - start - 1) / max(count - 1, 1)
        rows = []
        for n in range(count):
            index = start + round(step * n)
            image = media.seek_frame(cap, index)
            raw = media.jpeg(image, 224, 81)
            rows.append(
                dict(
                    index=index, image="data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")
                )
            )
        return dict(start=start, end=end, rows=rows)
    finally:
        cap.release()


def result(image, engine, confidence, enhanced, plan, compact):
    start = time.perf_counter()
    items, passes = tiles.analyze(image, engine, confidence, lambda *_: None, enhanced, plan)
    elapsed = round((time.perf_counter() - start) * 1000)
    return dict(
        elapsed=elapsed,
        passes=passes,
        threshold=confidence,
        plates=[
            dict(
                item.info,
                idx=i,
                decision="pending",
                crop=media.thumbnail(item.crop) if not compact or i < 4 else None,
            )
            for i, item in enumerate(items)
        ],
    )


def compare(image, engine, confidence, enhanced, plan, compact=False):
    if type(enhanced) is not bool:
        raise InvalidInput("分区识别选项无效")
    cold = getattr(engine, "state", "ready") != "ready"
    before = result(image, engine, 0.30, False, None, compact)
    reused = not enhanced and not plan and confidence == 0.30
    after = before if reused else result(image, engine, confidence, enhanced, plan, compact)
    return dict(before=before, after=after, device=engine.device, reused=reused, cold=cold)


class Previews:
    """Only server-generated IDs can address these copies. One decoder at a time."""

    ttl = 15 * 60
    capacity = 4
    marker = ".roadlens-preview-v1"

    def __init__(self, queue):
        self.queue = queue
        self.lock = threading.RLock()
        self.files = {}
        self.timer = None

    def recover(self):
        """After an interrupted process, release only our own marked, private scratch files."""
        root = self.queue.path.parent.resolve()
        with self.lock:
            active = {entry["path"].parent.resolve() for entry in self.files.values()}
            for folder in root.glob("preview-*"):
                if folder in active or not re.fullmatch(r"preview-[a-z0-9_]{8}", folder.name):
                    continue
                try:
                    if folder.resolve(strict=True) != folder or not folder.is_dir():
                        continue
                    tag = folder / self.marker
                    source = folder / "source"
                    contents = set(folder.iterdir())
                    if tag not in contents or contents - {source, tag}:
                        continue
                    if any(
                        p.resolve(strict=True) != p or not p.is_file() or p.stat().st_nlink != 1
                        for p in contents
                    ):
                        continue
                    if tag.stat().st_size != len(folder.name) or tag.read_bytes() != folder.name.encode(
                        "ascii"
                    ):
                        continue
                    source.unlink(missing_ok=True)
                    tag.unlink()
                    folder.rmdir()
                except (OSError, RuntimeError):
                    # A file in use can be retried on the next launch.
                    continue

    def _release(self, key):
        if key in self.files:
            try:
                self.files.pop(key)["dir"].cleanup()
            except OSError:
                # recover() handles marked preview directories on the next launch.
                pass
        if not self.files and self.timer:
            self.timer.cancel()
            self.timer = None

    def close(self, key=None):
        with self.lock:
            for item in [key] if key is not None else list(self.files):
                self._release(item)

    def _sweep(self):
        with self.lock:
            self.timer = None
            for key, entry in list(self.files.items()):
                if entry["until"] <= time.monotonic():
                    self._release(key)
            self._schedule()

    def _schedule(self):
        if self.files and self.timer is None:
            delay = min(e["until"] for e in self.files.values()) - time.monotonic()
            self.timer = threading.Timer(max(0.2, delay), self._sweep)
            self.timer.daemon = True
            self.timer.start()

    def _stage(self, stream, kind, expected, index):
        if self.queue.stopping.is_set() or len(self.files) >= self.capacity:
            raise StaleRecord("预览区暂时不可用，请先关闭其他预览窗口")
        temp = tempfile.TemporaryDirectory(prefix="preview-", dir=self.queue.path.parent)
        path = Path(temp.name) / "source"
        try:
            (path.parent / self.marker).write_bytes(path.parent.name.encode("ascii"))
            with path.open("xb") as target:
                _, digest = fingerprint(stream, kind, target)
            integrity.compare("input", digest, expected)
            image, meta = inspect(path, kind, index)
            key = uuid.uuid4().hex
            data = dict(meta, id=key, image=show(image))
        except Exception:
            temp.cleanup()
            raise
        self.files[key] = dict(dir=temp, path=path, kind=kind, until=time.monotonic() + self.ttl)
        self._schedule()
        return data

    def open(self, upload=None, job=None, index=0):
        with self.lock:
            if upload:
                return self._stage(upload.stream, source_type(upload.filename), {}, 0)
            if not isinstance(job, str):
                raise InvalidInput("请先选择试算素材")
            data = self.queue.catalog.get(job, False)
            if data["state"] not in ("done", "cancelled", "failed"):
                raise StaleRecord("请先等待原任务结束")
            backup.inspect_media(self.queue.path.parent.resolve(), f"jobs/{job}/input", data["size"])
            with (self.queue.path / job / "input").open("rb") as stream:
                return self._stage(
                    stream, source_type(data["name"]), data.get("mediaHashes", {}), index
                )

    def trial(self, data, confidence, plan):
        """A single read-only step in a comparison run. No task, cache or review writes."""
        with self.lock:
            key, slug = data.get("job"), data.get("sample")
            known = {}
            if isinstance(key, str) and slug is None:
                job = self.queue.catalog.get(key, False)
                if job["sample"] or job["state"] != "done" or job["kind"] not in ("image", "camera"):
                    raise StaleRecord("只能试算已完成的正式图片或相机快照")
                known = job.get("mediaHashes", {})
                backup.inspect_media(self.queue.path.parent.resolve(), f"jobs/{key}/input", job["size"])
                path = self.queue.path / key / "input"
            elif (
                key is None
                and isinstance(slug, str)
                and slug in EXAMPLES
                and EXAMPLES[slug].kind == "image"
            ):
                path = EXAMPLES[slug].path
            else:
                raise InvalidInput("请选择单张图片作为试算来源")
            try:
                with path.open("rb") as stream:
                    raw = stream.read(MAX_IMAGE + 1)
            except OSError:
                raise InvalidInput("无法读取试算素材，请检查源文件") from None
            digest = hashlib.sha256(raw).hexdigest()
            integrity.compare("input", digest, known)
            image = media.decode_image(raw)
            output = compare(
                image, self.queue.engine, confidence, data.get("enhanced", False), plan, True
            )
            return dict(output, digest=digest)

    def _entry(self, key):
        entry = self.files.get(key)
        if not entry or entry["until"] <= time.monotonic():
            self._release(key)
            raise StaleRecord("预览已过期，请重新打开")
        return entry

    def strip(self, key, start, end):
        with self.lock:
            entry = self._entry(key)
            if entry["kind"] != "video":
                raise InvalidInput("只有视频支持多帧预览")
            result = overview(entry["path"], start, end)
            entry["until"] = time.monotonic() + self.ttl
            return result

    def read(self, key, index, confidence=None, enhanced=False, plan=None):
        with self.lock:
            entry = self._entry(key)
            image, meta = inspect(entry["path"], entry["kind"], index)
            entry["until"] = time.monotonic() + self.ttl
            if confidence is None:
                return dict(meta, image=show(image))
            if type(enhanced) is not bool:
                raise InvalidInput("分区识别选项无效")
            use_tiles = enhanced and meta["kind"] == "image"
            output = compare(image, self.queue.engine, confidence, use_tiles, plan)
            entry["until"] = time.monotonic() + self.ttl
            return dict(index=index, **output)
