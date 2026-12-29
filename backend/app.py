"""Entry point for RoadLens-ALPR."""

import errno
import json
import logging
import os
import socket
import sys
import time
import webbrowser
from contextlib import contextmanager

from roadlens import PRODUCT, VERSION
from roadlens.api import create_app
from roadlens.config import MAX_VIDEO, data_root
from roadlens.i18n import cli_text, launch_url
from waitress import create_server, wasyncore


@contextmanager
def workspace_lock(root):
    """Do not allow a second worker to requeue a live workspace's running job."""
    root.mkdir(parents=True, exist_ok=True)
    with (root / "server.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise SystemExit(cli_text("此工作区已在运行 RoadLens-ALPR。")) from exc
        try:
            yield lock
        finally:
            lock.truncate(1)


def local_listener(port, automatic):
    try:
        return socket.create_server(("127.0.0.1", port))
    except OSError as exc:
        if exc.errno not in {errno.EADDRINUSE, errno.EACCES} and getattr(exc, "winerror", None) not in {
            10048,
            10013,
        }:
            raise
        if not automatic:
            raise SystemExit(
                cli_text("端口 {0} 已被占用或不可用。请更改 -Port，或省略此参数以自动选择。", port)
            ) from exc
        return socket.create_server(("127.0.0.1", 0))


def can_stop(queue, channels):
    """Run on the I/O thread, between polls. New connections cannot race this check."""
    for channel in list(channels.values()):
        if (
            getattr(channel, "request", None) is not None
            or getattr(channel, "requests", ())
            or getattr(channel, "total_outbufs_len", 0)
        ):
            return False
    with queue.inbox.lock, queue.mutex:
        if (
            queue.inbox.info["checking"]
            or queue.bundles.busy
            or queue.bundles.current
            or queue.catalog.pulse()["active"]
        ):
            return False
        queue.stopping.set()
        return True


def requested(path):
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 32:
            return False
        # A launcher killed before it could clean up must not stop the service later.
        return 0 < float(path.read_bytes()) - time.time() <= 5
    except (ValueError, OSError):
        return False


def serve(server, channels, queue, signal):
    # Waitress 3.x's single-socket loop, in short iterations so Windows can
    # receive Ctrl+C and a local file request even if the browser is closed.
    check_at = 0
    try:
        while channels:
            wasyncore.loop(timeout=0.35, map=channels, count=1)
            current = time.monotonic()
            if current >= check_at:
                check_at = current + 0.35
                if requested(signal) and can_stop(queue, channels):
                    print(cli_text("RoadLens-ALPR | 已收到本工作区的停止请求"), flush=True)
                    break
    except KeyboardInterrupt:
        pass
    finally:
        server.task_dispatcher.shutdown()
        wasyncore.close_all(channels)


def main():
    logging.basicConfig(level=logging.INFO)
    port = int(os.getenv("PORT", "5026"))
    root = data_root()
    with (
        workspace_lock(root) as marker,
        local_listener(port, "--auto-port" in sys.argv[1:]) as listener,
    ):
        port = listener.getsockname()[1]
        app = create_app(root)
        try:
            channels = {}
            server = create_server(
                app,
                map=channels,
                sockets=[listener],
                threads=8,
                max_request_body_size=MAX_VIDEO + 1024**2,
                channel_timeout=600,
            )
            record = dict(root=str(root), port=port, id=app.config["SERVICE_ID"], localStop=True)
            marker.truncate(1)
            marker.seek(1)
            marker.write(json.dumps(record).encode("ascii"))
            marker.flush()
            url = launch_url(port)
            print(f"{PRODUCT} {VERSION} |", url, flush=True)
            if "--open" in sys.argv[1:]:
                webbrowser.open(url)
            serve(
                server, channels, app.extensions["queue"], root / (".stop-" + record["id"] + ".request")
            )
        finally:
            app.extensions["queue"].shutdown()


if __name__ == "__main__":
    main()
