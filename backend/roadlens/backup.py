"""Portable workspace snapshot. Only fixed data columns and known media are exchanged."""

import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path

from . import integrity
from .config import MAX_IMAGE, MAX_VIDEO, InvalidInput
from .repository import Catalog, encode, now

FORMAT = "roadlens.workspace/1"
MAX_INDEX = 128 * 1024**2
MAX_CATALOG = 256 * 1024**2
MAX_FILES = 250000
COLUMNS = {
    "jobs": "id,batch,sample,name,kind,size,created,threshold,state,processed,total,error,starred,meta",
    "plates": "job,idx,info,number,decision,note,version",
    "reviews": "job,idx,version,number,decision,note,reviewed",
    "region_history": "job,idx,version,prior,changed",
    "registry": "number,category,note,expires,version,changed",
    "acknowledged": "job,idx,number,handled",
}
VISIBLE = "SELECT id FROM jobs WHERE state IN ('done','cancelled','failed') AND sample IS NULL AND id NOT IN (SELECT job FROM trash)"
MEDIA = re.compile(
    r"jobs/([a-f0-9]{32})/(?:input|results/(?:view\.(?:jpg|mp4)|thumb\.jpg|timeline\.json|plate-\d+\.jpg|(?:area|variant)-\d+-\d+\.jpg))"
)


def visible_rows(db, name, columns):
    query = f"SELECT {columns} FROM {name}"
    if name != "registry":
        key = "id" if name == "jobs" else "job"
        query += f" WHERE {key} IN ({VISIBLE})"
    return db.execute(query + " ORDER BY rowid")


def snapshot(catalog):
    # One SQLite read transaction fixes the point in time across reviews and registry edits.
    tables = {}
    with catalog.db() as db:
        for name, columns in COLUMNS.items():
            tables[name] = [dict(row) for row in visible_rows(db, name, columns)]
        if not tables["jobs"] and not tables["registry"]:
            raise InvalidInput("工作区没有可备份的已结束任务或名单")
        return {"created": now(), "tables": tables}


def check(test, message="备份目录结构或内容不完整"):
    if not test:
        raise InvalidInput(message)


def required(tables):
    # A missing source, preview, video timeline or historical crop must not silently vanish.
    names = set()
    for job in tables["jobs"]:
        prefix = "jobs/" + job["id"] + "/"
        names.add(prefix + "input")
        if job["state"] == "done":
            names.add(prefix + "results/thumb.jpg")
            if job["kind"] == "video":
                names.update(prefix + "results/" + f for f in ("view.mp4", "timeline.json"))
            else:
                names.add(prefix + "results/view.jpg")
    for table in ("plates", "region_history"):
        for plate in tables[table]:
            info = json.loads(plate["info" if table == "plates" else "prior"])
            idx = plate["idx"]
            crop = (
                f"area-{idx}-{info['regionVersion']}.jpg"
                if info.get("regionVersion")
                else f"plate-{idx}.jpg"
            )
            names.add("jobs/" + plate["job"] + "/results/" + crop)
            variants = info.get("variants", [])
            for n, variant in enumerate(variants if len(variants) > 1 else []):
                if "frame" in variant:
                    names.add(f"jobs/{plate['job']}/results/variant-{idx}-{n}.jpg")
    return names


def inspect_media(root, name, expected_size=None):
    """The preflight and the ZIP writer must agree about required media."""
    check(MEDIA.fullmatch(name), "文件名无效")
    path = root / name
    try:
        info = path.lstat()
        check(
            stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and path.resolve() == path,
            "文件不是独立的普通文件",
        )
    except FileNotFoundError as exc:
        raise InvalidInput("文件缺失") from exc
    except (OSError, RuntimeError) as exc:
        raise InvalidInput("无法读取文件信息") from exc
    check(info.st_size > 0, "文件为空")
    if expected_size is not None:
        check(info.st_size == expected_size, "源文件与任务记录的大小不符")
    return info


def write(archive, frozen, root, progress):
    files = {}
    tables = frozen["tables"]
    validate(tables)
    info = encode(frozen).encode()
    check(len(info) <= MAX_CATALOG, "工作区目录过大，请先离线复制整个数据目录")
    archive.writestr("catalog.json", info, compress_type=zipfile.ZIP_DEFLATED)
    files["catalog.json"] = hashlib.sha256(info).hexdigest()
    inputs = {f"jobs/{job['id']}/input": job["size"] for job in tables["jobs"]}
    baselines = integrity.baselines(tables["jobs"])
    paths = sorted(required(tables))
    check(len(paths) + 2 <= MAX_FILES, "媒体数量超出单个备份上限，请离线复制整个数据目录")
    for i, name in enumerate(paths):
        try:
            before = inspect_media(root, name, inputs.get(name))
        except InvalidInput as exc:
            raise InvalidInput(f"{exc}。请在「存储与备份」中检查媒体文件") from exc
        path = root / name
        length = before.st_size
        digest = hashlib.sha256()
        with path.open("rb") as src, archive.open(name, "w", force_zip64=length >= 2**30) as dest:
            total = 0
            while chunk := src.read(1024**2):
                progress(0, (i + total / length) / len(paths))
                total += len(chunk)
                digest.update(chunk)
                dest.write(chunk)
        after = path.stat()
        check(
            total == length == after.st_size
            and before.st_mtime_ns == after.st_mtime_ns
            and os.path.samestat(before, after),
            "备份期间媒体已变化，请重试",
        )
        _, key, relative = name.split("/", 2)
        integrity.compare(relative, digest.hexdigest(), baselines[key])
        files[name] = digest.hexdigest()
    manifest = encode({"format": FORMAT, "files": files}).encode()
    check(len(manifest) <= MAX_INDEX)
    archive.writestr("manifest.json", manifest, compress_type=zipfile.ZIP_DEFLATED)
    progress(0, 1)


def validate(tables):
    check(isinstance(tables, dict) and set(tables) == set(COLUMNS))
    for table, cols in COLUMNS.items():
        schema = set(cols.split(","))
        rows = tables[table]
        check(isinstance(rows, list))
        for r in rows:
            check(isinstance(r, dict) and set(r) == schema)
            if table == "jobs":
                check(isinstance(r["id"], str) and re.fullmatch("[a-f0-9]{32}", r["id"]))
                check(r["state"] in ("done", "failed", "cancelled") and r["sample"] is None)
                check(r["kind"] in ("image", "camera", "video"))
                limit = MAX_VIDEO if r["kind"] == "video" else MAX_IMAGE
                check(type(r["size"]) is int and 0 < r["size"] <= limit)
                check(
                    isinstance(r["name"], str)
                    and 0 < len(r["name"]) <= 220
                    and r["name"] not in (".", "..")
                    and not re.search(r"[\\/\x00\r\n]", r["name"])
                )
                meta = json.loads(r["meta"])
                check(
                    isinstance(meta, dict)
                    and not set(meta).intersection(schema | {"plates", "reviews", "regionHistory"})
                )
            elif table == "plates":
                meta = json.loads(r["info"])
                check(
                    isinstance(meta, dict)
                    and not set(meta).intersection(schema - {"number"})
                    and "number" in meta
                )
                check(r["decision"] in ("confirmed", "corrected", "pending", "ignored"))
            if "job" in schema:
                check(isinstance(r["job"], str) and re.fullmatch("[a-f0-9]{32}", r["job"]))
                check(type(r["idx"]) is int and r["idx"] >= 0)
            check(all(v is None or type(v) in (int, str, float) for v in r.values()))


def restore(archive_path, destination):
    """Restore into a new directory beside temporary staging. Never overlay an existing database."""
    target = Path(destination).absolute()
    check(not os.path.lexists(target), "目标目录已存在。请选择一个尚未使用的新目录")
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path) as archive:
        entries = archive.infolist()
        names = {item.filename for item in entries}
        check(len(names) == len(entries) and len(entries) <= MAX_FILES, "备份条目重复或数量超限")
        check({"catalog.json", "manifest.json"} <= names, "请选择由 RoadLens-ALPR 生成的工作区备份 ZIP")
        check(
            archive.getinfo("manifest.json").file_size <= MAX_INDEX
            and archive.getinfo("catalog.json").file_size <= MAX_CATALOG
        )
        manifest = json.loads(archive.read("manifest.json"))
        check(isinstance(manifest, dict) and manifest.get("format") == FORMAT, "不支持此备份格式")
        hashes = manifest.get("files")
        check(isinstance(hashes, dict) and set(hashes) == names - {"manifest.json"})
        raw = archive.read("catalog.json")
        check(hashlib.sha256(raw).hexdigest() == hashes["catalog.json"], "备份校验失败")
        payload = json.loads(raw)
        tables = payload["tables"]
        validate(tables)
        media = names - {"manifest.json", "catalog.json"}
        check(all(MEDIA.fullmatch(name) for name in media) and media == required(tables))
        baselines = integrity.baselines(tables["jobs"])
        for name in media:
            _, key, relative = name.split("/", 2)
            integrity.compare(relative, hashes[name], baselines[key])
        needed = sum(item.file_size for item in entries)
        check(
            needed + len(raw) * 2 + 16 * 1024**2 < shutil.disk_usage(target.parent).free,
            "可用空间不足，无法恢复备份",
        )
        inputs = {"jobs/" + r["id"] + "/input": r["size"] for r in tables["jobs"]}
        with tempfile.TemporaryDirectory(dir=target.parent, prefix=".roadlens-restore-") as temp:
            staging = Path(temp) / "workspace"
            catalog = Catalog(staging)
            with catalog.db(True) as db:
                for name, cols in COLUMNS.items():
                    fields = cols.split(",")
                    pattern = ",".join("?" for _ in fields)
                    db.executemany(
                        f"INSERT INTO {name}({cols}) VALUES({pattern})",
                        ([r[k] for k in fields] for r in tables[name]),
                    )
                check(
                    db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                    and not db.execute("PRAGMA foreign_key_check").fetchall()
                )
            for name in sorted(media):
                entry = archive.getinfo(name)
                check(entry.compress_type == zipfile.ZIP_STORED and entry.file_size > 0)
                if name in inputs:
                    check(entry.file_size == inputs[name])
                path = staging / name
                path.parent.mkdir(parents=True, exist_ok=True)
                digest = hashlib.sha256()
                with archive.open(entry) as src, path.open("xb") as out:
                    while data := src.read(1024**2):
                        digest.update(data)
                        out.write(data)
                check(digest.hexdigest() == hashes[name], "媒体校验失败，未恢复备份")
            check(not os.path.lexists(target), "目标目录已存在，请更换目录")
            staging.rename(target)
    return len(tables["jobs"]), len(tables["registry"])
