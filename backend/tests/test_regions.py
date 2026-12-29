"""Region edits, stale writes, privacy and export invariants on a disposable catalog."""

import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from roadlens.api import create_app
from roadlens.config import InvalidInput
from roadlens.dataset import partitions
from roadlens.media import jpeg
from roadlens.recognition import warp_corners
from roadlens.regions import bounds
from roadlens.repository import crop_name

from .test_workflow import Stub, reading

POINTS = [[30, 40], [90, 40], [90, 60], [30, 60]]


class RegionStub(Stub):
    def read_region(self, image, points, coords, layout):
        p = reading("沪AD58271")
        p.info.update(score=None, box=coords, points=points, layout=layout)
        p.crop = warp_corners(image, np.float32(points))
        return p


class RegionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.app = create_app(self.root, RegionStub(), start=False)
        self.app.testing = True
        self.client = self.app.test_client()
        self.queue = self.app.extensions["queue"]
        self.addCleanup(self.queue.shutdown)
        self.headers = {"X-RoadLens": "1"}
        self.body = dict(layout="单层", points=POINTS, number="沪a·d58271", note="核对", count=0)

    def post(self, path, body):
        return self.client.post("/api/" + path, json=body, headers=self.headers)

    def image(self, value=245, detection=False, sample=None):
        raw = jpeg(np.full((128, 220, 3), value, np.uint8))
        job = self.queue.add(
            io.BytesIO(raw), "私人文件名.jpg", 0.3 if detection else 0.95, sample=sample
        )
        self.queue.process_job(self.queue.catalog.take_next())
        self.id = job["id"]
        self.url = "jobs/" + self.id
        self.folder = self.queue.path / self.id / "results"
        return self.id

    def details(self):
        return self.client.get("/api/" + self.url).json

    def write(self, **kwargs):
        return self.post(self.url + "/regions", dict(self.body, **kwargs))

    def archive(self, keys, mode="dataset"):
        result = self.post("bundles", dict(ids=keys, mode=mode))
        self.assertEqual(result.status_code, 202, result.data)
        self.queue.bundles.worker.join(10)
        self.assertEqual(self.queue.bundles.snapshot()["state"], "done")
        with self.client.get("/api/bundles/" + result.json["id"] + "/download") as res:
            return zipfile.ZipFile(io.BytesIO(res.data))

    def test_region_preview_add_and_readonly_fields(self):
        self.image(sample="avenue")
        result = self.post(self.url + "/regions/preview", self.body)
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json["crop"].startswith("data:image/jpeg;base64,"))
        self.assertIsNone(result.json["score"])
        self.assertFalse(self.details()["plates"])
        self.assertEqual(self.write().status_code, 409)
        self.assertEqual(self.write(save=True, number="").status_code, 400)
        self.assertEqual(self.details()["sample"], "avenue")
        result = self.write(save=True, score=1, ocr=1, color="spurious")
        self.assertEqual(result.status_code, 200)
        job = result.json["job"]
        self.assertIsNone(job["sample"])
        self.assertEqual(job["reviews"][0]["note"], "核对")
        p = job["plates"][0]
        self.assertEqual((p["version"], p["origin"], p["number"]), (1, "manual", "沪AD58271"))
        self.assertEqual(p["ocr"], 0.97)
        self.assertEqual(p["color"], "绿色")
        self.assertIsNone(p["score"])
        self.assertEqual(p["decision"], "confirmed")
        self.assertEqual(self.write().status_code, 409)
        self.assertEqual(self.write(count=1).status_code, 409)
        self.assertEqual(self.post(self.url + "/regions/preview", self.body).json["overlap"], 0)
        with self.client.get("/api/" + self.url + "/assets/" + crop_name(p)) as res:
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.data, (self.folder / crop_name(p)).read_bytes())
        self.assertFalse(self.client.get("/api/jobs").json["jobs"][0]["plates"][0].get("points"))

    def test_redaction_preserves_original_and_corrected_area_and_prior_crop(self):
        self.image(detection=True)
        body = dict(
            count=2,
            idx=0,
            version=0,
            points=[[60, 38], [110, 38], [110, 59], [60, 59]],
            number="沪A66666",
            layout="双层",
        )
        self.assertEqual(self.write(**dict(body, version=1)).status_code, 409)
        self.assertEqual(
            self.write(**dict(body, points=[[2, 2], [30, 2], [30, 10], [2, 10]])).status_code, 400
        )
        self.assertEqual(self.write(**body).status_code, 200)
        self.assertEqual(self.write(**body).status_code, 409)
        job = self.details()
        p = job["plates"][0]
        self.assertEqual((p["origin"], p["layout"], p["decision"]), ("refined", "双层", "corrected"))
        self.assertEqual(p["maskBox"], [30, 38, 110, 60])
        prior = job["regionHistory"][0]["prior"]
        self.assertEqual(prior["score"], 0.91)
        self.assertNotEqual(crop_name(prior), crop_name(p))
        self.assertTrue((self.folder / crop_name(prior)).exists())
        self.assertEqual(self.write(**dict(body, version=1)).status_code, 200)
        job = self.details()
        self.assertEqual(len(job["regionHistory"]), 2)
        self.assertEqual(
            self.post(
                self.url + "/review", dict(changes=[dict(idx=0, version=2, decision="ignored")])
            ).status_code,
            200,
        )
        image = self.post(self.url + "/render", dict(mode="redacted"))
        frame = cv2.imdecode(np.frombuffer(image.data, np.uint8), cv2.IMREAD_COLOR)
        self.assertTrue(all(frame[50, x].mean() < 40 for x in (32, 70, 108)))
        self.assertGreater(frame[8, 15].mean(), 200)
        with self.archive([self.id], "report") as z:
            self.assertIn("选区调整", z.read("report.html").decode())
            self.assertEqual(z.read("crops/001-1.jpg"), (self.folder / "area-0-2.jpg").read_bytes())
        self.assertEqual(self.post("delete", dict(ids=[self.id])).status_code, 200)
        self.assertFalse(self.folder.exists())
        with self.queue.catalog.db() as db:
            self.assertFalse(db.execute("SELECT * FROM region_history").fetchall())

    def test_reject_invalid_points_stale_jobs_and_rollback_disk_failure(self):
        self.image()
        for pts in (
            [],
            POINTS[:3],
            POINTS[::-1],
            [[0, 0], [42, 0], [2, 1], [0, 28]],
            [[True, 0], *POINTS[1:]],
            [[0, 0], [222, 0], [222, 26], [0, 26]],
            [[0, 0], [5, 0], [5, 2], [0, 2]],
            [[0, 0], [120, 34], [0, 34], [120, 0]],
        ):
            self.assertEqual(self.write(points=pts).status_code, 400, pts)
        with self.assertRaises(InvalidInput):
            bounds([[0, 0], [4096, 0], [4096, 3000], [0, 3000]], 4096, 3000)
        for body in (
            dict(idx=True),
            dict(idx=-1),
            dict(note="x" * 201),
            dict(layout="自动"),
            dict(number="=1+1"),
        ):
            self.assertEqual(self.write(**body).status_code, 400)
        self.queue.bundles.busy.add(self.id)
        self.assertEqual(self.write().status_code, 409)
        self.queue.bundles.busy.clear()
        with patch("roadlens.regions.os.replace", side_effect=OSError("disk full")):
            failed = self.write()
            self.assertEqual(failed.status_code, 507)
            self.assertIn("可用空间", failed.json["error"])
        self.assertFalse(self.details()["plates"])
        self.assertFalse(list(self.folder.glob("area-*.jpg")))
        with self.queue.catalog.db(True) as db:
            db.execute("UPDATE jobs SET kind='video'")
        self.assertEqual(self.write().status_code, 409)
        self.assertEqual(self.post("bundles", dict(ids=[self.id], mode="dataset")).status_code, 400)

    def test_dataset_rejects_empty_pending_and_invalid_pose(self):
        for detection in (False, True):
            self.image(detection=detection)
            response = self.post("bundles", dict(ids=[self.id], mode="dataset"))
            self.assertEqual(response.status_code, 400)
            self.assertFalse(self.queue.bundles.snapshot())
        self.post(
            self.url + "/review",
            dict(
                changes=[
                    dict(idx=0, version=0, decision="confirmed"),
                    dict(idx=1, version=0, decision="ignored"),
                ]
            ),
        )
        error = self.post("bundles", dict(ids=[self.id], mode="dataset"))
        self.assertEqual(error.status_code, 400)
        self.assertIn("角点", error.json["error"])

    def test_yolo_and_ocr_export_split_and_privacy(self):
        a = self.image(90)
        self.write(number="沪A13579")
        b = self.image(100)
        self.write(number="京A88888", layout="双层")
        c = self.image(110)
        self.write(number="沪A13579")
        with self.archive([a, b, c]) as z:
            self.assertIsNone(z.testzip())
            self.assertIn("kpt_shape: [4, 2]", z.read("data.yaml").decode())
            payload = json.loads(z.read("annotations.json"))
            self.assertEqual(payload["summary"], dict(train=2, val=1, plates=3, duplicates=0))
            self.assertNotIn("私人", str(payload))
            self.assertNotIn("核对", str(payload))
            self.assertNotIn("沪AD58271", str(payload))
            rows = z.read("ocr.tsv").decode().splitlines()
            self.assertEqual(len(rows), 4)
            for i, item in enumerate(payload["images"]):
                self.assertIn(item["image"], z.namelist())
                self.assertIn(item["regions"][0]["crop"], z.namelist())
                line = z.read(item["labels"]).decode().split()
                self.assertEqual(len(line), 13)
                self.assertEqual(int(line[0]), int(i == 1))
                self.assertAlmostEqual(float(line[1]), 60 / 220)
                self.assertAlmostEqual(float(line[4]), 20 / 128)
                self.assertTrue(all(0 <= float(x) <= 1 for x in line[1:]))
                self.assertIn(item["regions"][0]["number"], rows[i + 1])
        with self.archive([a, c]) as z:
            self.assertNotIn("data.yaml", z.namelist())
            self.assertEqual(json.loads(z.read("annotations.json"))["summary"]["val"], 0)

    def test_transitive_split_keeps_identical_views_and_shared_numbers_together(self):
        def make(*numbers):
            return dict(plates=[dict(number=n, decision="confirmed") for n in numbers])

        jobs = [make("A"), make("B", "C"), make("B", "A"), make("D"), make("E")]
        split = partitions(jobs, ["1", "2", "3", "3", "4"])
        self.assertEqual(split, ["train", "train", "train", "train", "val"])

    def test_different_plates_from_one_video_stay_together(self):
        frames = [
            dict(plates=[dict(number=n, decision="confirmed")], frameSource=dict(job=key))
            for n, key in [("A", "one"), ("B", "two"), ("C", "one")]
        ]
        self.assertEqual(partitions(frames, ["a", "b", "c"]), ["train", "val", "train"])

    def test_frame_api_validation_provenance_and_independent_file(self):
        self.image()
        self.assertEqual(self.post(self.url + "/frames", {"frame": 0}).status_code, 409)
        with self.queue.catalog.db(True) as db:
            db.execute("""UPDATE jobs SET kind='video',
              meta=json_patch(meta,'{"frames":90,"fps":25,"context":{"captured":1750000000000,"direction":"in","station":"A"}}')""")
        for invalid in (-1, 90, None, "1", False, 2.3):
            self.assertEqual(self.post(self.url + "/frames", {"frame": invalid}).status_code, 400)
        initial = self.details()
        data = jpeg(np.full((100, 200, 3), 234, np.uint8))
        with patch("roadlens.queue.media.still", return_value=data) as seek:
            with self.client.get("/api/" + self.url + "/frames/10.jpg") as res:
                self.assertEqual(res.data, data)
                self.assertEqual(res.mimetype, "image/jpeg")
            response = self.post(self.url + "/frames", dict(frame=10, enhanced=True, threshold=0.3))
            seek.assert_called_with(self.folder / "view.mp4", 10)
        self.assertEqual(response.status_code, 202)
        self.assertEqual(initial, self.details())
        task = response.json
        key = task["id"]
        self.assertTrue(task["enhanced"])
        self.assertEqual(task["kind"], "image")
        self.assertEqual(task["frameSource"], dict(job=self.id, frame=10, sample=None, at=0.4))
        self.assertEqual(
            task["context"],
            dict(
                station="", direction="unknown", captured=1750000000400, version=1, timeSource="video"
            ),
        )
        self.assertEqual(self.post("delete", dict(ids=[self.id])).status_code, 200)
        self.queue.process_job(self.queue.catalog.take_next())
        self.assertEqual(self.queue.catalog.get(key)["state"], "done")
        with self.client.get("/api/jobs/" + key + "/source") as res:
            self.assertEqual(res.data, data)
        self.assertEqual(self.queue.retry(key)["frameSource"], task["frameSource"])

    def test_time_source_validation(self):
        self.image()
        values = dict(id=self.id, station="A", direction="in", captured=1750000000000, version=0)
        self.assertEqual(
            self.post("context", dict(changes=[dict(values, timeSource="unknown")])).status_code, 400
        )
        self.assertEqual(
            self.post("context", dict(changes=[dict(values, timeSource="exif")])).status_code, 200
        )
        self.assertEqual(self.details()["context"]["timeSource"], "exif")
        self.assertEqual(
            self.post(
                "context", dict(changes=[dict(values, captured=None, timeSource="filename", version=1)])
            ).status_code,
            200,
        )
        self.assertNotIn("timeSource", self.details()["context"])
