"""One cancellable local ZIP export. Temporary files never live in the media library."""

import logging
import tempfile
import threading
import uuid
import zipfile
from pathlib import Path

from . import backup, clips, dataset, exports
from .config import Interrupted, InvalidInput, StaleRecord
from .report import write_report
from .repository import now

log = logging.getLogger(__name__)


class Bundles:
    def __init__(self, queue):
        self.queue = queue
        self.current = None
        self.busy = set()
        self.stop = threading.Event()
        self.worker = None
        self.stream = None
        self.timer = None

    def start(self, keys, mode, *, language="zh"):
        if mode not in ("annotated", "redacted", "report", "dataset"):
            raise InvalidInput("请选择导出内容")
        if (
            not isinstance(keys, list)
            or not 1 <= len(keys) <= 100
            or not all(isinstance(k, str) for k in keys)
            or len(set(keys)) != len(keys)
        ):
            raise InvalidInput("请选择 1 至 100 个不同的已完成任务")
        with self.queue.mutex:
            if self.current:
                raise StaleRecord("请先下载或关闭上一次的批量导出")
            if self.busy.intersection(keys):
                raise StaleRecord("任务正在导出，请稍后再试")
            jobs = [self.queue.catalog.get(key) for key in keys]
            if any(j["state"] != "done" or j["sample"] for j in jobs):
                raise StaleRecord("仅支持导出已完成、已保存的任务")
            if mode == "dataset":
                dataset.validate(jobs)
            return self._launch(jobs, mode, language=language)

    def export_clips(self, rows, mode):
        with self.queue.mutex:
            if self.current:
                raise StaleRecord("请先下载或关闭上一次的批量导出")
            jobs, spans = clips.plan(self.queue, rows, mode)
            return self._launch(jobs, "clips-" + mode, spans, count=len(rows))

    def workspace(self):
        with self.queue.mutex:
            if self.current or self.busy:
                raise StaleRecord("请等待导出结束并下载或关闭现有文件")
            frozen = backup.snapshot(self.queue.catalog)
            return self._launch(frozen["tables"]["jobs"], "backup", frozen)

    def _launch(self, jobs, mode, frozen=None, count=None, *, language="zh"):
        self.busy.update(j["id"] for j in jobs)
        self.stop.clear()
        self.current = dict(
            id=uuid.uuid4().hex,
            mode=mode,
            count=count if count is not None else len(jobs),
            state="running",
            progress=0,
        )
        self.worker = threading.Thread(
            target=self.run, args=(jobs, mode, frozen, language), name="bundle", daemon=True
        )
        self.worker.start()
        return dict(self.current)

    def snapshot(self):
        with self.queue.mutex:
            return dict(self.current) if self.current else None

    def run(self, jobs, mode, frozen=None, language="zh"):
        steps = 1 if mode == "backup" or mode.startswith("clips-") else len(jobs)

        def progress(index, fraction):
            if self.stop.is_set() or self.queue.stopping.is_set():
                raise Interrupted
            self.current["progress"] = min(99, int(100 * (index + fraction) / steps))

        stream, error, summary = None, "", None
        try:
            base = self.queue.path.parent
            stream = tempfile.TemporaryFile(mode="w+b", dir=base)
            with zipfile.ZipFile(stream, "w") as archive:
                if mode == "backup":
                    backup.write(archive, frozen, base.resolve(), progress)
                elif mode.startswith("clips-"):
                    clips.write(archive, jobs, frozen, base, mode == "clips-redacted", progress)
                elif mode == "dataset":
                    summary = dataset.write_dataset(archive, jobs, self.queue.path, progress, language)
                elif mode == "report":
                    write_report(archive, jobs, self.queue.path, progress, language)
                else:
                    for i, job in enumerate(jobs):
                        progress(i, 0)
                        folder = self.queue.path / job["id"] / "results"
                        stem = f"{mode}-{i + 1:03d}"
                        mask = mode == "redacted"
                        if job["kind"] == "video":
                            with tempfile.TemporaryDirectory(dir=base) as tmp:
                                target = Path(tmp) / "result.mp4"
                                exports.render_video(
                                    job,
                                    folder,
                                    mask,
                                    target,
                                    progress=lambda n, total, i=i: progress(i, n / max(1, total)),
                                )
                                archive.write(target, stem + ".mp4")
                        else:
                            archive.writestr(stem + ".jpg", exports.render_image(job, folder, mask))
            stream.seek(0, 2)
            size = stream.tell()
            stream.seek(0)
        except Interrupted:
            self.stop.set()
        except InvalidInput as exc:
            error = str(exc)
        except Exception:
            log.exception("Batch export failed")
            error = "打包失败，请检查磁盘空间和任务文件"
        with self.queue.mutex:
            self.busy.difference_update(job["id"] for job in jobs)
            if self.stop.is_set() or error:
                if stream is not None:
                    stream.close()
                if self.stop.is_set():
                    self.current = None
                    return
                self.current.update(state="failed", error=error)
            else:
                self.stream = stream
                if summary:
                    self.current["dataset"] = summary
                self.current.update(
                    state="done", size=size, progress=100, expires=now() + 30 * 60 * 1000
                )
            self.timer = threading.Timer(1800, self.expire, args=(self.current["id"],))
            self.timer.daemon = True
            self.timer.start()

    def expire(self, key):
        with self.queue.mutex:
            if self.current and self.current["id"] == key:
                self.discard(key)

    def discard(self, key):
        with self.queue.mutex:
            if not self.current or self.current["id"] != key:
                raise KeyError
            if self.current["state"] in ("running", "cancelling"):
                self.stop.set()
                self.current["state"] = "cancelling"
                return
            self.timer.cancel()
            if self.stream is not None:
                self.stream.close()
                self.stream = None
            self.current = None

    def download(self, key):
        with self.queue.mutex:
            if not self.current or self.current["id"] != key or self.stream is None:
                raise KeyError
            response = self.stream, self.current["mode"], self.current["size"]
            self.stream = None
            self.discard(key)
            return response

    def shutdown(self):
        self.stop.set()
        if self.worker and self.worker.is_alive():
            self.worker.join(timeout=10)
        with self.queue.mutex:
            if self.current:
                self.discard(self.current["id"])
