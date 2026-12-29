"""Roundtrips and failure handling for local archiving and video zones."""

import io
import tempfile
import unittest
import zipfile
from pathlib import Path

import numpy as np
from roadlens.api import create_app
from roadlens.backup import restore
from roadlens.config import InvalidInput
from roadlens.media import jpeg
from roadlens.repository import Catalog
from roadlens.zones import valid_polygon

from .test_workflow import Stub


class WorkspaceChecks(unittest.TestCase):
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

    def post(self, path, data):
        return self.client.post("/api/" + path, json=data, headers=self.headers)

    def add(self, original="识别.jpg"):
        data = jpeg(np.full((128, 220, 3), 240, np.uint8))
        job = self.queue.add(io.BytesIO(data), original, 0.3)
        self.queue.process_job(self.queue.catalog.take_next())
        return job["id"]

    def inventory(self):
        return self.client.get("/api/storage").json

    def backup(self):
        r = self.post("storage/backup", {})
        self.assertEqual(r.status_code, 202, r.json)
        b = self.queue.bundles
        b.worker.join(10)
        self.assertEqual(b.current["state"], "done", b.current)
        with self.client.get("/api/bundles/" + r.json["id"] + "/download") as response:
            self.assertEqual(response.status_code, 200)
            path = self.root / "backup.zip"
            path.write_bytes(response.get_data())
        return path

    def test_retirement_hides_task_media_and_conflicting_writes_until_restored(self):
        key = self.add()
        path = "jobs/" + key
        self.post("registry", dict(rows=[dict(number="沪AD58271", group="关注")]))
        self.post(
            path + "/review",
            dict(changes=[dict(idx=0, version=0, decision="confirmed", note="保留备注")]),
        )
        job = self.client.get("/api/" + path).json
        self.assertEqual(self.post("trash", dict(ids=[key])).json, dict(moved=1))
        for url in (path, path + "/source", path + "/assets/view.jpg"):
            self.assertEqual(self.client.get("/api/" + url).status_code, 404)
        self.assertEqual(self.client.get("/api/jobs").json["jobs"], [])
        self.assertEqual(self.post(path + "/review", dict(changes=[{}])).status_code, 404)
        self.assertEqual(self.post("context", dict(changes=[dict(id=key, version=0)])).status_code, 409)
        self.assertEqual(
            self.post(
                "acknowledge", dict(changes=[dict(job=key, idx=0, version=1, number="沪AD58271")])
            ).status_code,
            409,
        )
        stat = self.inventory()
        self.assertEqual(stat["totals"]["originals"], 0)
        self.assertGreater(stat["totals"]["trash"], job["size"])
        entry = stat["trash"][0]
        self.assertEqual(self.post("trash/restore", dict(entries=[entry])).status_code, 200)
        self.assertEqual(self.client.get("/api/" + path).json, job)
        self.assertEqual(self.inventory()["totals"]["trash"], 0)
        self.post("trash", dict(ids=[key]))
        self.assertEqual(self.post("trash/purge", dict(entries=[entry])).status_code, 409)
        self.assertTrue((self.queue.path / key).exists())
        self.assertEqual(
            self.post("trash/purge", dict(entries=self.inventory()["trash"])).json,
            dict(purged=1, pendingCleanup=0),
        )
        self.assertFalse((self.queue.path / key).exists())

    def test_undo_receipts_are_specific_to_one_retirement_and_atomic(self):
        a, b = self.add("A.jpg"), self.add("B.jpg")
        result = self.post("trash", dict(ids=[a, b], returnEntries=True))
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["moved"], 2)
        entries = result.json["entries"]
        self.assertEqual([e["id"] for e in entries], [a, b])
        self.assertEqual(self.post("trash/restore", dict(entries=[entries[1]])).json, dict(restored=1))
        second = self.post("trash", dict(ids=[b], returnEntries=True)).json["entries"][0]
        self.assertNotEqual(entries[1]["token"], second["token"])
        self.assertEqual(self.post("trash/restore", dict(entries=entries)).status_code, 409)
        self.assertEqual({x["id"] for x in self.inventory()["trash"]}, {a, b})
        response = self.post("trash/restore", dict(entries=[entries[0], second]))
        self.assertEqual(response.json, dict(restored=2))
        self.assertEqual(self.inventory()["trash"], [])

    def test_active_export_busy_stale_token_and_atomic_groups(self):
        a, b = self.add(), self.add()
        self.queue.bundles.busy.add(b)
        self.assertEqual(self.post("trash", dict(ids=[a, b])).status_code, 409)
        self.queue.bundles.busy.clear()
        active = self.queue.add(io.BytesIO(b"x"), "wait.png", 0.3)
        self.assertEqual(self.post("trash", dict(ids=[a, active["id"]])).status_code, 409)
        self.assertEqual(self.inventory()["trash"], [])
        for ids in ([], [a, a], ["../bad"], [None]):
            self.assertEqual(self.post("trash", dict(ids=ids)).status_code, 400)
        self.post("trash", dict(ids=[a, b]))
        bad = self.inventory()["trash"]
        bad[-1]["token"] = "stale"
        self.assertEqual(self.post("trash/purge", dict(entries=bad)).status_code, 409)
        self.assertEqual(len(self.inventory()["trash"]), 2)
        self.assertEqual(self.client.get("/api/jobs").json["jobs"][0]["id"], active["id"])

    def test_backup_restores_saved_tasks_only_history_and_registry_rejects_overwrite(self):
        key = self.add()
        hidden = self.add("discard.jpg")
        self.post("trash", dict(ids=[hidden]))
        self.queue.add(io.BytesIO(b"xx"), "pending.mov", 0.5)
        self.queue.example("avenue")
        self.post("registry", dict(rows=[dict(number="沪AD58271", group="关注", note="日间")]))
        self.post(
            "jobs/" + key + "/review",
            dict(changes=[dict(idx=0, version=0, decision="confirmed", note="复核")]),
        )
        context = dict(id=key, captured=1711111111111, station="东门", direction="in", version=0)
        self.post("context", dict(changes=[context]))
        self.post("acknowledge", dict(changes=[dict(job=key, idx=0, number="沪AD58271", version=1)]))
        archive = self.backup()
        target = self.root / "副本 空间"
        self.assertEqual(restore(archive, target), (1, 1))
        clone = Catalog(target)
        self.assertEqual(clone.get(key), self.queue.catalog.get(key))
        listed = clone.catalog()
        self.assertEqual(len(listed["jobs"]), 1)
        self.assertIsNotNone(listed["jobs"][0]["plates"][0]["handled"])
        self.assertEqual(listed["registry"], self.queue.catalog.catalog()["registry"])
        self.assertEqual(
            (target / "jobs" / key / "input").read_bytes(),
            (self.queue.path / key / "input").read_bytes(),
        )
        self.assertFalse((target / "jobs" / hidden).exists())
        with self.assertRaisesRegex(InvalidInput, "已存在"):
            restore(archive, target)
        self.assertEqual(clone.get(key), self.queue.catalog.get(key))

    def test_damaged_backup_or_extra_files_never_install_a_partial_workspace(self):
        self.assertEqual(self.post("storage/backup", {}).status_code, 400)
        key = self.add()
        archive = self.backup()
        with zipfile.ZipFile(archive) as good:
            for name in ("catalog.json", f"jobs/{key}/input", "../outside", "bad.exe"):
                with zipfile.ZipFile(self.root / "bad.zip", "w") as bad:
                    for path in good.namelist():
                        raw = good.read(path)
                        bad.writestr(path, (b"x" + raw[1:]) if path == name else raw)
                    if name not in good.namelist():
                        bad.writestr(name, b"x")
                with self.assertRaises(InvalidInput):
                    restore(self.root / "bad.zip", self.root / "new")
                self.assertFalse((self.root / "new").exists())
                self.assertFalse(list(self.root.glob(".roadlens-restore-*")))
                self.assertFalse((self.root / "outside").exists())

    def test_registry_only_and_missing_source(self):
        self.post("registry", dict(rows=[dict(number="京EA5331", group="访客")]))
        self.assertEqual(restore(self.backup(), self.root / "empty"), (0, 1))
        key = self.add()
        (self.queue.path / key / "input").unlink()
        self.assertEqual(self.inventory()["missing"], 1)
        self.post("storage/backup", {})
        self.queue.bundles.worker.join(5)
        self.assertEqual(self.queue.bundles.current["state"], "failed")
        self.assertFalse(self.queue.bundles.busy)

    def test_truncated_original_is_flagged_before_backup_is_offered(self):
        key = self.add()
        path = self.queue.path / key / "input"
        path.write_bytes(path.read_bytes()[:-1])
        self.assertEqual(self.inventory()["missing"], 1)
        self.post("storage/backup", {})
        self.queue.bundles.worker.join(5)
        bundle = self.queue.bundles.current
        self.assertEqual(bundle["state"], "failed")
        self.assertIn("大小不符", bundle["error"])
        self.assertIsNone(self.queue.bundles.stream)
        self.assertFalse(self.queue.bundles.busy)

    def test_zones_version_intersection_bounds_and_empty_reset(self):
        key = self.add()
        points = [[0, 0], [8000, 0], [7000, 4000], [0, 9000]]
        item = dict(name="入口", points=points, limit=15)
        url = "/api/jobs/" + key

        def save(items, version=0):
            return self.client.patch(
                url, headers=self.headers, json={"zones": dict(items=items, version=version)}
            )

        self.assertEqual(save([item]).status_code, 409)
        with self.queue.catalog.db(True) as db:
            db.execute("UPDATE jobs SET kind='video' WHERE id=?", (key,))
        for bad in (
            [points[0], points[2], points[3], points[1]],
            points + [points[0]],
            [[0, 0], [1, 1], [0, 1]],
            [[0, 0], [5000, 0], [1000, 0], [0, 5000]],
            [[0, 0], [True, 2], [6000, 5000]],
        ):
            self.assertFalse(valid_polygon(bad))
            self.assertEqual(save([dict(item, points=bad)]).status_code, 400)
        for items in (
            [item, item],
            [dict(item, name=" ")],
            [dict(item, limit=0)],
            [dict(item, limit=1.5)],
        ):
            self.assertEqual(save(items).status_code, 400)
        self.assertEqual(save([item]).json["zones"], dict(version=1, items=[item]))
        self.assertEqual(save([]).status_code, 409)
        self.assertEqual(save([], 1).json["zones"], dict(version=2, items=[]))

    def test_media_preflight_covers_required_files_and_reports_each_failure_without_writes(self):
        def get():
            return self.client.get("/api/storage/audit").json

        self.assertEqual(get()["rows"], [])
        ok = self.add()
        key = self.add("媒体 检查.jpg")
        retired = self.add("discard.jpg")
        self.post("trash", dict(ids=[retired]))
        self.queue.example("avenue")
        self.queue.add(io.BytesIO(b"wait"), "queued.mov", 0.4)
        before = get()
        self.assertEqual(before["files"], 10)
        self.assertTrue(all(not row["issues"] for row in before["rows"]))
        location = self.queue.path / key
        (location / "results" / "plate-0.jpg").unlink()
        (location / "results" / "thumb.jpg").write_bytes(b"")
        (location / "input").write_bytes(b"bad")
        after = get()
        self.assertEqual(after["revision"], before["revision"])
        self.assertEqual([row["id"] for row in after["rows"]], [key, ok])
        changed = after["rows"][0]
        self.assertEqual(changed["files"], 5)
        self.assertEqual(
            changed["bytes"],
            sum((location / "results" / file).stat().st_size for file in ("view.jpg", "plate-1.jpg")),
        )
        self.assertEqual(
            {issue["path"]: issue["reason"] for issue in changed["issues"]},
            {
                "input": "源文件与任务记录的大小不符",
                "results/thumb.jpg": "文件为空",
                "results/plate-0.jpg": "文件缺失",
            },
        )
        self.assertEqual((location / "input").read_bytes(), b"bad")
        self.assertFalse((location / "results" / "plate-0.jpg").exists())

    def test_content_check_detects_same_size_change_and_blocks_damaged_backup(self):
        key = self.add()
        path = self.queue.path / key / "results" / "view.jpg"
        url = "/api/storage/audit?verify=1"
        quick = "/api/storage/audit"
        row = self.client.get(url).json["rows"][0]
        self.assertEqual((row["verified"], row["untracked"], row["issues"]), (5, 0, []))
        self.assertNotIn("meta", row)
        self.assertNotIn("mediaHashes", self.client.get("/api/jobs").json["jobs"][0])
        original = path.read_bytes()
        data = bytearray(original)
        data[-3] ^= 1
        path.write_bytes(data)
        self.assertEqual(self.client.get(quick).json["rows"][0]["issues"], [])
        broken = self.client.get(url).json["rows"][0]
        self.assertEqual(broken["verified"], 4)
        self.assertEqual(broken["issues"][0]["path"], "results/view.jpg")
        self.assertIn("内容不一致", broken["issues"][0]["reason"])
        self.assertEqual(self.post(f"jobs/{key}/render", {"mode": "redacted"}).status_code, 400)
        launch = self.post("storage/backup", {})
        self.assertEqual(launch.status_code, 202)
        manager = self.queue.bundles
        manager.worker.join(10)
        self.assertEqual(manager.current["state"], "failed")
        self.assertIn("内容不一致", manager.current["error"])
        manager.discard(launch.json["id"])
        self.assertEqual(path.read_bytes(), bytes(data))
        path.write_bytes(original)
        dest = self.root / "recovered"
        restore(self.backup(), dest)
        other = create_app(dest, Stub(), start=False)
        self.addCleanup(other.extensions["queue"].shutdown)
        audit = other.test_client().get(url).json
        self.assertEqual((audit["rows"][0]["verified"], audit["rows"][0]["issues"]), (5, []))

    def test_deep_check_does_not_rebaseline_older_jobs(self):
        key = self.add()
        with self.queue.catalog.db(True) as db:
            db.execute("UPDATE jobs SET meta=json_remove(meta,'$.mediaHashes') WHERE id=?", (key,))
        row = self.client.get("/api/storage/audit?verify=1").json["rows"][0]
        self.assertEqual((row["verified"], row["untracked"], row["issues"]), (0, 5, []))
        self.assertNotIn("mediaHashes", self.queue.catalog.get(key))
        dest = self.root / "legacy"
        self.assertEqual(restore(self.backup(), dest), (1, 0))
        self.assertNotIn("mediaHashes", Catalog(dest).get(key))
