"""Integration tests use a temporary workspace and deterministic plate readings."""

import io
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from roadlens.api import create_app
from roadlens.config import InvalidInput
from roadlens.exports import render
from roadlens.media import jpeg
from roadlens.recognition import Engine, Reading, rectify
from roadlens.repository import normalized
from roadlens.tracking import Tracker


def reading(text="沪AD58271", left=30):
    info = dict(
        number=text,
        score=0.91,
        ocr=0.97,
        color="绿色",
        layout="单层",
        chars=[0.97] * len(text),
        reasons=[],
        box=[left, 40, left + 60, 60],
        points=[],
        colorScore=0.89,
    )
    return Reading(info, np.full((20, 60, 3), 120, np.uint8))


class Stub:
    device = "unit-test"

    def status(self):
        return {"state": "ready"}

    def read(self, frame, threshold):
        if threshold > 0.91:
            return []
        return [reading(), reading("京A88888", 115)]


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.app = create_app(self.root, Stub(), start=False)
        self.app.testing = True
        self.queue = self.app.extensions["queue"]
        self.client = self.app.test_client()
        self.headers = {"X-RoadLens": "1"}
        self.image = jpeg(np.full((128, 220, 3), 255, np.uint8))

    def enqueue(self, name="演示.jpg", threshold=".30", raw=None):
        response = self.client.post(
            "/api/jobs",
            data={
                "file": (io.BytesIO(self.image if raw is None else raw), name),
                "threshold": threshold,
            },
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 202, response.data[:200])
        return response.json

    def process_next(self):
        task = self.queue.catalog.take_next()
        self.assertTrue(task)
        self.queue.process_job(task)
        return self.queue.catalog.get(task["id"])

    def post(self, path, body):
        return self.client.post(path, json=body, headers=self.headers)

    def test_real_weight_manifest_and_missing_model(self):
        engine = Engine(self.root)
        self.assertTrue(all(c["valid"] for c in engine.checks.values()))
        engine = Engine(self.root, model_folder=self.root)
        with self.assertLogs("roadlens.recognition", "ERROR"):
            with self.assertRaisesRegex(InvalidInput, "模型缺失"):
                engine.read(np.zeros((20, 30, 3)), 0.3)
        self.assertEqual(engine.state, "error")

    def test_sample_excluded_until_saved(self):
        job = self.post("/api/examples/avenue", {}).json
        self.assertEqual(job["id"], self.post("/api/examples/avenue", {}).json["id"])
        self.process_next()
        self.assertFalse(self.client.get("/api/jobs").json["jobs"])
        url = "/api/jobs/" + job["id"]
        self.assertEqual(self.post(url + "/review", {"changes": [{}]}).status_code, 409)
        saved = self.client.patch(url, json={"save": True, "starred": True}, headers=self.headers)
        self.assertIsNone(saved.json["sample"])
        self.assertEqual(saved.json["starred"], 1)
        self.assertNotEqual(job["id"], self.post("/api/examples/avenue", {}).json["id"])
        self.assertEqual(len(self.client.get("/api/jobs").json["jobs"]), 1)

    def test_cache_only_versioned_ui_files(self):
        folder = self.root / "dist"
        (folder / "assets").mkdir(parents=True)
        with patch("roadlens.api.FRONTEND", folder):
            for name in (
                "index.html",
                "mark.svg",
                "assets/plain.js",
                "assets/index-qZW_d-90.js",
                "assets/index-QU-3uP_2.css",
                "assets/language-Regular-H4K6M5cs.woff2",
            ):
                (folder / name).write_bytes(b"test asset")
                with self.client.get("/" + name) as response:
                    self.assertEqual(response.status_code, 200)
                    if name in {"index.html", "mark.svg", "assets/plain.js"}:
                        self.assertTrue(response.cache_control.no_cache)
                    else:
                        self.assertTrue(response.cache_control.immutable)
                        self.assertTrue(response.cache_control.private)
                        self.assertEqual(response.cache_control.max_age, 31536000)
            self.assertTrue(self.client.get("/api/system").cache_control.no_store)
            self.assertTrue(self.client.get("/api/jobs").cache_control.no_store)
            missing = self.client.get("/assets/missing-12345678.js")
            self.assertEqual(missing.status_code, 404)
            self.assertFalse(missing.cache_control.immutable)

    def test_bad_input_and_local_only(self):
        self.assertEqual(self.client.post("/api/jobs").status_code, 403)
        self.assertEqual(
            self.client.get("/api/jobs", headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403
        )
        self.assertEqual(self.client.get("/api/jobs", base_url="http://example.org").status_code, 400)
        self.assertEqual(self.client.get("/api/examples/none").status_code, 404)
        self.assertEqual(self.client.get("/api/jobs/none").status_code, 404)
        for value in ["2", "NaN", "abc", "-1"]:
            response = self.client.post(
                "/api/jobs",
                headers=self.headers,
                data={"file": (io.BytesIO(self.image), "bad.jpg"), "threshold": value},
            )
            self.assertEqual(response.status_code, 400)
        for name in ["bad.html", "path.ps1", "image.jpg.exe"]:
            response = self.client.post(
                "/api/jobs", headers=self.headers, data={"file": (io.BytesIO(self.image), name)}
            )
            self.assertEqual(response.status_code, 400)
        self.assertFalse(list((self.root / "jobs").iterdir()))
        self.assertEqual(normalized("沪Ａ · d 58271"), "沪AD58271")
        with self.assertRaises(InvalidInput):
            normalized("=1+2")

    def test_review_is_versioned_and_atomic(self):
        job = self.enqueue()
        self.process_next()
        path = "/api/jobs/" + job["id"]
        edit = dict(idx=0, version=0, number="沪a.12345", decision="confirmed", note="人工复核")
        second = dict(idx=1, version=0, decision="ignored")
        failure = self.post(path + "/review", {"changes": [edit, dict(second, version=5)]})
        self.assertEqual(failure.status_code, 409)
        self.assertEqual(self.client.get(path).json["reviews"], [])
        updated = self.post(path + "/review", {"changes": [edit, second]}).json
        self.assertEqual(updated["plates"][0]["number"], "沪A12345")
        self.assertEqual(updated["plates"][0]["original"], "沪AD58271")
        self.assertEqual(updated["plates"][0]["decision"], "corrected")
        self.assertEqual(updated["plates"][1]["decision"], "ignored")
        self.assertEqual(self.post(path + "/review", {"changes": [edit]}).status_code, 409)
        response = self.post(path + "/render", {"mode": "redacted"})
        masked = cv2.imdecode(np.frombuffer(response.data, np.uint8), cv2.IMREAD_COLOR)
        response.close()
        self.assertLess(masked[50, 150].max(), 32)
        self.assertLess(masked[50, 60].max(), 32)
        self.assertGreater(masked[95, 155].min(), 240)
        reset = self.post(
            path + "/review", {"changes": [dict(idx=0, version=1, decision="pending")]}
        ).json
        self.assertEqual(reset["plates"][0]["number"], "沪AD58271")
        self.assertEqual(len(reset["reviews"]), 3)
        self.assertEqual(self.client.get(path + "/assets/input").status_code, 404)
        deletion = self.post("/api/delete", {"ids": [job["id"]]})
        self.assertEqual(deletion.json, {"deleted": 1})
        self.assertFalse((self.root / "jobs" / job["id"]).exists())
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_locked_media_cleanup_persists_across_restarts(self):
        key = self.enqueue()["id"]
        self.process_next()
        folder = self.root / "jobs" / key
        other = folder.parent / ("8" * 32)
        other.mkdir()
        with patch("roadlens.queue.shutil.rmtree", side_effect=PermissionError):
            result = self.post("/api/delete", {"ids": [key]})
        self.assertEqual(result.json, {"deleted": 1, "pendingCleanup": 1})
        self.assertEqual(self.client.get("/api/jobs/" + key).status_code, 404)
        self.assertTrue(folder.is_dir())
        fresh = create_app(self.root, Stub(), start=False).extensions["queue"]
        self.assertEqual(fresh.catalog.retired(), {key})
        self.assertFalse(fresh.cleanup())
        self.assertFalse(fresh.catalog.retired())
        self.assertFalse(folder.exists())
        self.assertTrue(other.is_dir())

    def test_custom_masks_and_coordinate_validation(self):
        self.enqueue(threshold=".95")
        job = self.process_next()
        path = "/api/jobs/" + job["id"] + "/render"
        for bad in ([[1, 2, 3, 800]], [[-1, 2, 3, 4]], [[5, 30, 1, 0]], [[1, 2, 3]], [["x", 3, 5, 6]]):
            self.assertEqual(self.post(path, {"mode": "redacted", "regions": bad}).status_code, 400)
        request = {"mode": "redacted", "regions": [[10, 12, 70, 55]]}
        response = self.post(path, request)
        image = cv2.imdecode(np.frombuffer(response.data, np.uint8), cv2.IMREAD_COLOR)
        response.close()
        self.assertLess(image[20, 40].max(), 32)
        self.assertGreater(image[80, 150].min(), 240)
        self.assertEqual(self.post(path, dict(request, mode="annotated")).status_code, 400)

    def test_retry_cancel_resume(self):
        first = self.enqueue()
        second = self.enqueue()
        queue = self.queue
        self.assertEqual(self.post("/api/delete", {"ids": [first["id"]]}).status_code, 409)
        self.assertEqual(queue.catalog.take_next()["id"], first["id"])
        queued_url = "/api/jobs/" + second["id"]
        self.assertEqual(self.post(queued_url + "/cancel", {}).json["state"], "cancelled")
        queue.catalog.resume()
        self.assertEqual(self.process_next()["state"], "done")
        retry = self.post(queued_url + "/retry", {"threshold": 0.95}).json
        self.assertNotEqual(retry["id"], second["id"])
        self.assertEqual(self.process_next()["plates"], [])
        self.assertEqual(self.client.get(queued_url).json["state"], "cancelled")

    def test_failure_isolated_and_worker_survives(self):
        bad = self.enqueue(raw=b"corrupt")
        video = self.enqueue(name="fake.mp4", raw=b"not a movie")
        ok = self.enqueue()
        self.queue.start()
        self.addCleanup(self.queue.shutdown)
        for _ in range(300):
            if not self.queue.catalog.pulse()["active"]:
                break
            time.sleep(0.01)
        for job in (bad, video):
            result = self.queue.catalog.get(job["id"])
            self.assertEqual(result["state"], "failed")
            self.assertTrue(result["error"])
            self.assertFalse((self.queue.path / job["id"] / "results").exists())
        self.assertEqual(self.queue.catalog.get(ok["id"])["state"], "done")

    def test_cancel_running_does_not_publish_results(self):
        self.enqueue()
        queue = self.queue
        job = queue.catalog.take_next()

        def processing(*args):
            queue.catalog.cancel(job["id"])
            return {"frames": 1}, [reading().info]

        with patch("roadlens.queue.media.process", processing):
            queue.process_job(job)
        data = queue.catalog.get(job["id"])
        self.assertEqual(data["state"], "cancelled")
        self.assertFalse(data["plates"])

    def test_live_frame_has_no_disk_record(self):
        res = self.client.post(
            "/api/live", headers=self.headers, data={"file": (io.BytesIO(self.image), "test.jpg")}
        )
        self.assertEqual(len(res.json["plates"]), 2)
        self.assertTrue(res.json["plates"][0]["crop"].startswith("data:image/jpeg;"))
        self.assertEqual(self.client.get("/api/jobs").json["jobs"], [])
        self.assertFalse(list((self.root / "jobs").iterdir()))


class TrackingTest(unittest.TestCase):
    def test_votes_gaps_and_two_simultaneous_plates(self):
        tracker = Tracker(25)
        for n in range(7):
            tracker.update(
                []
                if n == 2
                else [reading("沪A6K2I9" if n == 3 else "沪A6K219", n + 5), reading("沪A6K218", 112)]
            )
        first, second = tracker.results()
        self.assertEqual(first.info["number"], "沪A6K219")
        self.assertEqual(second.info["number"], "沪A6K218")
        self.assertEqual(first.info["hits"], 6)
        self.assertEqual(len(first.info["variants"]), 2)
        self.assertEqual(first.info["gaps"], [[2, 3]])
        self.assertTrue(first.info["reasons"])
        self.assertEqual(len(tracker.timeline[2]), 2)
        self.assertEqual(tracker.timeline[2][0][1], 7)

    def test_rectify_degenerate_points(self):
        frame = np.zeros((40, 80, 3), np.uint8)
        self.assertIsNone(rectify(frame, [[1, 1]] * 4))
        crop = rectify(frame, [[5, 8], [65, 8], [65, 28], [5, 28]])
        self.assertEqual(crop.shape[:2], (20, 60))

    def test_export_draws_corrections_and_respects_ignore(self):
        frame = np.full((160, 400, 3), 100, np.uint8)
        boxes = [[0, 100, 85, 265, 111]]
        item = {"number": "京A12345", "decision": "confirmed"}
        before = render(frame, boxes, [item], False)
        after = render(frame, boxes, [dict(item, number="沪B66666")], False)
        self.assertFalse(np.array_equal(before, after))
        ignored = render(frame, boxes, [dict(item, decision="ignored")], False)
        self.assertTrue(np.array_equal(ignored, frame))


if __name__ == "__main__":
    unittest.main()
