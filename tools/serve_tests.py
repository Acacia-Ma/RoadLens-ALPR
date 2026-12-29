"""Playwright's isolated server. EOF closes it even if the parent is interrupted."""

import os
import sys
import tempfile
import threading
from pathlib import Path

from waitress import create_server

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from roadlens import api


def main():
    with tempfile.TemporaryDirectory(prefix="roadlens-") as root:
        # Allow validating a staged UI while the regular workspace keeps serving its current build.
        if path := os.getenv("ROADLENS_TEST_DIST"):
            ui = Path(path).resolve()
            if not (ui / "index.html").is_file():
                raise SystemExit("Staged UI is missing index.html")
            api.FRONTEND = ui
        app = api.create_app(root=root)

        @app.after_request
        def isolated(response):
            response.headers["X-RoadLens-Temporary-Fixture"] = "1"
            return response

        server = create_server(app, host="127.0.0.1", port=int(os.environ["PORT"]), threads=8)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            print("ROADLENS_TEST_READY", flush=True)
            sys.stdin.readline()
        finally:
            app.extensions["queue"].shutdown()
            server.close()
            thread.join(timeout=3)


if __name__ == "__main__":
    main()
