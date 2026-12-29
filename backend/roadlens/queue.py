"""One durable inference queue per local workspace."""

import io
import logging
import re
import shutil
import threading
import time
import uuid
from pathlib import Path

from . import integrity, media, tiles
from .bundles import Bundles
from .config import (
    EXAMPLES,
    IMAGE_TYPES,
    MAX_IMAGE,
    MAX_VIDEO,
    VIDEO_TYPES,
    WEIGHTS,
    Interrupted,
    InvalidInput,
    StaleRecord,
)
from .inbox import Inbox
from .previews import Previews
from .repository import Catalog

log = logging.getLogger(__name__)
KEEP = object()


def threshold(value):
    if isinstance(value, bool):
        raise InvalidInput("检测阈值必须为数字")
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        raise InvalidInput("检测阈值必须为数字") from None
    if not 0.05 <= result <= 0.95:
        raise InvalidInput("检测阈值应为 5% 至 95%")
    return result


class JobQueue:
    def __init__(self, root, engine):
        self.path = root / "jobs"
        self.path.mkdir(parents=True, exist_ok=True)
        self.catalog = Catalog(root)
        self.engine = engine
        self.signal = threading.Event()
        self.stopping = threading.Event()
        self.unpaused = threading.Event()
        self.unpaused.set()
        self.held = None
        self.mutex = threading.RLock()
        self.bundles = Bundles(self)
        self.previews = Previews(self)
        self.inbox = Inbox(self)
        self.worker = threading.Thread(target=self.run, name="recognition", daemon=True)

    def start(self):
        self.previews.recover()
        self.catalog.resume()
        self.worker.start()
        self.inbox.worker.start()

    def shutdown(self):
        self.stopping.set()
        self.unpaused.set()
        self.signal.set()
        self.inbox.signal.set()
        if self.inbox.worker.is_alive():
            self.inbox.worker.join(timeout=10)
        self.bundles.shutdown()
        self.previews.close()
        if self.worker.is_alive():
            self.worker.join(timeout=10)

    def pulse(self):
        return dict(
            self.catalog.pulse(),
            paused=not self.unpaused.is_set(),
            held=self.held,
        )

    def schedule(self, data):
        with self.mutex:
            if set(data) == {"paused"} and type(data["paused"]) is bool:
                if data["paused"]:
                    self.unpaused.clear()
                else:
                    self.unpaused.set()
            elif set(data) == {"next"} and isinstance(data["next"], str):
                self.catalog.promote(data["next"])
            else:
                raise InvalidInput("请指定暂停、继续或优先处理的任务")
            self.signal.set()
            return self.pulse()

    def example(self, slug):
        item = EXAMPLES.get(slug)
        if not item or not item.path.exists():
            raise KeyError("示例文件不存在")
        with self.mutex:
            key = self.catalog.find_example(slug)
            if key:
                job = self.catalog.get(key)
                obsolete = any(
                    "frame" not in opt for plate in job["plates"] for opt in plate.get("variants", [])
                )
                obsolete = obsolete or (job["state"] == "done" and job.get("models") != WEIGHTS)
                if not obsolete:
                    return job
                # Only invalidate disposable example cache, never saved tasks.
                self.remove([key])
            with item.path.open("rb") as stream:
                return self.add(stream, item.title + item.path.suffix, 0.30, sample=slug)

    def add(
        self,
        stream,
        name,
        confidence,
        *,
        batch="",
        sample=None,
        camera=False,
        enhanced=False,
        context=None,
        frame_source=None,
        receipt=None,
        plan=None,
        segment=None,
        expected=None,
    ):
        name = Path(name.replace("\\", "/")).name.strip()[:220]
        extension = Path(name).suffix.lower()
        if extension not in IMAGE_TYPES | VIDEO_TYPES or (camera and extension not in IMAGE_TYPES):
            raise InvalidInput("请选择 JPG、PNG、WebP、BMP 图片或 MP4、MOV、AVI、MKV、WebM 视频")
        kind = "video" if extension in VIDEO_TYPES else ("camera" if camera else "image")
        if segment is not None and kind != "video":
            raise InvalidInput("只有视频可以设置选段")
        config = tiles.strategy(plan) if plan is not None else {}
        limit = MAX_VIDEO if kind == "video" else MAX_IMAGE
        value = threshold(confidence)
        key = uuid.uuid4().hex
        folder = self.path / key
        folder.mkdir()
        try:
            size = 0
            with (folder / "input").open("xb") as dest:
                while chunk := stream.read(1024 * 1024):
                    size += len(chunk)
                    if size > limit:
                        raise InvalidInput(f"单个文件不能超过 {limit // 1024**2} MiB")
                    dest.write(chunk)
            if not size:
                raise InvalidInput("空文件无法识别")
            if expected:
                integrity.compare("input", integrity.digest(folder / "input"), expected)
            options = {"enhanced": bool(enhanced and kind != "video")}
            if config:
                options["plan"] = config
            if segment is not None:
                selected = media.segment_info(folder / "input", segment)
                options["segment"] = selected
                if context and context.get("captured") is not None and selected["start"]:
                    stamp = context["captured"] + selected["offsetMs"]
                    if stamp >= 4102444800000:
                        raise InvalidInput("选段时间超出范围，请调整原视频的拍摄时间")
                    context = dict(context, captured=stamp, timeSource="video")
            if frame_source:
                options["frameSource"] = frame_source
            if context:
                options["context"] = dict(context, version=1)
            if receipt:
                options["inbox"] = {"folder": receipt.folder}
            self.catalog.insert(key, batch or key, sample, name, kind, size, value, options, receipt)
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        self.signal.set()
        return self.catalog.get(key)

    def retry(self, key, value=None, enhanced=None, plan=KEEP, segment=KEEP, *, batch="", digest=None):
        if enhanced is not None and type(enhanced) is not bool:
            raise InvalidInput("增强模式参数错误")
        with self.mutex:
            job = self.catalog.get(key, False)
            if job["state"] not in ("done", "failed", "cancelled"):
                raise StaleRecord("任务尚未结束")
            if job["sample"] and job["state"] != "done":
                slug = job["sample"]
                self.remove([key])
                return self.example(slug)
            expected = job.get("mediaHashes", {})
            if digest:
                integrity.compare("input", digest, expected)
                expected = {"input": digest}
            with (self.path / key / "input").open("rb") as stream:
                return self.add(
                    stream,
                    job["name"],
                    value if value is not None else job["threshold"],
                    camera=job["kind"] == "camera",
                    batch=batch,
                    enhanced=job.get("enhanced", False) if enhanced is None else enhanced,
                    frame_source=job.get("frameSource"),
                    plan=job.get("plan") if plan is KEEP else plan,
                    segment=job.get("segment") if segment is KEEP else segment,
                    expected=expected,
                )

    def frame(self, key, index, *, create=None):
        with self.mutex:
            job = self.catalog.get(key, False)
            if job["kind"] != "video" or job["state"] != "done":
                raise StaleRecord("请先完成视频识别")
            if type(index) is not int or not 0 <= index < job["frames"]:
                raise InvalidInput("帧号超出视频范围")
            raw = media.still(self.path / key / "results" / "view.mp4", index)
            if create is None:
                return raw
            enhanced = create.get("enhanced", False)
            if type(enhanced) is not bool:
                raise InvalidInput("增强模式参数错误")
            at = round(index / job["fps"], 6)
            origin = dict(job=key, sample=job.get("sample"), frame=index, at=at)
            captured = job.get("context", {}).get("captured")
            context = None
            if captured is not None and captured + round(at * 1000) < 4102444800000:
                context = dict(
                    captured=captured + round(at * 1000),
                    station="",
                    direction="unknown",
                    timeSource="video",
                )
            return self.add(
                io.BytesIO(raw),
                f"视频截帧-{key[:8]}-{index + 1}.jpg",
                create.get("threshold", job["threshold"]),
                enhanced=enhanced,
                context=context,
                frame_source=origin,
            )

    def remove(self, keys):
        if not isinstance(keys, list) or not keys or not all(isinstance(k, str) for k in keys):
            raise InvalidInput("请先选择任务")
        with self.mutex:
            self.catalog.delete(keys)
            pending = self.cleanup()
            if pending:
                self.signal.set()
            return len(pending.intersection(keys))

    def cleanup(self):
        """Retry only explicitly deleted job IDs. Windows can keep video files open."""
        with self.mutex:
            retired = self.catalog.retired()
            cleaned = set()
            for key in retired:
                if not re.fullmatch(r"[0-9a-f]{32}", key):
                    continue
                folder = self.path / key
                try:
                    if folder.resolve() != self.path.parent.resolve() / "jobs" / key:
                        continue
                    shutil.rmtree(folder)
                except FileNotFoundError:
                    pass
                except OSError:
                    continue
                cleaned.add(key)
            if cleaned:
                self.catalog.cleaned(cleaned)
            return retired - cleaned

    def process_job(self, job):
        key = job["id"]
        folder = self.path / key
        out = folder / "results"
        last = 0.0
        paused = 0.0

        def report(count, total):
            nonlocal last, paused
            if self.stopping.is_set():
                raise Interrupted
            if not self.unpaused.is_set():
                held_at = time.monotonic()
                try:
                    if not self.catalog.progress(key, count, total):
                        raise Interrupted
                    self.held = key
                    while not self.unpaused.wait(0.25):
                        if self.stopping.is_set() or self.catalog.get(key, False)["state"] != "running":
                            raise Interrupted
                finally:
                    self.held = None
                    paused += time.monotonic() - held_at
                if self.stopping.is_set():
                    raise Interrupted
            if time.monotonic() - last >= 0.25 or count == 0:
                if not self.catalog.progress(key, count, total):
                    raise Interrupted
                last = time.monotonic()

        try:
            meta, items = media.process(
                folder / "input",
                out,
                job["kind"],
                self.engine,
                job["threshold"],
                report,
                job.get("enhanced", False),
                job.get("plan"),
                job.get("segment"),
            )
            if paused and "elapsed" in meta:
                meta["elapsed"] = max(0, meta["elapsed"] - round(paused * 1000))
            if not self.catalog.finish(key, meta, items):
                raise Interrupted
        except Exception as exc:
            if isinstance(exc, Interrupted):
                message = ""
            elif isinstance(exc, InvalidInput):
                message = str(exc)
            else:
                log.exception("Task %s failed", key)
                message = "识别失败，请检查文件、可用空间及模型配置"
            shutil.rmtree(out, ignore_errors=True)
            self.catalog.stop(key, message, self.stopping.is_set())

    def run(self):
        while not self.stopping.is_set():
            self.signal.clear()
            if self.stopping.is_set():
                return
            pending = self.cleanup()
            with self.mutex:
                job = self.catalog.take_next() if self.unpaused.is_set() else None
            if job is None:
                self.signal.wait(timeout=10 if pending else None)
            else:
                self.process_job(job)
