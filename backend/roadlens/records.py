"""Local vehicle registry, task capture details and manual acknowledgement of exact matches."""

import csv
import io
import json
from datetime import date

from .config import InvalidInput, StaleRecord
from .i18n import translate
from .repository import encode, normalized, now

GROUPS = ("常驻", "访客", "关注", "其他")
COLUMNS = ("车牌号", "分组", "备注", "有效期")
MAX_ROWS = 1000


def label(value, length, name):
    if not isinstance(value, str) or len(value) > length or any(ord(char) < 32 for char in value):
        raise InvalidInput(f"{name}限 {length} 个字符，不能含换行或制表符")
    return value.strip()


def context(data):
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except (ValueError, RecursionError):
            raise InvalidInput("通行信息格式错误") from None
    if not isinstance(data, dict):
        raise InvalidInput("缺少通行信息")
    station = label(data.get("station", ""), 40, "点位")
    direction = data.get("direction", "unknown")
    when = data.get("captured")
    if direction not in ("in", "out", "unknown"):
        raise InvalidInput("请选择入口、出口或未指定")
    if when is not None and (type(when) is not int or not 0 <= when < 4102444800000):
        raise InvalidInput("请选择 1970 至 2099 年的拍摄时间")
    values = {"station": station, "direction": direction, "captured": when}
    source = data.get("timeSource")
    if source is not None:
        if source not in ("exif", "filename", "manual", "camera", "video"):
            raise InvalidInput("拍摄时间来源无效")
        if when is not None:
            values["timeSource"] = source
    return values


def rows(data):
    if (
        not isinstance(data, list)
        or not 1 <= len(data) <= MAX_ROWS
        or not all(isinstance(item, dict) for item in data)
    ):
        raise InvalidInput(f"每次可操作 1 至 {MAX_ROWS} 条记录")
    return data


def member(data):
    number = normalized(data.get("number"))
    kind = data.get("group", "常驻")
    if kind not in GROUPS:
        raise InvalidInput("分组可选常驻、访客、关注、其他")
    note = label(data.get("note", ""), 120, "备注")
    expires = label(data.get("expires", ""), 10, "有效期")
    if expires:
        try:
            if date.fromisoformat(expires).isoformat() != expires:
                raise ValueError
        except ValueError:
            raise InvalidInput("有效期应为 YYYY-MM-DD 或留空") from None
    return {"number": number, "group": kind, "note": note, "expires": expires}


def check_version(data, current):
    expected = data.get("version", 0)
    if type(expected) is not int or expected != current:
        raise StaleRecord("数据已变动或号码已存在，请刷新后再操作")


def import_preview(catalog, raw):
    if not raw or len(raw) > 1024**2:
        raise InvalidInput("请上传 1 MiB 以内的 CSV 文件")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = raw.decode("gb18030")
        except UnicodeDecodeError:
            raise InvalidInput("请将名单另存为 UTF-8 编码的 CSV") from None
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    english_columns = tuple(translate(key, "en").casefold() for key in COLUMNS)
    english_groups = {translate(key, "en").casefold(): key for key in GROUPS}
    result, seen = [], set()
    try:
        for row in reader:
            if not row or not any(cell.strip() for cell in row):
                continue
            if not result and row[0].strip().casefold() in (COLUMNS[0], english_columns[0]):
                columns = tuple(cell.strip().casefold() for cell in row)
                if columns not in (COLUMNS[: len(row)], english_columns[: len(row)]):
                    raise InvalidInput("表头须按模板排列为车牌号、分组、备注、有效期")
                continue
            if len(row) > 4:
                raise InvalidInput(f"第 {reader.line_num} 行多于 4 列")
            if len(result) == MAX_ROWS:
                raise InvalidInput("单次最多导入 1000 条，请拆分名单")
            number, kind, note, expires = row + [""] * (4 - len(row))
            kind = english_groups.get(kind.strip().casefold(), kind.strip())
            # CSV exports prefix formula-like notes with an apostrophe.
            if len(note) > 1 and note[0] == "'" and note[1] in "=+-@":
                note = note[1:]
            try:
                item = member(dict(number=number, group=kind or "常驻", note=note, expires=expires))
            except InvalidInput as exc:
                raise InvalidInput(f"第 {reader.line_num} 行 · {exc}") from exc
            if item["number"] in seen:
                raise InvalidInput(f"第 {reader.line_num} 行与前面的号码重复")
            seen.add(item["number"])
            result.append(item)
    except csv.Error as exc:
        raise InvalidInput(f"第 {reader.line_num} 行的 CSV 格式错误") from exc
    if not result:
        raise InvalidInput("名单中没有可导入的车牌")
    with catalog.db() as db:
        versions = dict(db.execute("SELECT number,version FROM registry"))
    for item in result:
        item["version"] = versions.get(item["number"], 0)
    return result


def change_members(catalog, items, remove=False):
    with catalog.db(True) as db:
        for entry in rows(items):
            item = member(entry)
            number = item["number"]
            existing = db.execute("SELECT * FROM registry WHERE number=?", (number,)).fetchone()
            version = existing["version"] if existing else 0
            check_version(entry, version)
            if remove:
                if not existing:
                    raise StaleRecord("车辆已移出名单")
                db.execute("DELETE FROM registry WHERE number=?", (number,))
                continue
            if existing and existing["category"] != item["group"]:
                db.execute("DELETE FROM acknowledged WHERE number=?", (number,))
            db.execute(
                """INSERT INTO registry(number,category,note,expires,version,changed) VALUES(?,?,?,?,?,?)
                   ON CONFLICT(number) DO UPDATE SET category=excluded.category,
                   note=excluded.note,expires=excluded.expires,version=excluded.version,changed=excluded.changed""",
                (number, item["group"], item["note"], item["expires"], version + 1, now()),
            )


def update_context(catalog, changes):
    with catalog.db(True) as db:
        for entry in rows(changes):
            key = entry.get("id")
            if not isinstance(key, str):
                raise InvalidInput("任务编号无效")
            record = db.execute(
                "SELECT sample,meta FROM jobs WHERE id=? AND id NOT IN (SELECT job FROM trash)", (key,)
            ).fetchone()
            if not record or record["sample"]:
                raise StaleRecord("请先将示例保存为任务")
            meta = json.loads(record["meta"])
            version = meta.get("context", {}).get("version", 0)
            check_version(entry, version)
            values = context(entry)
            meta["context"] = dict(values, version=version + 1)
            db.execute("UPDATE jobs SET meta=? WHERE id=?", (encode(meta), key))


def acknowledge(catalog, changes):
    with catalog.db(True) as db:
        for item in rows(changes):
            key, idx = item.get("job"), item.get("idx")
            if not isinstance(key, str) or type(idx) is not int:
                raise InvalidInput("车牌记录无效")
            match = db.execute(
                """SELECT p.number,p.version FROM plates p
                   JOIN jobs j ON p.job=j.id JOIN registry r ON p.number=r.number
                   WHERE p.job=? AND p.idx=? AND p.decision!='ignored'
                   AND j.sample IS NULL AND j.id NOT IN (SELECT job FROM trash) AND r.category='关注'""",
                (key, idx),
            ).fetchone()
            if not match or match["number"] != item.get("number"):
                raise StaleRecord("该车牌已不再匹配，请刷新记录")
            check_version(item, match["version"])
            if item.get("handled") is False:
                db.execute("DELETE FROM acknowledged WHERE job=? AND idx=?", (key, idx))
            else:
                db.execute(
                    "INSERT OR REPLACE INTO acknowledged(job,idx,number,handled) VALUES(?,?,?,?)",
                    (key, idx, match["number"], now()),
                )
