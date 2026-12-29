"""Decode the generated video to verify exact frame boundaries and masking."""

import io
import json
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from roadlens import clips, media
from roadlens.api import create_app
from roadlens.config import InvalidInput, StaleRecord

from .test_workflow import Stub


class IntervalTest(unittest.TestCase):
    def test_rejects_invalid_ranges_and_stale_track_versions(self):
        job = dict(
            kind="video",
            state="done",
            frames=90,
            plates=[dict(version=3, first=15, last=43, decision="confirmed")],
        )
        for raw in (
            None,
            {},
            [],
            {"start": 0},
            dict(start=-1, end=10),
            dict(start=3.5, end=4),
            dict(start=0, end=False),
            dict(start=2, end=2),
            dict(start=4, end=2),
            dict(start=0, end=91),
            dict(start=1, end=2, tracks=[[0, 3]]),
        ):
            with self.assertRaises(InvalidInput):
                clips.interval(job, raw)
        self.assertEqual(clips.interval(job, dict(start=0, end=90)), (0, 90))
        self.assertEqual(clips.interval(job, dict(start=43, end=44, tracks=[[0, 3]])), (43, 44))
        for check in ([[0, 2]], [[2, 1]]):
            with self.assertRaises(StaleRecord):
                clips.interval(job, dict(start=15, end=40, tracks=check))
        for field in (None, [], [True, 3], [0], ["0", "3"]):
            with self.assertRaises(InvalidInput):
                clips.interval(job, dict(start=15, end=40, tracks=[field]))
        job["plates"][0]["decision"] = "ignored"
        with self.assertRaises(StaleRecord):
            clips.interval(job, dict(start=15, end=40, tracks=[[0, 3]]))


@unittest.skipUnless(media.ffmpeg_path(), "requires an H.264 encoder")
class TestClips(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        app = create_app(self.root, Stub(), start=False)
        app.testing = True
        self.queue = app.extensions["queue"]
        self.addCleanup(self.queue.shutdown)
        self.client = app.test_client()
        asset = self.root / "fixture.mp4"
        with media.encoder(asset, 220, 128, 10) as sink:
            for i in range(12):
                sink.write(np.full((128, 220, 3), 64 + i * 14, np.uint8).tobytes())
        self.video = asset.read_bytes()
        self.id = self.add()
        self.span = dict(id=self.id, start=3, end=7, tracks=[[0, 0]])
        self.path = "jobs/" + self.id + "/render"

    def add(self):
        key = self.queue.add(io.BytesIO(self.video), "仅供本地验证.mp4", 0.3)["id"]
        self.queue.process_job(self.queue.catalog.take_next())
        self.assertEqual(self.queue.catalog.get(key)["frames"], 12)
        return key

    def post(self, path, **payload):
        return self.client.post("/api/" + path, headers={"X-RoadLens": "1"}, json=payload)

    def decode(self, raw, first, last):
        path = self.root / "decoded.mp4"
        path.write_bytes(raw)
        cap = cv2.VideoCapture(str(path))
        frames = []
        try:
            self.assertAlmostEqual(cap.get(cv2.CAP_PROP_FPS), 10, places=2)
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                frames.append(frame)
        finally:
            cap.release()
        self.assertEqual(len(frames), last - first)
        for i, frame in enumerate(frames, first):
            self.assertAlmostEqual(float(frame[103:112, 190:200].mean()), 64 + i * 14, delta=16)
        return frames

    def test_one_clip_preserves_inclusive_last_frame_and_masks_ignored_and_manual_regions(self):
        self.queue.catalog.review(self.id, [dict(idx=1, version=0, decision="ignored")])
        with self.post(
            self.path, mode="redacted", clip=self.span, regions=[[12, 85, 40, 99]]
        ) as result:
            self.assertEqual(result.status_code, 200)
            frames = self.decode(result.data, 3, 7)
            for frame in frames:
                for x, y in [(50, 50), (140, 50), (21, 92)]:
                    self.assertLess(frame[y, x].max(), 35)
        with self.post(self.path, mode="annotated", clip=dict(start=11, end=12)) as result:
            last = self.decode(result.data, 11, 12)[0]
            self.assertGreater(last[50, 140].min(), 160)
        self.assertEqual(self.post(self.path, mode="annotated", clip=None).status_code, 400)
        self.assertEqual(
            self.post(self.path, mode="redacted", clip=dict(start=0, end=13)).status_code, 400
        )
        self.assertFalse(self.queue.bundles.busy)

    def test_zip_numbers_do_not_leak_names_or_other_data_and_keep_selection_order(self):
        b = self.add()
        rows = [self.span, dict(id=b, start=0, end=3), dict(id=self.id, start=9, end=12)]
        result = self.post("bundles/clips", mode="redacted", clips=rows)
        self.assertEqual(result.status_code, 202)
        self.assertEqual(result.json["count"], 3)
        self.queue.bundles.worker.join(20)
        url = "/api/bundles/" + result.json["id"] + "/download"
        with self.client.get(url) as data, zipfile.ZipFile(io.BytesIO(data.data)) as z:
            self.assertEqual(sorted(z.namelist()), [f"clip-{i:03d}.mp4" for i in range(1, 4)])
            for i, r in enumerate(rows, 1):
                frames = self.decode(z.read(f"clip-{i:03d}.mp4"), r["start"], r["end"])
                self.assertTrue(all(frame[50, 50].max() < 35 for frame in frames))
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_invalid_request_cancel_and_truncated_timeline(self):
        for mode, rows, status in (
            ("other", [self.span], 400),
            ("redacted", [], 400),
            ("redacted", [self.span] * 101, 400),
            ("redacted", [None], 400),
            ("redacted", [self.span, dict(self.span, id="missing")], 404),
            ("redacted", [dict(self.span, tracks=[[0, 1]])], 409),
        ):
            self.assertEqual(self.post("bundles/clips", mode=mode, clips=rows).status_code, status)
            self.assertFalse(self.queue.bundles.busy)
        gate = threading.Event()
        entered = threading.Event()

        def wait(*args, **kwargs):
            entered.set()
            gate.wait(5)
            kwargs["progress"](0, 1)

        with patch("roadlens.clips.exports.render_video", side_effect=wait):
            current = self.post("bundles/clips", mode="annotated", clips=[self.span]).json
            self.assertTrue(entered.wait(3))
            try:
                self.assertEqual(self.post("trash", ids=[self.id]).status_code, 409)
                self.assertEqual(
                    self.post("bundles/clips", mode="redacted", clips=[self.span]).status_code, 409
                )
                self.post("bundles/" + current["id"] + "/cancel")
            finally:
                gate.set()
            self.queue.bundles.worker.join(10)
            self.assertIsNone(self.queue.bundles.current)
        (self.queue.path / self.id / "results" / "timeline.json").write_text(json.dumps([[]]))
        self.assertEqual(self.post(self.path, mode="redacted", clip=self.span).status_code, 400)
        self.assertFalse(self.queue.bundles.busy)

    def test_mismatched_video_and_same_length_track_are_rejected(self):
        root = self.queue.path / self.id / "results"
        path = root / "view.mp4"
        data = bytearray(path.read_bytes())
        data[-5] ^= 1
        path.write_bytes(data)
        response = self.post(self.path, mode="redacted", clip=self.span)
        self.assertEqual(response.status_code, 400)
        self.assertIn("view.mp4", response.json["error"])
        self.assertFalse(self.queue.bundles.busy)
        data[-5] ^= 1
        path.write_bytes(data)
        timeline = root / "timeline.json"
        frames = json.loads(timeline.read_bytes())
        frames[3][0][1] += 1
        timeline.write_text(json.dumps(frames, separators=(",", ":")))
        response = self.post(self.path, mode="redacted")
        self.assertEqual(response.status_code, 400)
        self.assertIn("timeline.json", response.json["error"])
        self.assertEqual(self.client.get(f"/api/jobs/{self.id}/assets/timeline.json").status_code, 400)

    def test_legacy_track_must_have_one_valid_box_per_frame_of_each_track(self):
        with self.queue.catalog.db(True) as db:
            db.execute("UPDATE jobs SET meta=json_remove(meta,'$.mediaHashes') WHERE id=?", (self.id,))
        file = self.queue.path / self.id / "results" / "timeline.json"
        frames = json.loads(file.read_bytes())
        with self.post(self.path, mode="redacted", clip=self.span) as res:
            self.assertEqual(res.status_code, 200)
        for row in (
            [],
            frames[4][:1],
            frames[4] * 2,
            [[0, -1, 0, 2, 3]],
            [[0, 1, 2, 3, 2000]],
            None,
            [[False, 10, 10, 50, 50]],
        ):
            bad = list(frames)
            bad[4] = row
            file.write_text(json.dumps(bad))
            self.assertEqual(self.post(self.path, mode="redacted", clip=self.span).status_code, 400)
            self.assertFalse(self.queue.bundles.busy)
        file.write_text("not JSON")
        self.assertEqual(self.post(self.path, mode="redacted", clip=self.span).status_code, 400)
