import io
import json
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
from pathlib import Path

from flask import Flask, Response, abort, request, send_file, send_from_directory
from werkzeug.exceptions import HTTPException

from . import PRODUCT, VERSION, clips, exports, media, previews, records, regions, storage, tiles
from .config import EXAMPLES, FRONTEND, MAX_IMAGE, MAX_VIDEO, ROOT, InvalidInput, StaleRecord, data_root
from .i18n import error_text
from .queue import KEEP, JobQueue, threshold
from .recognition import Engine
from .source import source_paths, source_zip


def language():
    return "en" if request.headers.get("X-RoadLens-Language") == "en" else "zh"


def failure(message, status):
    return {"error": error_text(message, language())}, status


def payload():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise InvalidInput("请求参数错误")
    return data


def create_app(root=None, engine=None, start=True):
    root = Path(root) if root else data_root()
    app = Flask(__name__, static_folder=None)
    app.config.update(
        SERVICE_ID=uuid.uuid4().hex,
        MAX_CONTENT_LENGTH=MAX_VIDEO + 1024**2,
        TRUSTED_HOSTS=["127.0.0.1", "localhost", "[::1]"],
    )
    app.json.ensure_ascii = False
    engine = engine or Engine(root, os.getenv("MODEL_DEVICE", "auto"))
    queue = JobQueue(root, engine)
    catalog = queue.catalog
    app.extensions["queue"] = queue
    bundles = queue.bundles
    exporting = bundles.busy
    live_lock = threading.Lock()
    region_lock = threading.Lock()
    if start:
        queue.start()

    @app.before_request
    def local_api():
        if request.method not in ("GET", "HEAD") and request.headers.get("X-RoadLens") != "1":
            abort(403, "请从本机工作台操作")
        if request.path.startswith("/api/") and request.headers.get("Sec-Fetch-Site") == "cross-site":
            abort(403, "只接受本机工作台发出的请求")

    @app.after_request
    def privacy(response):
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
            "style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'"
        )
        return response

    @app.errorhandler(InvalidInput)
    def invalid(error):
        return failure(str(error), 400)

    @app.errorhandler(StaleRecord)
    def changed(error):
        return failure(str(error), 409)

    @app.errorhandler(KeyError)
    def missing(error):
        return failure("任务或文件不存在", 404)

    @app.errorhandler(HTTPException)
    def http_error(error):
        message = {413: "文件过大，视频上限为 512 MiB", 404: "页面或文件不存在"}.get(
            error.code, error.description
        )
        return failure(message, error.code)

    @app.get("/")
    @app.get("/<path:path>")
    def home(path="index.html"):
        if path.startswith("api/"):
            abort(404)
        response = send_from_directory(FRONTEND, path)
        # Only Vite's content-addressed UI files survive a reload without revalidation.
        if re.fullmatch(r"assets/[\w.-]+-[\w-]{8}\.(?:css|js|woff2)", path):
            response.headers["Cache-Control"] = "private, max-age=31536000, immutable"
        return response

    @app.get("/api/license")
    @app.get("/api/notices")
    def license_text():
        name = "LICENSE" if request.path == "/api/license" else "NOTICE.md"
        path = ROOT / name
        if path.resolve() != path or not path.is_file():
            abort(404)
        return send_file(path, mimetype="text/plain")

    @app.get("/api/source")
    def download_source():
        try:
            paths = source_paths()
        except (OSError, ValueError):
            return failure("源码清单或文件不完整，请联系部署者获取本版源码", 503)
        return Response(
            source_zip(paths),
            mimetype="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{PRODUCT}-{VERSION}-source.zip"'},
        )

    @app.get("/api/system")
    def system():
        return dict(
            product=PRODUCT,
            version=VERSION,
            serviceId=app.config["SERVICE_ID"],
            engine=engine.status(),
            ffmpeg=bool(media.ffmpeg_path()),
            available=shutil.disk_usage(root).free,
            examples=[
                dict(id=k, name=item.title, kind=item.kind, synthetic=item.synthetic)
                for k, item in EXAMPLES.items()
                if item.path.is_file()
            ],
        )

    @app.get("/api/examples/<slug>")
    def preview(slug):
        sample = EXAMPLES[slug]
        if not sample.path.is_file():
            abort(404)
        if request.args.get("thumb") != "1":
            return send_file(sample.path)
        thumbnail = root / "thumbnails" / f"{slug}.jpg"
        if not thumbnail.exists() or thumbnail.stat().st_mtime < sample.path.stat().st_mtime:
            thumbnail.parent.mkdir(exist_ok=True)
            if sample.kind == "image":
                image = media.decode_image(sample.path.read_bytes())
            else:
                cap = media.video_capture(sample.path)
                try:
                    ok, image = cap.read()
                    if not ok:
                        abort(404)
                finally:
                    cap.release()
            with tempfile.NamedTemporaryFile(dir=thumbnail.parent, delete=False) as tmp:
                tmp.write(media.jpeg(image, 340, 86))
            os.replace(tmp.name, thumbnail)
        return send_file(thumbnail)

    @app.post("/api/examples/<slug>")
    def example(slug):
        return queue.example(slug)

    @app.get("/api/pulse")
    def pulse():
        return dict(queue.pulse(), engine=engine.status(), bundle=bundles.snapshot())

    @app.post("/api/queue")
    def schedule():
        request.max_content_length = 4096
        return queue.schedule(payload())

    @app.post("/api/jobs/duplicates")
    def check_duplicates():
        upload = request.files.get("file")
        if not upload:
            raise InvalidInput("请提供要查重的素材")
        return previews.matches(queue, upload)

    @app.post("/api/previews")
    def start_preview():
        try:
            if request.is_json:
                request.max_content_length = 4096
                data = payload()
                return queue.previews.open(job=data.get("job"), index=data.get("index", 0))
            return queue.previews.open(upload=request.files.get("file"))
        except OSError:
            return failure("无法读取预览，请检查源文件与可用空间", 507)

    @app.post("/api/previews/<key>/frame")
    @app.post("/api/previews/<key>/compare")
    def preview_frame(key):
        request.max_content_length = 8192
        data = payload()
        if request.path.endswith("/frame"):
            return queue.previews.read(key, data.get("index"))
        return queue.previews.read(
            key,
            data.get("index"),
            threshold(data.get("threshold")),
            data.get("enhanced", False),
            tiles.strategy(data.get("plan", {})),
        )

    @app.post("/api/previews/<key>/strip")
    def preview_strip(key):
        request.max_content_length = 1024
        data = payload()
        return queue.previews.strip(key, data.get("start"), data.get("end"))

    @app.post("/api/previews/<key>/close")
    def end_preview(key):
        queue.previews.close(key)
        return {"ok": True}

    @app.post("/api/trials")
    def compare_photo():
        request.max_content_length = 8192
        data = payload()
        return queue.previews.trial(
            data, threshold(data.get("threshold")), tiles.strategy(data.get("plan", {}))
        )

    @app.get("/api/jobs")
    def jobs():
        return catalog.catalog()

    @app.post("/api/jobs")
    def add():
        upload = request.files.get("file")
        if not upload:
            raise InvalidInput("请选择文件")
        batch = request.form.get("batch", "")
        if batch and not re.fullmatch("[a-f0-9-]{1,48}", batch):
            raise InvalidInput("批次编号无效")
        try:
            segment = json.loads(request.form.get("segment", "null"))
        except (ValueError, RecursionError):
            raise InvalidInput("视频选段格式无效") from None
        return queue.add(
            upload.stream,
            upload.filename,
            request.form.get("threshold", ".30"),
            batch=batch,
            camera=request.form.get("camera") == "1",
            plan=request.form.get("plan", "{}"),
            segment=segment,
            enhanced=request.form.get("enhanced") == "1",
            context=records.context(request.form.get("context", "{}")),
        ), 202

    @app.post("/api/registry/preview")
    def preview_members():
        request.max_content_length = 2 * 1024**2
        upload = request.files.get("file")
        if not upload:
            raise InvalidInput("请选择 CSV 名单文件")
        return {"rows": records.import_preview(catalog, upload.read(1024**2 + 1))}

    @app.post("/api/registry")
    def members():
        data = payload()
        records.change_members(catalog, data.get("rows"), data.get("remove") is True)
        return {"updated": len(data["rows"])}

    @app.post("/api/context")
    def context():
        data = payload()
        records.update_context(catalog, data.get("changes"))
        return {"updated": len(data["changes"])}

    @app.post("/api/acknowledge")
    def acknowledge():
        data = payload()
        records.acknowledge(catalog, data.get("changes"))
        return {"updated": len(data["changes"])}

    @app.post("/api/bundles")
    def export_batch():
        data = payload()
        return bundles.start(data.get("ids"), data.get("mode"), language=language()), 202

    @app.post("/api/bundles/clips")
    def export_clips():
        request.max_content_length = 512 * 1024
        data = payload()
        return bundles.export_clips(data.get("clips"), data.get("mode")), 202

    @app.post("/api/bundles/<key>/cancel")
    def cancel_batch(key):
        bundles.discard(key)
        return {"ok": True}

    @app.get("/api/bundles/<key>/download")
    def download_batch(key):
        stream, mode, size = bundles.download(key)
        response = send_file(
            stream,
            as_attachment=True,
            mimetype="application/zip",
            download_name=f"{PRODUCT}-{mode}-{key[:8]}.zip",
        )
        response.content_length = size
        return response

    @app.get("/api/inbox")
    def inbox():
        return queue.inbox.status()

    @app.post("/api/inbox")
    def configure_inbox():
        request.max_content_length = 16384
        return queue.inbox.configure(payload())

    @app.post("/api/inbox/scan")
    def check_inbox():
        request.max_content_length = 1024
        queue.inbox.check(payload().get("retry"))
        return {"ok": True}, 202

    @app.get("/api/storage")
    def usage():
        return storage.inventory(queue)

    @app.get("/api/storage/audit")
    def audit_workspace():
        return storage.audit(queue, verify=request.args.get("verify") == "1")

    @app.post("/api/storage/backup")
    def backup_workspace():
        return bundles.workspace(), 202

    @app.post("/api/trash")
    def trash_jobs():
        data = payload()
        return storage.trash(queue, data.get("ids"), return_entries=data.get("returnEntries") is True)

    @app.post("/api/trash/restore")
    def restore_jobs():
        return storage.change(queue, payload().get("entries"))

    @app.post("/api/trash/purge")
    def purge_jobs():
        return storage.change(queue, payload().get("entries"), purge=True)

    @app.post("/api/delete")
    def remove():
        keys = payload().get("ids")
        with queue.mutex:
            if isinstance(keys, list) and any(k in exporting for k in keys if isinstance(k, str)):
                raise StaleRecord("正在导出，请稍后再删除")
            pending = queue.remove(keys)
        if pending:
            return {"deleted": len(keys), "pendingCleanup": pending}
        return {"deleted": len(keys)}

    @app.get("/api/jobs/<key>")
    def details(key):
        return catalog.get(key)

    @app.patch("/api/jobs/<key>")
    def edit(key):
        with queue.mutex:
            catalog.update(key, payload())
        return catalog.get(key)

    @app.post("/api/jobs/<key>/cancel")
    def cancel(key):
        catalog.cancel(key)
        return catalog.get(key)

    @app.post("/api/jobs/<key>/retry")
    def retry(key):
        body = payload()
        batch = body.get("batch", "")
        if not isinstance(batch, str) or (batch and not re.fullmatch("[a-f0-9-]{1,48}", batch)):
            raise InvalidInput("批次编号无效")
        expected = body.get("digest")
        if expected is not None and (
            not isinstance(expected, str) or not re.fullmatch("[a-f0-9]{64}", expected)
        ):
            raise InvalidInput("试算文件摘要无效")
        try:
            return queue.retry(
                key,
                body.get("threshold"),
                body.get("enhanced"),
                body.get("plan", KEEP),
                body.get("segment", KEEP),
                batch=batch,
                digest=expected,
            ), 202
        except OSError:
            return failure("无法读取或复制原始文件，请检查文件和磁盘空间", 507)

    @app.post("/api/jobs/<key>/review")
    def review(key):
        catalog.review(key, payload().get("changes"))
        return catalog.get(key)

    @app.get("/api/jobs/<key>/frames/<int:index>.jpg")
    def frame_image(key, index):
        raw = queue.frame(key, index)
        return send_file(io.BytesIO(raw), mimetype="image/jpeg", download_name=f"frame-{index + 1}.jpg")

    @app.post("/api/jobs/<key>/frames")
    def extract_frame(key):
        request.max_content_length = 8192
        data = payload()
        return queue.frame(key, data.get("frame"), create=data), 202

    @app.post("/api/jobs/<key>/regions/preview")
    @app.post("/api/jobs/<key>/regions")
    def selected_area(key):
        request.max_content_length = 8192
        data = payload()
        with region_lock:
            try:
                return regions.selection(queue, key, data, save=request.path.endswith("/regions"))
            except OSError:
                return failure("无法读写选区图片，请检查文件、可用空间及目录权限后重试", 507)

    @app.get("/api/jobs/<key>/assets/<name>")
    def asset(key, name):
        if not re.fullmatch(
            r"view\.(jpg|mp4)|thumb\.jpg|plate-\d+\.jpg|area-\d+-\d+\.jpg|variant-\d+-\d+\.jpg|timeline\.json",
            name,
        ):
            abort(404)
        job = catalog.get(key, False)
        if job["state"] != "done":
            abort(404)
        if name == "timeline.json":
            if job["kind"] != "video":
                abort(404)
            raw = exports.timeline(queue.path / key / "results", job, raw=True)
            return app.response_class(raw, mimetype="application/json")
        return send_from_directory(queue.path / key / "results", name, conditional=True)

    @app.get("/api/jobs/<key>/source")
    def original(key):
        job = catalog.get(key, False)
        return send_file(
            queue.path / key / "input",
            as_attachment=True,
            download_name=job["name"],
            mimetype="application/octet-stream",
        )

    @app.post("/api/jobs/<key>/render")
    def render(key):
        data = payload()
        mode = data.get("mode")
        if mode not in ("annotated", "redacted"):
            raise InvalidInput("请选择标注或遮挡")
        with queue.mutex:
            job = catalog.get(key)
            if job["state"] != "done" or key in exporting:
                raise StaleRecord("任务尚未完成或正在导出")
            span = clips.interval(job, data["clip"]) if "clip" in data else None
            regions = exports.extra_regions(data.get("regions", []), job["width"], job["height"])
            if regions and mode != "redacted":
                raise InvalidInput("仅遮挡导出可指定补充区域")
            exporting.add(key)
        folder = queue.path / key / "results"
        try:
            if job["kind"] == "video":
                # The file lives until the HTTP server closes the response.
                stream = tempfile.TemporaryFile(mode="w+b", dir=root)
                try:
                    with tempfile.TemporaryDirectory(dir=root) as tmp:
                        target = Path(tmp) / "render.mp4"
                        exports.render_video(
                            job, folder, mode == "redacted", target, regions, span=span
                        )
                        with target.open("rb") as src:
                            shutil.copyfileobj(src, stream, 1024**2)
                    stream.seek(0)
                    return send_file(
                        stream, mimetype="video/mp4", as_attachment=True, download_name=f"{mode}.mp4"
                    )
                except Exception:
                    stream.close()
                    raise
            image = exports.render_image(job, folder, mode == "redacted", regions)
            return send_file(
                io.BytesIO(image),
                mimetype="image/jpeg",
                as_attachment=True,
                download_name=f"{mode}.jpg",
            )
        finally:
            with queue.mutex:
                exporting.discard(key)

    @app.post("/api/live")
    def live():
        request.max_content_length = MAX_IMAGE + 1024**2
        upload = request.files.get("file")
        if not upload:
            raise InvalidInput("缺少相机画面")
        if not live_lock.acquire(False):
            raise StaleRecord("正在处理另一帧")
        try:
            frame = media.decode_image(upload.read(MAX_IMAGE + 1))
            h, w = frame.shape[:2]
            start_time = time.perf_counter()
            items, passes = tiles.analyze(
                frame,
                engine,
                threshold(request.form.get("threshold", ".30")),
                lambda *_: None,
                request.form.get("enhanced") == "1",
                tiles.strategy(request.form.get("plan", "{}")),
            )
            return dict(
                width=w,
                height=h,
                passes=passes,
                elapsed=round(1000 * (time.perf_counter() - start_time)),
                device=engine.device,
                plates=[
                    dict(r.info, idx=i, decision="pending", crop=media.thumbnail(r.crop))
                    for i, r in enumerate(items)
                ],
            )
        finally:
            live_lock.release()

    return app
