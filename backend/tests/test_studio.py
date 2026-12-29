"""Real file and API boundaries for previews, source intervals, priority and duplicates."""

import base64
import io
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from roadlens import media, tiles
from roadlens.api import create_app
from roadlens.config import InvalidInput
from roadlens.tracking import Tracker

from .test_workflow import Stub, reading


def wait_for(test):
    limit = time.monotonic() + 10
    while not test():
        if time.monotonic() > limit:
            raise AssertionError("Timeout waiting for worker")
        time.sleep(0.02)


class StrategyTests(unittest.TestCase):
    def test_focus_offsets_corner_coordinates_and_merges_masks(self):
        image = np.full((128, 440, 3), 17, np.uint8)
        initial = reading("京A33333", 245)
        initial.info.update(score=0.6)
        focused, new = reading("京A33339", 30), reading("京A99999", 120)
        focused.info.update(points=[[30, 40], [90, 40], [90, 60], [30, 60]])
        plan = tiles.strategy(dict(focus=[5000, 0, 10000, 10000], light=True))
        with patch.object(Stub, "read", side_effect=[[initial], [focused, new]]) as detect:
            rows, passes = tiles.analyze(image, Stub(), 0.3, lambda *_: None, False, plan)
        self.assertEqual((passes, len(rows)), (2, 2))
        region = detect.call_args_list[-1].args[0]
        self.assertEqual(region.shape, (128, 220, 3))
        self.assertGreater(region.mean(), 17)
        self.assertEqual(image.mean(), 17)
        self.assertEqual(rows[0].info["method"], "focus-light")
        self.assertEqual(rows[0].info["box"], [250, 40, 310, 60])
        self.assertEqual(rows[0].info["points"][2], [310, 60])
        self.assertEqual(rows[0].info["maskBox"], [245, 40, 310, 60])
        self.assertEqual(rows[1].info["box"], [340, 40, 400, 60])
        tracker = Tracker(25)
        tracker.update(rows)
        self.assertEqual(tracker.timeline[0][0], [0, 245, 40, 310, 60])

    def test_invalid_or_tiny_focus_and_unchanged_standard(self):
        for s in [
            [],
            False,
            None,
            "{",
            dict(light=1),
            {"custom": 2},
            dict(focus=[0, 0, 1, 1]),
            dict(focus=[0, True, 3000, 10000]),
            dict(focus=[20, 300, 40000, 10000]),
        ]:
            with self.assertRaises(InvalidInput):
                tiles.strategy(s)
        with self.assertRaises(InvalidInput):
            tiles.focus_rect(dict(focus=[0, 0, 500, 500]), 100, 100)
        image = np.full((128, 220, 3), 127, np.uint8)
        rows, passes = tiles.analyze(
            image, Stub(), 0.3, lambda *_: None, False, dict(focus=[0, 0, 10000, 10000])
        )
        self.assertEqual((len(rows), passes), (2, 1))


class StudioTests(unittest.TestCase):
    headers = {"X-RoadLens": "1"}

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.app = create_app(self.root, Stub(), start=False)
        self.app.testing = True
        self.queue = self.app.extensions["queue"]
        self.addCleanup(self.queue.shutdown)
        self.client = self.app.test_client()
        self.raw = media.jpeg(np.full((128, 220, 3), 80, np.uint8))

    def post(self, path, **data):
        return self.client.post("/api/" + path, json=data, headers=self.headers)

    def send(self, path, name="车道.jpg", raw=None, **values):
        return self.client.post(
            "/api/" + path,
            headers=self.headers,
            data=dict(file=(io.BytesIO(self.raw if raw is None else raw), name), **values),
        )

    def finish(self):
        job = self.queue.catalog.take_next()
        self.queue.process_job(job)
        return self.queue.catalog.get(job["id"])

    def test_preview_is_temporary_and_does_not_touch_catalog(self):
        before = self.queue.catalog.catalog()
        opened = self.send("previews").json
        self.assertEqual(opened["frames"], 1)
        self.assertTrue(opened["image"].startswith("data:image/jpeg;base64,"))
        path = "previews/" + opened["id"]
        self.assertEqual(self.post(path + "/frame", index=1).status_code, 400)
        self.assertEqual(self.post(path + "/compare", index=0, threshold=True).status_code, 400)
        self.assertEqual(
            self.post(path + "/compare", index=0, threshold=0.3, plan={"light": 1}).status_code, 400
        )
        results = self.post(path + "/compare", index=0, threshold=0.95, plan={"light": True}).json
        self.assertEqual(len(results["before"]["plates"]), 2)
        self.assertEqual(results["after"]["plates"], [])
        self.assertEqual(results["after"]["passes"], 2)
        self.assertEqual(self.queue.catalog.catalog(), before)
        self.assertFalse(list(self.queue.path.iterdir()))
        self.assertEqual(self.post(path + "/close").status_code, 200)
        self.assertEqual(self.post(path + "/frame", index=0).status_code, 409)
        self.assertFalse(list(self.root.glob("preview-*")))

    def test_expired_previews_capacity_and_corrupt_file_cleanup(self):
        for name, raw in [("x.jpg", b"bad"), ("x.mp4", b"bad"), ("x.txt", self.raw)]:
            self.assertEqual(self.send("previews", name, raw).status_code, 400)
        self.assertFalse(list(self.root.glob("preview-*")))
        manager = self.queue.previews
        manager.capacity = 1
        manager.ttl = 0.4
        token = self.send("previews").json["id"]
        self.assertEqual(self.send("previews").status_code, 409)
        wait_for(lambda: not list(self.root.glob("preview-*")))
        self.assertEqual(self.post("previews/" + token + "/frame", index=0).status_code, 409)
        self.assertEqual(self.send("previews").status_code, 200)
        manager.close()
        self.assertFalse(list(self.root.glob("preview-*")))

    def test_restart_recovers_marked_previews_only(self):
        manager = self.queue.previews
        key = self.send("previews").json["id"]
        self.assertEqual(self.post(f"previews/{key}/strip", start=0, end=1).status_code, 400)
        for suffix in ("recorded", "no_label", "badlabel", "hasextra"):
            folder = self.root / ("preview-" + suffix)
            folder.mkdir()
            (folder / "source").write_bytes(self.raw)
            if suffix != "no_label":
                (folder / manager.marker).write_text(
                    "not ours" if suffix == "badlabel" else folder.name, encoding="ascii"
                )
            if suffix == "hasextra":
                (folder / "other").write_bytes(b"keep")
        manager.recover()
        self.assertTrue(manager.files[key]["path"].is_file())
        self.assertFalse((self.root / "preview-recorded").exists())
        for suffix in ("no_label", "badlabel", "hasextra"):
            self.assertEqual((self.root / ("preview-" + suffix) / "source").read_bytes(), self.raw)
        self.assertTrue((self.root / "preview-hasextra" / "other").is_file())
        manager.close()

    def test_history_compares_full_bytes_and_excludes_trash_cache_and_unfinished(self):
        def match():
            return self.send("jobs/duplicates", "changed_name.JPG").json

        key = self.send("jobs").json["id"]
        self.assertFalse(match()["matches"])
        self.finish()
        self.assertEqual(match()["matches"][0]["id"], key)
        self.assertFalse(self.send("jobs/duplicates", raw=b"X" + self.raw[1:]).json["matches"])
        source = self.queue.path / key / "input"
        source.write_bytes(b"x" + self.raw[1:])
        self.assertEqual(match(), dict(matches=[], unavailable=1))
        self.assertEqual(self.post("previews", job=key).status_code, 400)
        self.assertEqual(self.post("jobs/" + key + "/retry").status_code, 400)
        self.assertEqual(len(list(self.queue.path.iterdir())), 1)
        source.write_bytes(self.raw)
        with self.queue.catalog.db(True) as db:
            db.execute("UPDATE jobs SET meta=json_remove(meta,'$.mediaHashes') WHERE id=?", (key,))
        self.assertEqual(match()["matches"][0]["id"], key)
        self.queue.add(io.BytesIO(self.raw), "cache.jpg", 0.3, sample="cache")
        self.finish()
        self.assertEqual(len(match()["matches"]), 1)
        self.assertEqual(self.post("trash", ids=[key]).status_code, 200)
        self.assertFalse(match()["matches"])

    def test_live_and_snapshot_plans_and_reset(self):
        for value in ["bad", '{"focus":[0,0,5,4]}', '{"light":1}']:
            self.assertEqual(self.send("jobs", plan=value).status_code, 400)
            self.assertEqual(self.send("live", plan=value).status_code, 400)
        self.assertEqual(self.send("live", plan='{"light":true}').json["passes"], 2)
        key = self.send("jobs", camera="1", plan='{"light":true}').json["id"]
        job = self.finish()
        self.assertEqual((job["kind"], job["passes"], len(job["plates"])), ("camera", 2, 2))
        self.assertEqual(self.post("previews", job=key).status_code, 200)
        self.assertEqual(self.post("jobs/" + key + "/retry").json["plan"], {"light": True})
        self.assertEqual(self.finish()["passes"], 2)
        self.assertNotIn("plan", self.post("jobs/" + key + "/retry", plan={}).json)
        self.assertEqual(self.finish()["passes"], 1)

    def test_queue_order_and_priority_cancellation_are_durable(self):
        ids = [self.send("jobs").json["id"] for _ in range(3)]
        self.assertEqual(self.post("queue", paused="false").status_code, 400)
        self.assertEqual(self.post("queue", paused=True, next=ids[1]).status_code, 400)
        self.assertTrue(self.post("queue", paused=True).json["paused"])
        for i in (2, 1, 2):
            self.assertEqual(self.post("queue", next=ids[i]).status_code, 200)
        self.assertEqual([v["id"] for v in self.queue.pulse()["active"]], ids[::-1])
        self.queue.catalog.resume()
        self.queue.catalog.cancel(ids[2])
        self.assertEqual(self.post("queue", next=ids[2]).status_code, 409)
        seen = []
        original = self.queue.process_job

        def handle(job):
            seen.append(job["id"])
            original(job)

        self.queue.process_job = handle
        self.queue.start()
        time.sleep(0.12)
        self.assertFalse(seen)
        self.assertFalse(self.post("queue", paused=False).json["paused"])
        wait_for(lambda: not self.queue.pulse()["active"])
        self.assertEqual(seen, [ids[1], ids[0]])

    def hold(self):
        self.send("jobs", plan='{"light":true}')
        job = self.queue.catalog.take_next()
        entered = threading.Event()
        release = threading.Event()

        def read(*_):
            entered.set()
            release.wait(5)
            return [reading()]

        self.queue.engine.read = read
        worker = threading.Thread(target=self.queue.process_job, args=(job,))
        worker.start()
        self.assertTrue(entered.wait(5))
        self.post("queue", paused=True)
        release.set()
        wait_for(lambda: self.queue.held == job["id"])
        return job["id"], worker

    def test_worker_resumes_same_pass(self):
        key, worker = self.hold()
        self.assertEqual(self.queue.pulse()["active"][0]["processed"], 1)
        self.post("queue", paused=False)
        worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(self.queue.catalog.get(key)["state"], "done")
        self.assertIsNone(self.queue.held)

    def test_cancel_while_worker_paused(self):
        key, worker = self.hold()
        self.post("jobs/" + key + "/cancel")
        worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(self.queue.catalog.get(key)["state"], "cancelled")
        self.assertTrue(self.queue.pulse()["paused"])
        self.assertFalse((self.queue.path / key / "results").exists())

    def test_read_only_bench_summaries_and_input_guard(self):
        self.send("jobs")
        job = self.finish()
        original = self.queue.catalog.catalog()
        key = job["id"]
        for source in [dict(job=key), dict(sample="avenue")]:
            a = self.post("trials", **source, threshold=0.95)
            self.assertEqual(a.status_code, 200)
            self.assertFalse(a.json["reused"])
            self.assertEqual(len(a.json["before"]["plates"]), 2)
            self.assertEqual(a.json["after"]["plates"], [])
            b = self.post("trials", **source, threshold=0.30)
            self.assertEqual(b.json["before"], b.json["after"])
            self.assertTrue(b.json["reused"])
        self.assertFalse(list(self.root.glob("preview-*")))
        self.assertEqual(original, self.queue.catalog.catalog())
        url = "jobs/" + key + "/retry"
        for data in (dict(digest=1), dict(digest="0" * 64), dict(batch="?" * 3)):
            self.assertEqual(self.post(url, **data).status_code, 400)
        rerun = self.post(url, batch="ed14", digest=job["mediaHashes"]["input"], threshold=0.95)
        self.assertEqual(rerun.json["batch"], "ed14")
        self.assertEqual(self.finish()["plates"], [])
        file = self.queue.path / key / "input"
        file.write_bytes(self.raw[:-1] + b"X")
        self.assertEqual(self.post("trials", job=key, threshold=0.3).status_code, 400)
        self.assertEqual(self.post(url, digest=job["mediaHashes"]["input"]).status_code, 400)
        file.unlink()
        self.assertEqual(self.post("trials", job=key, threshold=0.3).status_code, 400)

    def test_bench_rejects_video_samples_mixed_ids_and_work_in_progress(self):
        key = self.send("jobs").json["id"]
        self.assertEqual(self.post("trials", job=key, threshold=0.3).status_code, 409)
        for body in (
            dict(job=key, sample="van"),
            dict(sample="clip"),
            dict(sample=[]),
            dict(sample="van", plan={"light": 1}),
            dict(sample="van", enhanced="0"),
            {},
        ):
            self.assertEqual(self.post("trials", **body, threshold=0.3).status_code, 400)
        self.assertEqual(self.post("trials", job="missing", threshold=0.3).status_code, 404)

    def make_video(self):
        asset = self.root / "fixture.mp4"
        with media.encoder(asset, 220, 128, 10) as sink:
            for i in range(12):
                sink.write(np.full((128, 220, 3), 52 + i * 15, np.uint8).tobytes())
        return asset.read_bytes()

    @unittest.skipUnless(media.ffmpeg_path(), "needs libx264")
    def test_strip_is_bounded_and_seekable_without_inference(self):
        raw = self.make_video()
        info = self.send("previews", "view.mp4", raw).json
        uri = "previews/" + info["id"]
        with patch.object(
            self.queue.engine, "read", side_effect=AssertionError("unexpected inference")
        ):
            for start, end, expected in (
                (0, 12, [0, 2, 4, 7, 9, 11]),
                (5, 9, [5, 6, 7, 8]),
                (8, 9, [8]),
            ):
                data = self.post(uri + "/strip", start=start, end=end).json
                self.assertEqual([r["index"] for r in data["rows"]], expected)
                for r in data["rows"]:
                    thumb = media.decode_image(base64.b64decode(r["image"].split(",")[1]))
                    self.assertLessEqual(max(thumb.shape), 224)
                    self.assertAlmostEqual(thumb.mean(), 52 + r["index"] * 15, delta=14)
            for start, end in ((False, 2), ("a", 3), (0, 13), (-1, 10), (6, 6), (1, 2.0)):
                self.assertEqual(self.post(uri + "/strip", start=start, end=end).status_code, 400)
        self.assertFalse(self.queue.pulse()["active"])
        self.post(uri + "/close")
        self.assertEqual(self.post(uri + "/strip", start=0, end=12).status_code, 409)

    @unittest.skipUnless(media.ffmpeg_path(), "needs libx264")
    def test_exact_source_span_clock_and_limited_inference(self):
        raw = self.make_video()
        data = self.send("previews", "car.mp4", raw).json
        self.assertEqual((data["frames"], data["fps"]), (12, 10))
        key = "previews/" + data["id"]
        frame = self.post(key + "/frame", index=8).json
        self.assertAlmostEqual(
            media.decode_image(base64.b64decode(frame["image"].split(",")[1])).mean(), 172, delta=10
        )
        self.assertEqual(self.post(key + "/frame", index=12).status_code, 400)
        self.assertEqual(
            self.post(key + "/compare", threshold=0.5, index=8, enhanced=True).json["after"]["passes"],
            1,
        )
        self.post(key + "/close")
        origin = 1740000000000
        self.assertEqual(
            self.send(
                "jobs",
                "car.mp4",
                raw,
                segment=json.dumps(dict(start=4, end=9, fps=999)),
                context=json.dumps(
                    dict(captured=origin, station="南门", direction="out", timeSource="filename")
                ),
                plan='{"light":true}',
            ).status_code,
            202,
        )
        with patch.object(self.queue.engine, "read", wraps=self.queue.engine.read) as infer:
            job = self.finish()
            self.assertEqual(infer.call_count, 10)
        self.assertEqual(job["frames"], 5)
        self.assertEqual(job["segment"], dict(start=4, end=9, total=12, offsetMs=400, fps=10))
        self.assertEqual(job["context"]["captured"], origin + 400)
        self.assertEqual(job["context"]["timeSource"], "video")
        self.assertEqual(job["plates"][0]["hits"], 5)
        folder = self.queue.path / job["id"]
        self.assertEqual((folder / "input").read_bytes(), raw)
        self.assertEqual(len(json.loads((folder / "results/timeline.json").read_bytes())), 5)
        cap = cv2.VideoCapture(str(folder / "results/view.mp4"))
        try:
            for i in range(4, 9):
                ok, frame = cap.read()
                self.assertTrue(ok)
                self.assertAlmostEqual(frame.mean(), 52 + 15 * i, delta=14)
            self.assertFalse(cap.read()[0])
        finally:
            cap.release()
        matches = self.send("jobs/duplicates", "other.mp4", raw).json["matches"]
        self.assertEqual((matches[0]["start"], matches[0]["end"]), (4, 9))
        self.assertFalse(self.client.get("/api/storage/audit?verify=1").json["rows"][0]["issues"])
        route = "jobs/" + job["id"] + "/retry"
        self.assertEqual(self.post(route).json["segment"], job["segment"])
        self.assertNotIn("segment", self.post(route, segment=None).json)
        self.assertEqual(self.post(route, segment=dict(start=11, end=12)).status_code, 202)
        for length in (5, 12, 1):
            self.assertEqual(self.finish()["frames"], length)

    @unittest.skipUnless(media.ffmpeg_path(), "needs libx264")
    def test_invalid_ranges_rejected_before_queuing(self):
        raw = self.make_video()
        for value in (
            "{",
            "true",
            "[]",
            "{}",
            '{"start":false,"end":1}',
            '{"start":0,"end":13}',
            '{"start":4,"end":4}',
            '{"start":0.1,"end":1}',
        ):
            self.assertEqual(self.send("jobs", "a.mp4", raw, segment=value).status_code, 400)
        self.assertEqual(self.send("jobs", segment='{"start":0,"end":1}').status_code, 400)
        self.assertEqual(
            self.send(
                "jobs",
                "a.mp4",
                raw,
                segment='{"start":9,"end":12}',
                context='{"captured":4102444799999}',
            ).status_code,
            400,
        )
        self.assertFalse(list(self.queue.path.iterdir()))
        self.assertFalse(self.queue.pulse()["active"])
