"""Exercise automatic intake in isolated workspaces without watching user directories."""

import io
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from roadlens.api import create_app
from roadlens.inbox import DEFAULT, Receipt, capture_time, log_file
from roadlens.queue import JobQueue

from .test_workflow import Stub


class InboxChecks(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name)
        app = create_app(self.root, Stub(), start=False)
        app.testing = True
        self.queue = app.extensions["queue"]
        self.addCleanup(self.queue.shutdown)
        self.client = app.test_client()
        self.inbox = self.queue.inbox
        self.one = dict(folder="一号入口", station="东区", direction="in")
        self.two = dict(folder="二号出口", station="东区", direction="out")
        self.cfg = dict(DEFAULT, version=0, enabled=True, channels=[self.one, self.two])
        self.first = self.inbox.root / self.one["folder"]
        self.second = self.inbox.root / self.two["folder"]
        pic = io.BytesIO()
        Image.new("RGB", (144, 80), "#506080").save(pic, format="JPEG")
        self.raw = pic.getvalue()

    def configure(self, **kwargs):
        return self.client.post(
            "/api/inbox", headers={"X-RoadLens": "1"}, json=dict(self.cfg, **kwargs)
        )

    def jobs(self):
        return self.client.get("/api/jobs").json["jobs"]

    def test_opt_in_only_directory_restrictions_and_version(self):
        self.assertFalse(self.inbox.config["enabled"])
        self.assertFalse(self.inbox.root.exists())
        self.inbox.scan()
        for folder in (
            ".",
            "..",
            "a:",
            "/",
            "~",
            r"..\elsewhere",
            "C:/temp",
            "one/two",
            "CON",
            "aux",
            "LPT1",
            "x" * 33,
        ):
            self.assertEqual(
                self.configure(channels=[dict(self.one, folder=folder)]).status_code, 400, folder
            )
        self.assertEqual(self.configure(channels=[self.one, self.one]).status_code, 400)
        self.assertEqual(self.configure(threshold=True).status_code, 400)
        self.assertEqual(self.configure(channels=[]).status_code, 400)
        self.assertFalse(self.inbox.root.exists())
        self.assertEqual(self.configure().status_code, 200)
        self.assertTrue(self.first.is_dir() and self.second.is_dir())
        self.assertEqual(self.configure().status_code, 409)
        self.assertEqual(self.configure(version=1, enabled=False).status_code, 200)
        (self.first / "off.jpg").write_bytes(self.raw)
        self.inbox.scan(1)
        self.inbox.scan(10)
        self.assertFalse(self.jobs())

    def test_channel_profile_snapshot_and_global_default(self):
        setting = dict(threshold=42, enhanced=True, plan=dict(light=True, focus=[0, 0, 8000, 9000]))
        self.one["profile"] = dict(setting, threshold=False)
        self.assertEqual(self.configure().status_code, 400)
        self.one["profile"] = setting
        self.assertEqual(self.configure().status_code, 200)
        (self.first / "a.jpg").write_bytes(self.raw)
        (self.second / "b.jpg").write_bytes(self.raw)
        self.inbox.scan(0)
        self.inbox.scan(5)
        jobs = {j["name"]: j for j in self.jobs()}
        self.assertEqual(jobs["a.jpg"]["plan"], setting["plan"])
        self.assertEqual(jobs["a.jpg"]["threshold"], 0.42)
        self.assertTrue(jobs["a.jpg"]["enhanced"])
        self.assertNotIn("plan", jobs["b.jpg"])
        self.assertEqual(jobs["b.jpg"]["threshold"], 0.3)
        self.assertEqual(self.inbox.status()["config"]["channels"][0]["profile"], setting)

    def test_incomplete_and_overwritten_files_dedupe_restart_and_independent_channels(self):
        self.configure(enhanced=True, threshold=52)
        path = self.first / "cam_20260529_142837.jpg"
        path.write_bytes(self.raw[:28])
        self.inbox.scan(0)
        self.inbox.scan(1)
        self.assertFalse(self.jobs())
        path.write_bytes(self.raw)
        self.inbox.scan(5)
        self.assertFalse(self.jobs())
        self.assertEqual(self.inbox.status()["waiting"], 1)
        self.inbox.scan(10)
        job = self.jobs()[0]
        self.assertEqual(job["threshold"], 0.52)
        self.assertTrue(job["enhanced"])
        self.assertEqual(job["inbox"]["folder"], self.one["folder"])
        self.assertEqual(job["context"]["timeSource"], "filename")
        self.assertEqual(job["context"]["direction"], "in")
        self.assertEqual(job["context"]["station"], "东区")
        self.assertEqual(path.read_bytes(), self.raw)
        (self.first / "second.jpg").write_bytes(self.raw)
        (self.second / "exit.jpg").write_bytes(self.raw)
        (self.second / "copy.part").write_bytes(self.raw)
        (self.first / "未配置").mkdir()
        (self.first / "未配置" / "skip.jpg").write_bytes(self.raw)
        (self.inbox.root / "skip.jpg").write_bytes(self.raw)
        fresh = JobQueue(self.root, Stub())
        self.addCleanup(fresh.shutdown)
        for i in (20, 25, 30):
            fresh.inbox.scan(i)
        self.assertEqual(len(self.jobs()), 2)
        self.assertEqual(self.jobs()[0]["context"]["direction"], "out")
        self.assertEqual(fresh.inbox.status()["counts"], {"added": 2, "duplicate": 1})
        self.assertEqual(len(list(self.queue.path.iterdir())), 2)
        self.queue.catalog.cancel(job["id"])
        self.queue.remove([job["id"]])
        fresh.inbox.scan(40)
        fresh.inbox.scan(45)
        self.assertEqual(len(self.jobs()), 1)
        path.write_bytes(self.raw + b"updated")
        fresh.inbox.scan(50)
        fresh.inbox.scan(55)
        self.assertEqual(len(self.jobs()), 2)

    def test_large_channel_does_not_starve_second_feed_when_queue_is_capped(self):
        self.configure(dedupe=False)
        for i in range(6):
            (self.first / f"entrada-{i}.jpg").write_bytes(self.raw)
        (self.second / "exit.jpg").write_bytes(self.raw)
        with patch("roadlens.inbox.BATCH_SIZE", 1):
            self.inbox.scan(0)
            for i in (5, 10):
                self.inbox.scan(i)
        self.assertEqual(len(self.jobs()), 2)
        self.assertEqual({job["context"]["direction"] for job in self.jobs()}, {"in", "out"})
        self.assertEqual(self.inbox.status()["waiting"], 5)
        self.inbox.scan(15)
        self.assertEqual(len(self.jobs()), 7)
        self.assertEqual(self.inbox.status()["waiting"], 0)

    def test_concurrent_writer_cannot_invalidate_error_receipt(self):
        self.configure(channels=[self.one])
        (self.first / "empty.jpg").touch()
        self.inbox.scan(0)
        # Interleave a second connection immediately after the config read, without sleeps.
        competitor = sqlite3.connect(self.queue.catalog.path, timeout=0)
        self.addCleanup(competitor.close)
        deferred = []

        def interleave(db, *args):
            try:
                competitor.execute("UPDATE changes SET revision=revision+1")
                competitor.commit()
            except sqlite3.OperationalError as exc:
                self.assertEqual(exc.sqlite_errorcode, sqlite3.SQLITE_BUSY)
                competitor.rollback()
                deferred.append(True)
            log_file(db, *args)

        with patch("roadlens.inbox.log_file", interleave):
            self.inbox.scan(6)
        self.assertEqual(deferred, [True])
        self.assertEqual(self.inbox.status()["counts"], {"error": 1})
        competitor.execute("UPDATE changes SET revision=revision+1")
        competitor.commit()
        self.inbox.scan(12)
        self.assertFalse(self.jobs())
        self.assertEqual(self.inbox.status()["counts"], {"error": 1})

    def test_empty_files_recovery_optional_deduplication_and_source_link_skip(self):
        self.configure(channels=[self.one], dedupe=False, readTime=False)
        for name in ("a_20261227_134632.jpg", "b.jpg"):
            (self.first / name).write_bytes(self.raw)
        (self.first / "zero.jpg").touch()
        other = self.root / "other.jpg"
        other.write_bytes(self.raw)
        os.link(other, self.first / "linked.jpg")
        self.inbox.scan(0)
        self.inbox.scan(7)
        self.assertEqual(len(self.jobs()), 2)
        self.assertEqual(self.inbox.status()["counts"], {"added": 2, "error": 1})
        self.assertTrue(all(j["context"]["captured"] is None for j in self.jobs()))
        (self.first / "zero.jpg").write_bytes(self.raw)
        self.inbox.scan(15)
        self.inbox.scan(20)
        self.assertEqual(len(self.jobs()), 3)
        self.assertEqual(self.inbox.status()["counts"], {"added": 3})

    def test_writes_during_copy_and_config_changes_roll_back_receipts_and_input(self):
        self.configure()
        path = self.first / "moving.jpg"
        path.write_bytes(self.raw)
        self.inbox.scan(0)
        original = Receipt.read

        def changing(ticket, n):
            if not ticket.stream.tell():
                with path.open("ab") as dst:
                    dst.write(b"appending")
            return original(ticket, n)

        with patch.object(Receipt, "read", changing):
            self.inbox.scan(6)
        self.assertFalse(self.jobs())
        self.assertFalse(list(self.queue.path.iterdir()))
        self.inbox.scan(12)

        def disabling(ticket, n):
            if not ticket.stream.tell():
                self.configure(enabled=False, version=1)
            return original(ticket, n)

        with patch.object(Receipt, "read", disabling):
            self.inbox.scan(19)
        self.assertFalse(self.jobs())
        self.assertFalse(list(self.queue.path.iterdir()))
        self.assertEqual(self.inbox.status()["counts"], {})

    def test_exif_precedes_filename_and_malformed_or_ambiguous_times_are_not_guessed(self):
        photo = io.BytesIO()
        tags = Image.Exif()
        tags[0x8769] = {0x9003: "2026:05:29 14:28:37", 0x9011: "+08:00"}
        Image.new("RGB", (144, 84), "black").save(photo, format="JPEG", exif=tags)
        photo.seek(0)
        data = capture_time(photo, Path("20260122_000000.jpg"))
        self.assertEqual(data, {"timeSource": "exif", "captured": 1780036117000})
        self.assertEqual(photo.tell(), 0)
        for filename in ("20261131_101010.mov", "20261226_095500_20261226_094200.jpg", "DSC0012.jpg"):
            self.assertIsNone(capture_time(io.BytesIO(self.raw), Path(filename))["captured"])
        self.assertTrue(
            capture_time(io.BytesIO(b"partial"), Path("2026-01-09_12-23-03.jpg"))["captured"]
        )
