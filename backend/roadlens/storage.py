"""Keep the media for a retired task until the corresponding trash entry is purged."""

import re
import shutil
import uuid

from . import backup, integrity
from .config import InvalidInput, StaleRecord
from .repository import now


def selected(keys):
    if (
        not isinstance(keys, list)
        or not 1 <= len(keys) <= 1000
        or not all(isinstance(k, str) and re.fullmatch(r"[a-f0-9]{32}", k) for k in keys)
        or len(set(keys)) != len(keys)
    ):
        raise InvalidInput("每次请选择 1 至 1000 个不同的任务")
    return keys


def trash(queue, keys, *, return_entries=False):
    keys = selected(keys)
    entries = []
    stamp = now()
    with queue.mutex, queue.catalog.db(True) as db:
        if queue.bundles.busy.intersection(keys):
            raise StaleRecord("正在导出，请结束后再移入回收站")
        for key in keys:
            row = queue.catalog._get(db, key)
            if row["sample"] or row["state"] not in ("done", "failed", "cancelled"):
                raise StaleRecord("仅已结束的正式任务可移入回收站")
            token = uuid.uuid4().hex
            db.execute("INSERT INTO trash(job,removed,token) VALUES(?,?,?)", (key, stamp, token))
            if return_entries:
                entries.append({"id": key, "token": token})
    # Bind an undo to this exact retirement, even if another window restores
    # and moves the same job again before the user clicks the notification.
    if return_entries:
        return {"moved": len(keys), "entries": entries}
    return {"moved": len(keys)}


def change(queue, selection, *, purge=False):
    if not isinstance(selection, list) or not all(isinstance(r, dict) for r in selection):
        raise InvalidInput("请选择要处理的回收站记录")
    keys = selected([r.get("id") for r in selection])
    with queue.mutex:
        if queue.bundles.busy.intersection(keys):
            raise StaleRecord("请等待工作区导出完成")
        with queue.catalog.db(True) as db:
            for entry in selection:
                key, token = entry.get("id"), entry.get("token")
                if (
                    not isinstance(token, str)
                    or not db.execute(
                        "DELETE FROM trash WHERE job=? AND token=?", (key, token)
                    ).rowcount
                ):
                    raise StaleRecord("回收站已经变化，请刷新后重试")
                if purge:
                    db.execute("DELETE FROM jobs WHERE id=?", (key,))
                    db.execute("INSERT INTO pending_cleanup VALUES(?)", (key,))
        if purge:
            pending = queue.cleanup()
            if pending:
                queue.signal.set()
            return dict(purged=len(keys), pendingCleanup=len(pending.intersection(keys)))
        return dict(restored=len(keys))


def _media_sizes(root, key):
    if not re.fullmatch(r"[a-f0-9]{32}", key):
        return 0, 0, True
    folder = root / key
    source = folder / "input"
    dest = folder / "results"
    original = rendered = 0
    try:
        if folder.resolve() != folder or source.resolve() != source or dest.resolve() != dest:
            return 0, 0, True
        if source.is_file():
            original = source.stat().st_size
        if dest.is_dir():
            for item in dest.iterdir():
                if not item.is_symlink() and item.is_file():
                    rendered += item.stat().st_size
        return original, rendered, not original
    except OSError:
        return original, rendered, True


def inventory(queue):
    with queue.catalog.db() as db:
        revision = queue.catalog._revision(db)
        rows = db.execute("""SELECT j.id,j.name,j.kind,j.state,j.created,j.sample,j.starred,j.size AS sourceSize,t.removed,t.token,
            (SELECT COUNT(*) FROM plates p WHERE p.job=j.id) AS plates
            FROM jobs j LEFT JOIN trash t ON j.id=t.job ORDER BY t.removed DESC,j.created DESC""").fetchall()
    root = queue.path.parent.resolve() / "jobs"
    totals = dict(originals=0, results=0, trash=0, examples=0)
    entries = []
    missing = 0
    for row in rows:
        source, result, unavailable = _media_sizes(root, row["id"])
        unavailable = unavailable or source != row["sourceSize"]
        size = source + result
        if row["token"]:
            totals["trash"] += size
            entries.append(dict(row, size=size, missing=unavailable))
        elif row["sample"]:
            totals["examples"] += size
        else:
            missing += int(unavailable)
            totals["originals"] += source
            totals["results"] += result
    disk = shutil.disk_usage(root)
    return dict(
        revision=revision,
        totals=totals,
        trash=entries,
        missing=missing,
        available=disk.free,
        capacity=disk.total,
        pending=len(queue.catalog.retired()),
    )


def audit(queue, verify=False):
    """List the size and any missing files per saved task without changing the workspace."""
    root = queue.path.parent.resolve()
    with queue.catalog.db() as db:
        revision = queue.catalog._revision(db)
        jobs = backup.visible_rows(db, "jobs", "id,name,created,kind,state,size,meta").fetchall()
        baselines = integrity.baselines(jobs) if verify else {}
        try:
            paths = backup.required(
                {
                    "jobs": jobs,
                    "plates": backup.visible_rows(db, "plates", "job,idx,info"),
                    "region_history": backup.visible_rows(db, "region_history", "job,idx,prior"),
                }
            )
        except (KeyError, ValueError, TypeError) as exc:
            raise InvalidInput("任务资料不完整，请先停止服务并留存数据目录副本") from exc
    rows = {}
    for row in jobs:
        item = dict(row, files=0, bytes=0, issues=[], verified=0, untracked=0)
        item.pop("meta")
        rows[row["id"]] = item
    for name in sorted(paths):
        match = backup.MEDIA.fullmatch(name)
        if not match or match.group(1) not in rows:
            raise InvalidInput("任务文件索引异常，请先留存数据目录副本")
        record = rows[match.group(1)]
        record["files"] += 1
        relative = name.split("/", 2)[-1]
        try:
            info = backup.inspect_media(root, name, record["size"] if relative == "input" else None)
            if verify:
                known = baselines[record["id"]]
                if relative in known:
                    integrity.compare(relative, integrity.digest(root / name), known)
                    record["verified"] += 1
                else:
                    record["untracked"] += 1
            record["bytes"] += info.st_size
        except InvalidInput as exc:
            record["issues"].append(dict(path=relative, reason=str(exc)))
    ordered = sorted(rows.values(), key=lambda r: (not r["issues"], -r["bytes"], -r["created"]))
    return dict(revision=revision, completed=now(), rows=ordered, files=len(paths), deep=verify)
