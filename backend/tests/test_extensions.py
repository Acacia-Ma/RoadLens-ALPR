"""Registry, metadata, enhanced mode, ZIP content and export concurrency."""

import csv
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
from roadlens.api import create_app
from roadlens.media import jpeg
from roadlens.tiles import analyze

from .test_workflow import Stub, reading


class OperationsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.app = create_app(self.root, Stub(), start=False)
        self.app.testing = True
        self.queue = self.app.extensions["queue"]
        self.addCleanup(self.queue.shutdown)
        self.client = self.app.test_client()
        self.headers = {"X-RoadLens": "1"}

    def post(self, path, body):
        return self.client.post("/api/" + path, headers=self.headers, json=body)

    def listing(self):
        return self.client.get("/api/jobs").json

    def preview(self, raw):
        return self.client.post(
            "/api/registry/preview", headers=self.headers, data={"file": (io.BytesIO(raw), "list.csv")}
        )

    def image(self, name="车辆.jpg", **options):
        raw = jpeg(np.full((128, 220, 3), 246, np.uint8))
        response = self.client.post(
            "/api/jobs", headers=self.headers, data={"file": (io.BytesIO(raw), name), **options}
        )
        self.assertEqual(response.status_code, 202, response.data)
        self.queue.process_job(self.queue.catalog.take_next())
        return self.client.get("/api/jobs/" + response.json["id"]).json

    def test_csv_validation_preview_and_atomic_updates(self):
        raw = '车牌号,分组,备注,有效期\n沪a·d58271,关注,"含,逗号",2030-01-10\n浙A88888,访客,,'
        for encoding in ("utf-8-sig", "gb18030"):
            result = self.preview(raw.encode(encoding)).json["rows"]
            self.assertEqual(result[0]["number"], "沪AD58271")
            self.assertEqual(result[0]["note"], "含,逗号")
        self.assertEqual(len(self.listing()["registry"]), 0)
        self.assertEqual(self.post("registry", {"rows": result}).status_code, 200)
        actual = self.preview(raw.encode()).json["rows"]
        self.assertEqual(actual[0]["version"], 1)
        actual[0]["note"] = "modified"
        actual[1]["version"] = 0
        self.assertEqual(self.post("registry", {"rows": actual}).status_code, 409)
        self.assertNotIn("modified", [m["note"] for m in self.listing()["registry"]])
        for text in [
            "沪A12345,错误",
            "沪A12345,常驻,,2026-02-30",
            "沪A12345\n沪a·12345",
            "车牌号,有效期",
            "",
        ]:
            self.assertEqual(self.preview(text.encode()).status_code, 400)
        self.assertEqual(
            self.post("registry", {"rows": self.listing()["registry"], "remove": True}).status_code, 200
        )
        self.assertFalse(self.listing()["registry"])

    def test_registry_accepts_both_languages_and_keeps_user_data(self):
        raw = (
            "Plate number,Group,Notes,Expiry\n"
            '沪a·d58271,Watchlist,"访客, {0}",2030-01-10\n'
            "浙A88888,visitor,Other,\n"
            "京A66666,Resident,出口,\n"
            "京B66666,Other,待复核,"
        )
        rows = self.preview(raw.encode("utf-8-sig")).json["rows"]
        self.assertEqual([r["group"] for r in rows], ["关注", "访客", "常驻", "其他"])
        self.assertEqual([r["note"] for r in rows], ["访客, {0}", "Other", "出口", "待复核"])
        self.assertEqual(self.post("registry", {"rows": rows}).status_code, 200)
        self.headers["X-RoadLens-Language"] = "en"
        zh = "车牌号,分组,备注,有效期\n沪AD58271,常驻,Entry,"
        item = self.preview(zh.encode("gb18030")).json["rows"][0]
        self.assertEqual((item["version"], item["group"], item["note"]), (1, "常驻", "Entry"))
        self.assertEqual(self.preview(raw.encode()).json["rows"][0]["version"], 1)

    def test_language_is_per_request_including_dynamic_validation(self):
        self.headers["X-RoadLens-Language"] = "en"
        bad = self.preview("Plate number,Group\n沪AD58271,invalid".encode())
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.json["error"], "Row 2 · Choose Resident, Visitor, Watchlist or Other.")
        self.assertIn("Row 2", self.preview("沪A88888\n沪a88888".encode()).json["error"])
        self.assertIn(
            "Notes accepts up to 120",
            self.preview(("沪A88888,Resident," + "x" * 121).encode()).json["error"],
        )
        self.assertEqual(self.post("bundles", {}).json["error"], "Choose what to export.")
        for locale in ("zh", "unknown", "../../en"):
            self.headers["X-RoadLens-Language"] = locale
            self.assertEqual(self.post("bundles", {}).json["error"], "请选择导出内容")

    def test_capture_context_and_watch_acknowledgement(self):
        self.post("registry", {"rows": [dict(number="沪AD58271", group="关注")]})
        context = dict(captured=1750000000000, station="西门", direction="in")
        job = self.image(context=json.dumps(context), enhanced="1")
        self.assertTrue(job["enhanced"])
        self.assertEqual(job["passes"], 1)
        self.assertEqual(job["context"], dict(context, version=1))
        key = job["id"]
        change = dict(id=key, direction="out", station="西门", captured=1750003600000, version=1)
        self.assertEqual(self.post("context", {"changes": [change]}).status_code, 200)
        self.assertEqual(self.post("context", {"changes": [change]}).status_code, 409)
        self.assertEqual(self.listing()["jobs"][0]["context"]["direction"], "out")
        self.assertEqual(
            self.post(
                "context", {"changes": [dict(change, version=2, captured="yesterday")]}
            ).status_code,
            400,
        )
        ack = dict(job=key, idx=0, version=0, number="沪AD58271")
        self.assertEqual(self.post("acknowledge", {"changes": [ack]}).status_code, 200)
        self.assertTrue(self.listing()["jobs"][0]["plates"][0]["handled"])
        self.post(
            "jobs/" + key + "/review",
            {"changes": [dict(idx=0, version=0, number="沪A33333", decision="confirmed")]},
        )
        self.assertFalse(self.listing()["jobs"][0]["plates"][0]["handled"])
        self.assertEqual(self.post("acknowledge", {"changes": [ack]}).status_code, 409)
        self.assertEqual(self.post("delete", {"ids": [key]}).status_code, 200)
        self.assertEqual(len(self.listing()["registry"]), 1)

    def download(self, ids, mode):
        response = self.post("bundles", dict(ids=ids, mode=mode))
        self.assertEqual(response.status_code, 202, response.data)
        key = response.json["id"]
        self.queue.bundles.worker.join(timeout=10)
        status = self.client.get("/api/pulse").json["bundle"]
        self.assertEqual(status["state"], "done")
        path = "/api/bundles/" + key + "/download"
        with self.client.get(path) as res:
            self.assertIn(f"RoadLens-ALPR-{mode}-{key[:8]}.zip", res.headers["Content-Disposition"])
            self.assertEqual(len(res.data), status["size"])
            buf = io.BytesIO(res.data)
        self.assertEqual(self.client.get(path).status_code, 404)
        return zipfile.ZipFile(buf)

    def test_report_and_media_export_are_separate(self):
        jobs = [self.image("=SUM(A1).jpg"), self.image("<b>name</b>.jpg")]
        keys = [j["id"] for j in jobs]
        with self.download(keys, "report") as report:
            self.assertIsNone(report.testzip())
            self.assertEqual(len(json.loads(report.read("tasks.json"))), 2)
            self.assertIn("'=SUM(A1)", report.read("records.csv").decode("utf-8-sig"))
            self.assertNotIn("<b>name", report.read("report.html").decode())
            self.assertIn("crops/001-1.jpg", report.namelist())
        with self.download(keys, "redacted") as archive:
            self.assertEqual(archive.namelist(), ["redacted-001.jpg", "redacted-002.jpg"])
            raw = np.frombuffer(archive.read("redacted-001.jpg"), np.uint8)
            frame = cv2.imdecode(raw, cv2.IMREAD_COLOR)
            self.assertLess(frame[50, 50].mean(), 50)
            self.assertGreater(frame[10, 10].mean(), 200)
        with self.download(keys, "annotated") as archive:
            self.assertIn("annotated-002.jpg", archive.namelist())

    def test_report_and_dataset_language_do_not_change_the_source(self):
        detected = reading()
        detected.info["points"] = [[30, 40], [90, 40], [90, 60], [30, 60]]
        with patch.object(Stub, "read", return_value=[detected]):
            job = self.image("待复核.jpg", context=json.dumps(dict(station="入口", direction="out")))
        key = job["id"]
        change = dict(idx=0, version=0, decision="confirmed", number="沪AD58271", note="<b>入口</b>")
        self.assertEqual(self.post(f"jobs/{key}/review", {"changes": [change]}).status_code, 200)
        self.headers["X-RoadLens-Language"] = "en"
        with self.download([key], "report") as report:
            html = report.read("report.html").decode()
            self.assertIn('lang="en"', html)
            self.assertIn("<title>RoadLens-ALPR · Recognition report</title>", html)
            for value in (
                "Plate recognition report",
                "Confirmed",
                "Green · Single-row",
                "入口 Exit",
                "&lt;b&gt;入口&lt;/b&gt;",
            ):
                self.assertIn(value, html)
            rows = list(csv.reader(io.StringIO(report.read("records.csv").decode("utf-8-sig"))))
            self.assertEqual(rows[0][:5], ["Index", "Filename", "Import time", "Site", "Direction"])
            self.assertEqual(rows[1][1], "待复核.jpg")
            self.assertEqual(rows[1][3:5], ["入口", "Exit"])
            self.assertEqual(rows[1][6:10], ["沪AD58271", "沪AD58271", "Green", "Single-row"])
            raw = report.read("tasks.json")
            plate = json.loads(raw)[0]["plates"][0]
            self.assertEqual(
                (plate["color"], plate["layout"], plate["note"]), ("绿色", "单层", "<b>入口</b>")
            )
        with self.download([key], "dataset") as archive:
            self.assertIn("RoadLens-ALPR · YOLO26 plate dataset", archive.read("README.txt").decode())
            self.assertIn("沪AD58271", archive.read("ocr.tsv").decode())
        self.headers.pop("X-RoadLens-Language")
        with self.download([key], "report") as report:
            self.assertIn("车牌识别报告", report.read("report.html").decode())
            self.assertEqual(raw, report.read("tasks.json"))

    def test_busy_lock_and_cancellation(self):
        key = self.image()["id"]
        gate = threading.Event()

        def fake(*args):
            gate.wait(5)
            return b"mock"

        with patch("roadlens.bundles.exports.render_image", fake):
            bundle = self.post("bundles", dict(ids=[key], mode="redacted")).json
            try:
                self.assertEqual(self.post("delete", {"ids": [key]}).status_code, 409)
                self.assertEqual(self.post("bundles", dict(ids=[key], mode="report")).status_code, 409)
                self.post("bundles/" + bundle["id"] + "/cancel", {})
            finally:
                gate.set()
        self.queue.bundles.worker.join(timeout=5)
        self.assertIsNone(self.queue.bundles.snapshot())
        self.assertEqual(self.post("delete", {"ids": [key]}).status_code, 200)

    def test_tiles_coordinates_and_suppression(self):
        frame = np.zeros((600, 1000, 3), np.uint8)
        original = reading(left=401)
        other = reading(left=21)
        other.info["points"] = [[21, 40], [81, 40], [81, 60], [21, 60]]
        other.info["score"] = 0.99
        engine = Stub()
        with patch.object(engine, "read", side_effect=[[original], [], [], [other], []]):
            hits, passes = analyze(frame, engine, 0.3, lambda *args: None)
        self.assertEqual(passes, 5)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].info["points"][0], [401, 40])
        self.assertEqual(hits[0].info["maskBox"], original.info["box"])
