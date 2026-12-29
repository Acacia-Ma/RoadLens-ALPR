"""Manual quadrilateral selection and revision of still-image plate readings."""

import hashlib
import math
import os
import tempfile
from pathlib import Path

from . import media
from .config import InvalidInput, StaleRecord
from .repository import crop_name, encode, normalized, now, plate_dict
from .tiles import coverage


def bounds(points, width, height, *, manual=True):
    """Validate TL, TR, BR, BL in source pixels before allocating a rectified crop."""
    if (
        not isinstance(points, list)
        or len(points) != 4
        or any(
            not isinstance(pt, list) or len(pt) != 2 or any(type(x) is not int for x in pt)
            for pt in points
        )
    ):
        raise InvalidInput("请指定车牌的四个角点")
    if any(not (0 <= x <= width and 0 <= y <= height) for x, y in points):
        raise InvalidInput("角点不能超出原图")
    edges = [(q[0] - p[0], q[1] - p[1]) for p, q in zip(points, points[1:] + points[:1])]
    for i, (dx, dy) in enumerate(edges):
        nx, ny = edges[(i + 1) % 4]
        if dx * ny <= dy * nx:
            raise InvalidInput("请按左上、右上、右下、左下的顺序调整四角，边线不可交叉")
    if edges[0][0] <= 0 or edges[1][1] <= 0 or edges[2][0] >= 0 or edges[3][1] >= 0:
        raise InvalidInput("请检查各角点的位置和顺序")
    if manual:
        lengths = [math.hypot(x, y) for x, y in edges]
        if min(lengths) < 4 or min(lengths[::2]) < 8:
            raise InvalidInput("选区太小，请沿车牌边缘重新框选")
        if max(lengths[::2]) * max(lengths[1::2]) > 8_000_000:
            raise InvalidInput("选区过大，请只框选车牌")
    xs, ys = zip(*points)
    return [min(xs), min(ys), max(xs), max(ys)]


def overlap(box, plates, target):
    for p in plates:
        if p["idx"] == target or p["decision"] == "ignored":
            continue
        iou, covered = coverage(box, p["box"])
        if iou >= 0.4 or covered >= 0.8:
            return p["idx"]
    return None


def selection(queue, key, data, save):
    points, layout = data.get("points"), data.get("layout")
    if layout not in ("单层", "双层"):
        raise InvalidInput("请选择单层或双层版式")
    target = data.get("idx")
    if target is not None and (type(target) is not int or target < 0):
        raise InvalidInput("车牌序号无效")
    with queue.mutex:
        job = queue.catalog.get(key, False)
        if job["kind"] == "video" or job["state"] != "done":
            raise StaleRecord("仅可框选已处理完成的图片或相机快照")
        if target is not None and target >= len(job["plates"]):
            raise StaleRecord("该车牌已变更，请重新打开选区")
        box = bounds(points, job["width"], job["height"])
        raw = (queue.path / key / "input").read_bytes()
    reading = queue.engine.read_region(media.decode_image(raw), points, box, layout)
    if not save:
        return dict(
            reading.info,
            crop=media.thumbnail(reading.crop),
            overlap=overlap(box, job["plates"], target),
        )
    number, note = normalized(data.get("number")), data.get("note", "")
    if not isinstance(note, str) or len(note) > 200:
        raise InvalidInput("备注最多 200 字")
    # The caller supplies only geometry and human edits. Scores and crop come from a fresh read.
    with queue.mutex:
        if key in queue.bundles.busy:
            raise StaleRecord("正在导出该任务，请稍后保存")
        with queue.catalog.db(True) as db:
            current = queue.catalog._get(db, key)
            if current["sample"]:
                if data.get("save") is not True:
                    raise StaleRecord("保存选区时请同时保存示例")
                db.execute("UPDATE jobs SET sample=NULL,created=? WHERE id=?", (now(), key))
            plates = [
                plate_dict(row)
                for row in db.execute("SELECT * FROM plates WHERE job=? ORDER BY idx", (key,))
            ]
            if type(data.get("count")) is not int or data["count"] != len(plates):
                raise StaleRecord("任务的车牌数量已改变，请重新打开选区")
            duplicate = overlap(box, plates, target)
            if duplicate is not None:
                raise StaleRecord(f"选区与第 {duplicate + 1} 项重叠，请调整已有车牌")
            if target is None and len(plates) >= 500:
                raise InvalidInput("单张图片最多保留 500 项")
            prior = plates[target] if target is not None else None
            idx = len(plates) if target is None else target
            if prior:
                if type(data.get("version")) is not int or data["version"] != prior["version"]:
                    raise StaleRecord("该车牌已在其他窗口修改，请重新打开选区")
                if coverage(box, prior["box"])[1] < 0.2:
                    raise InvalidInput("请在原车牌附近调整。如需补录其他位置，请使用新选区")
            _record(db, key, idx, reading, prior, number, note.strip(), queue.path / key / "results")
        return dict(job=queue.catalog.get(key), idx=idx)


def _record(db, key, idx, reading, prior, number, note, folder):
    version = prior["version"] + 1 if prior else 1
    info = dict(reading.info, regionVersion=version, origin="manual")
    stamp = now()
    decision = "confirmed" if number == info["number"] else "corrected"
    if prior:
        if prior.get("origin") != "manual":
            info["origin"] = "refined"
        # Cover the old AND the corrected area in all redaction outputs.
        old, new = prior.get("maskBox", prior["box"]), info["box"]
        info["maskBox"] = [
            min(old[0], new[0]),
            min(old[1], new[1]),
            max(old[2], new[2]),
            max(old[3], new[3]),
        ]
        db.execute(
            "INSERT INTO region_history VALUES(?,?,?,?,?)", (key, idx, version, encode(prior), stamp)
        )
        db.execute(
            "UPDATE plates SET info=?,number=?,decision=?,note=?,version=? WHERE job=? AND idx=?",
            (encode(info), number, decision, note, version, key, idx),
        )
        if number != prior["number"]:
            db.execute("DELETE FROM acknowledged WHERE job=? AND idx=?", (key, idx))
    else:
        db.execute(
            "INSERT INTO plates(job,idx,info,number,decision,note,version) VALUES(?,?,?,?,?,?,?)",
            (key, idx, encode(info), number, decision, note, version),
        )
    db.execute(
        "INSERT INTO reviews VALUES(?,?,?,?,?,?,?)", (key, idx, version, number, decision, note, stamp)
    )
    # Use immutable versioned media so every previous crop remains inspectable.
    path = folder / crop_name(dict(info, idx=idx))
    raw = media.jpeg(reading.crop, 500, 97)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        temp_path = Path(tmp) / "crop.jpg"
        temp_path.write_bytes(raw)
        os.replace(temp_path, path)
    db.execute(
        "UPDATE jobs SET meta=json_patch(meta,?) WHERE id=?",
        (encode({"mediaHashes": {"results/" + path.name: hashlib.sha256(raw).hexdigest()}}), key),
    )
