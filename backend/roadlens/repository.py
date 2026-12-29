"""SQLite catalog. Connections are short-lived and never shared across threads."""

import json
import sqlite3
import time
import unicodedata
from contextlib import contextmanager

from .config import InvalidInput, StaleRecord
from .zones import configuration


def now():
    return time.time_ns() // 1_000_000


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def normalized(text):
    if not isinstance(text, str):
        raise InvalidInput("号码应为文字")
    value = unicodedata.normalize("NFKC", text).strip().upper()
    value = "".join(c for c in value if c not in " ·•.-")
    if not 2 <= len(value) <= 16 or not value.isalnum():
        raise InvalidInput("请输入 2 至 16 位车牌号码，仅支持汉字、字母和数字")
    return value


def job_dict(row, detailed=True):
    values = dict(row)
    values.update(json.loads(values.pop("meta")))
    if not detailed:
        values.pop("mediaHashes", None)
    return values


def crop_name(plate):
    if plate.get("regionVersion"):
        return f"area-{plate['idx']}-{plate['regionVersion']}.jpg"
    return f"plate-{plate['idx']}.jpg"


def plate_dict(row, detailed=True):
    values = dict(row)
    info = json.loads(values.pop("info"))
    original = info.pop("number")
    if not detailed:
        for key in ("chars", "box", "points", "maskBox", "window", "gaps"):
            info.pop(key, None)
    return {**values, **info, "original": original}


SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    batch TEXT NOT NULL,
    sample TEXT UNIQUE,
    name TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('image','camera','video')),
    size INTEGER NOT NULL,
    created INTEGER NOT NULL,
    threshold REAL NOT NULL,
    state TEXT NOT NULL DEFAULT 'queued',
    processed INTEGER NOT NULL DEFAULT 0,
    total INTEGER NOT NULL DEFAULT 0,
    error TEXT NOT NULL DEFAULT '',
    starred INTEGER NOT NULL DEFAULT 0,
    meta TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS jobs_by_status ON jobs(state,created);
CREATE TABLE IF NOT EXISTS priority (
    job TEXT UNIQUE NOT NULL REFERENCES jobs(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS trash (
    job TEXT PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE,
    removed INTEGER NOT NULL,
    token TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS plates (
    job TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    idx INTEGER NOT NULL,
    info TEXT NOT NULL,
    number TEXT NOT NULL,
    decision TEXT NOT NULL DEFAULT 'pending',
    note TEXT NOT NULL DEFAULT '',
    version INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(job,idx)
);
CREATE TABLE IF NOT EXISTS reviews (
    job TEXT NOT NULL,
    idx INTEGER NOT NULL,
    version INTEGER NOT NULL,
    number TEXT NOT NULL,
    decision TEXT NOT NULL,
    note TEXT NOT NULL,
    reviewed INTEGER NOT NULL,
    PRIMARY KEY(job,idx,version),
    FOREIGN KEY(job,idx) REFERENCES plates(job,idx) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS region_history (
    job TEXT NOT NULL,
    idx INTEGER NOT NULL,
    version INTEGER NOT NULL,
    prior TEXT NOT NULL,
    changed INTEGER NOT NULL,
    PRIMARY KEY(job,idx,version),
    FOREIGN KEY(job,idx) REFERENCES plates(job,idx) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS registry (
    number TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    note TEXT NOT NULL,
    expires TEXT NOT NULL,
    version INTEGER NOT NULL,
    changed INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS acknowledged (
    job TEXT NOT NULL,
    idx INTEGER NOT NULL,
    number TEXT NOT NULL REFERENCES registry(number) ON DELETE CASCADE,
    handled INTEGER NOT NULL,
    PRIMARY KEY(job,idx),
    FOREIGN KEY(job,idx) REFERENCES plates(job,idx) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS acknowledged_by_number ON acknowledged(number);
CREATE TABLE IF NOT EXISTS pending_cleanup (id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS changes (revision INTEGER NOT NULL);
INSERT INTO changes SELECT 0 WHERE NOT EXISTS(SELECT 1 FROM changes);
"""


class Catalog:
    def __init__(self, root):
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / "roadlens.sqlite3"
        with self.db() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def db(self, write=False, *, immediate=False):
        """Reserve the writer before reading for write operations or inbox-only updates.

        Only catalog writes need to invalidate the job list on connected clients.
        """
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write or immediate else "BEGIN")
            yield db
            if write:
                db.execute("UPDATE changes SET revision=revision+1")
            db.commit()
        finally:
            db.close()

    def resume(self):
        with self.db(True) as db:
            db.execute("UPDATE jobs SET state='cancelled' WHERE state='cancelling'")
            db.execute("UPDATE jobs SET state='queued', processed=0, total=0 WHERE state='running'")

    def insert(self, key, batch, sample, name, kind, size, threshold, options=None, receipt=None):
        with self.db(True) as db:
            db.execute(
                """INSERT INTO jobs(id,batch,sample,name,kind,size,created,threshold,meta)
                          VALUES(?,?,?,?,?,?,?,?,?)""",
                (key, batch, sample, name, kind, size, now(), threshold, encode(options or {})),
            )
            if receipt is not None:
                receipt.record(db, key)

    def find_example(self, name):
        with self.db() as db:
            row = db.execute("SELECT id FROM jobs WHERE sample=?", (name,)).fetchone()
            return row["id"] if row else None

    @staticmethod
    def _get(db, key):
        row = db.execute(
            "SELECT * FROM jobs WHERE id=? AND id NOT IN (SELECT job FROM trash)", (key,)
        ).fetchone()
        if not row:
            raise KeyError("任务不存在")
        return job_dict(row)

    def get(self, key, history=True):
        with self.db() as db:
            job = self._get(db, key)
            job["plates"] = [
                plate_dict(row)
                for row in db.execute("SELECT * FROM plates WHERE job=? ORDER BY idx", (key,))
            ]
            if history:
                job["regionHistory"] = [
                    {
                        "idx": r["idx"],
                        "version": r["version"],
                        "changed": r["changed"],
                        "prior": json.loads(r["prior"]),
                    }
                    for r in db.execute(
                        "SELECT * FROM region_history WHERE job=? ORDER BY changed DESC,version DESC",
                        (key,),
                    )
                ]
                job["reviews"] = [
                    dict(r)
                    for r in db.execute(
                        "SELECT * FROM reviews WHERE job=? ORDER BY reviewed DESC, version DESC", (key,)
                    )
                ]
            return job

    def catalog(self):
        with self.db() as db:
            jobs = {
                r["id"]: dict(job_dict(r, False), plates=[])
                for r in db.execute(
                    "SELECT * FROM jobs WHERE sample IS NULL AND id NOT IN (SELECT job FROM trash) ORDER BY created DESC,rowid DESC"
                )
            }
            for row in db.execute("""SELECT p.*,a.handled FROM plates p JOIN jobs j ON p.job=j.id
                                     LEFT JOIN acknowledged a ON p.job=a.job AND p.idx=a.idx AND p.number=a.number
                                     WHERE j.sample IS NULL AND j.id NOT IN (SELECT job FROM trash) ORDER BY p.job,p.idx"""):
                jobs[row["job"]]["plates"].append(plate_dict(row, False))
            registry = [
                dict(r)
                for r in db.execute(
                    """SELECT number, category AS "group", note, expires, version, changed
                FROM registry ORDER BY changed DESC,number"""
                )
            ]
            return {"revision": self._revision(db), "jobs": list(jobs.values()), "registry": registry}

    @staticmethod
    def _revision(db):
        return db.execute("SELECT revision FROM changes").fetchone()[0]

    def pulse(self):
        with self.db() as db:
            rows = db.execute("""SELECT id,state,processed,total,sample FROM jobs j
                                 LEFT JOIN priority p ON p.job=j.id
                                 WHERE state IN ('queued','running','cancelling')
                                 ORDER BY state='queued',p.rowid DESC,created,j.rowid""")
            return {"revision": self._revision(db), "active": [dict(r) for r in rows]}

    def promote(self, key):
        with self.db(True) as db:
            if self._get(db, key)["state"] != "queued":
                raise StaleRecord("只有还在排队的任务可以优先处理")
            db.execute("INSERT OR REPLACE INTO priority(job) VALUES(?)", (key,))

    def take_next(self):
        with self.db() as db:
            row = db.execute("""SELECT id FROM jobs j LEFT JOIN priority p ON p.job=j.id
                                WHERE state='queued' ORDER BY p.rowid DESC,created,j.rowid LIMIT 1""").fetchone()
        if row:
            with self.db(True) as db:
                if db.execute(
                    "UPDATE jobs SET state='running' WHERE id=? AND state='queued'", (row["id"],)
                ).rowcount:
                    db.execute("DELETE FROM priority WHERE job=?", (row["id"],))
                    return self._get(db, row["id"])
        return None

    def progress(self, key, count, total):
        # Frame updates are cheap and don't invalidate the full catalog.
        with self.db() as db:
            return bool(
                db.execute(
                    """UPDATE jobs SET processed=?, total=?
                                      WHERE id=? AND state='running'""",
                    (count, total, key),
                ).rowcount
            )

    def finish(self, key, meta, plates):
        with self.db(True) as db:
            if not db.execute(
                """UPDATE jobs SET meta=json_patch(meta,?),state='done',processed=?,total=?
                                 WHERE id=? AND state='running'""",
                (encode(meta), meta["frames"], meta["frames"], key),
            ).rowcount:
                return False
            db.executemany(
                "INSERT INTO plates(job,idx,info,number) VALUES(?,?,?,?)",
                [(key, idx, encode(p), p["number"]) for idx, p in enumerate(plates)],
            )
        return True

    def cancel(self, key):
        with self.db(True) as db:
            job = self._get(db, key)
            if job["state"] not in ("running", "queued", "cancelling"):
                raise StaleRecord("该任务已结束")
            state = "cancelled" if job["state"] == "queued" else "cancelling"
            db.execute("DELETE FROM priority WHERE job=?", (key,))
            db.execute("UPDATE jobs SET state=? WHERE id=?", (state, key))

    def stop(self, key, message="", shutdown=False):
        with self.db(True) as db:
            row = self._get(db, key)
            if row["state"] == "cancelling":
                state, message = "cancelled", ""
            elif shutdown:
                state = "queued"
            else:
                state = "failed"
            db.execute("UPDATE jobs SET state=?,error=? WHERE id=?", (state, message, key))

    def delete(self, keys):
        with self.db(True) as db:
            for key in keys:
                job = self._get(db, key)
                if job["state"] in ("running", "cancelling", "queued"):
                    raise StaleRecord("请先停止未完成的任务")
                db.execute("DELETE FROM jobs WHERE id=?", (key,))
                db.execute("INSERT INTO pending_cleanup VALUES(?)", (key,))

    def retired(self):
        with self.db() as db:
            return {
                r["id"]
                for r in db.execute(
                    "SELECT id FROM pending_cleanup WHERE id NOT IN (SELECT id FROM jobs)"
                )
            }

    def cleaned(self, keys):
        with self.db() as db:
            db.executemany("DELETE FROM pending_cleanup WHERE id=?", [(key,) for key in keys])

    def update(self, key, changes):
        with self.db(True) as db:
            job = self._get(db, key)
            if job["sample"]:
                if not changes.get("save") or job["state"] != "done":
                    raise StaleRecord("请在示例处理完成后先保存任务")
                db.execute("UPDATE jobs SET sample=NULL,created=? WHERE id=?", (now(), key))
            if "counter" in changes:
                line = changes["counter"]
                if job["kind"] != "video" or job["state"] != "done":
                    raise StaleRecord("仅已完成的视频可设置计数线")
                if (
                    not isinstance(line, dict)
                    or line.get("axis") not in ("x", "y")
                    or type(line.get("position")) is not int
                    or not 1 <= line["position"] <= 99
                ):
                    raise InvalidInput("计数线位置应在画面 1% 至 99% 之间")
                version = job.get("counter", {}).get("version", 0)
                if line.get("version", 0) != version:
                    raise StaleRecord("计数线已被修改，请关闭后重新打开")
                config = dict(axis=line["axis"], position=line["position"], version=version + 1)
                db.execute(
                    "UPDATE jobs SET meta=json_patch(meta,?) WHERE id=?",
                    (encode({"counter": config}), key),
                )
            if "zones" in changes:
                zones = configuration(job, changes["zones"])
                db.execute(
                    "UPDATE jobs SET meta=json_patch(meta,?) WHERE id=?",
                    (encode({"zones": zones}), key),
                )
            if "starred" in changes:
                db.execute("UPDATE jobs SET starred=? WHERE id=?", (int(bool(changes["starred"])), key))

    def review(self, key, changes):
        if not isinstance(changes, list) or not changes or len(changes) > 5000:
            raise InvalidInput("请指定要复核的结果")
        with self.db(True) as db:
            job = self._get(db, key)
            if job["state"] != "done" or job["sample"]:
                raise StaleRecord("请先将识别结果存入任务")
            for edit in changes:
                if not isinstance(edit, dict) or type(edit.get("idx")) is not int:
                    raise InvalidInput("车牌序号无效")
                idx = edit["idx"]
                row = db.execute("SELECT * FROM plates WHERE job=? AND idx=?", (key, idx)).fetchone()
                if not row:
                    raise KeyError("未找到对应车牌")
                if row["version"] != edit.get("version"):
                    raise StaleRecord("结果已被修改，请刷新后重新核对")
                decision = edit.get("decision")
                if decision not in ("confirmed", "ignored", "pending"):
                    raise InvalidInput("未知复核操作")
                raw = json.loads(row["info"])["number"]
                note = edit.get("note", "")
                if not isinstance(note, str) or len(note) > 200:
                    raise InvalidInput("备注最多 200 字")
                if decision == "confirmed":
                    number = normalized(edit.get("number", row["number"]))
                    if number != raw:
                        decision = "corrected"
                else:
                    number = raw
                if number != row["number"] or decision == "ignored":
                    db.execute("DELETE FROM acknowledged WHERE job=? AND idx=?", (key, idx))
                version = row["version"] + 1
                db.execute(
                    """UPDATE plates SET number=?,decision=?,note=?,version=?
                              WHERE job=? AND idx=?""",
                    (number, decision, note.strip(), version, key, idx),
                )
                db.execute(
                    "INSERT INTO reviews VALUES(?,?,?,?,?,?,?)",
                    (key, idx, version, number, decision, note.strip(), now()),
                )
