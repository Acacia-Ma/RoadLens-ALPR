"""Curate reviewed photos into offline plate pose and OCR annotations."""

import hashlib
import json
from collections import defaultdict
from zipfile import ZIP_DEFLATED

from . import PRODUCT
from .config import InvalidInput
from .i18n import translate
from .regions import bounds
from .repository import crop_name

CLASSES = {"单层": 0, "双层": 1}


def accepted(job):
    return [p for p in job["plates"] if p["decision"] in ("confirmed", "corrected")]


def validate(jobs):
    for job in jobs:
        if job["kind"] == "video":
            raise InvalidInput("标注数据集只支持图片和相机快照")
        plates = accepted(job)
        if not plates or any(p["decision"] == "pending" for p in job["plates"]):
            raise InvalidInput(f"请先完成复核，并至少保留一个车牌：{job['name']}")
        for p in plates:
            try:
                bounds(p.get("points"), job["width"], job["height"], manual=False)
                if p["layout"] not in CLASSES or not p["number"]:
                    raise InvalidInput("标注缺失")
            except InvalidInput as exc:
                raise InvalidInput(
                    f"{job['name']} 第 {p['idx'] + 1} 项角点或版式异常，请先框选调整"
                ) from exc


def pose_line(plate, width, height):
    # The provided model uses [4, 2], without a visibility field.
    points = plate["points"]
    x1, y1, x2, y2 = plate["box"]
    xs, ys = zip(*points)
    x1, y1 = max(0, min(x1, *xs)), max(0, min(y1, *ys))
    x2, y2 = min(width, max(x2, *xs)), min(height, max(y2, *ys))
    values = [(x1 + x2) / (2 * width), (y1 + y2) / (2 * height), (x2 - x1) / width, (y2 - y1) / height]
    for x, y in points:
        values.extend([x / width, y / height])
    return str(CLASSES[plate["layout"]]) + " " + " ".join(f"{v:.8f}" for v in values)


def partitions(jobs, hashes):
    """Place identical views and any chain of shared plate numbers on the same side."""
    sets = list(range(len(jobs)))

    def root(i):
        while sets[i] != i:
            sets[i] = sets[sets[i]]
            i = sets[i]
        return i

    first = {}
    for i, job in enumerate(jobs):
        identifiers = [("photo", hashes[i])] + [("plate", p["number"]) for p in accepted(job)]
        if source := job.get("frameSource"):
            identifiers.append(("clip", source["job"]))
        for identifier in identifiers:
            sets[root(i)] = root(first.setdefault(identifier, i))
    groups = defaultdict(list)
    for i in range(len(jobs)):
        groups[root(i)].append(i)
    target = max(1, round(len(jobs) * 0.2))
    val = set()
    ordered = sorted(groups.values(), key=lambda g: (len(g), min(hashes[i] for i in g)))
    for g in ordered[:-1]:
        if not val or abs(len(val) + len(g) - target) < abs(len(val) - target):
            val.update(g)
    return ["val" if i in val else "train" for i in range(len(jobs))]


def write_dataset(archive, jobs, root, progress, language="zh"):
    paths = [root / job["id"] / "results" for job in jobs]
    hashes = []
    for i, path in enumerate(paths):
        progress(i * 0.15, 0)
        with (path / "view.jpg").open("rb") as stream:
            hashes.append(hashlib.file_digest(stream, "sha256").hexdigest())
    split = partitions(jobs, hashes)
    rows = ["crop\tnumber\tcolor\tlayout\tsplit\timage\tline"]
    images = []
    for i, (job, folder, group) in enumerate(zip(jobs, paths, split)):
        stem = f"scene-{i + 1:04d}"
        photo = f"images/{group}/{stem}.jpg"
        label = f"labels/{group}/{stem}.txt"
        archive.write(folder / "view.jpg", photo)
        lines, regions = [], []
        plates = accepted(job)
        w, h = job["width"], job["height"]
        for n, p in enumerate(plates, 1):
            progress(len(jobs) * 0.15 + i * 0.85, 0.85 * (n - 1) / len(plates))
            lines.append(pose_line(p, w, h))
            crop = f"ocr/{group}/{stem}-{n:03d}.jpg"
            archive.write(folder / crop_name(p), crop)
            rows.append("\t".join([crop, p["number"], p["color"], p["layout"], group, photo, str(n)]))
            regions.append(
                dict(
                    number=p["number"],
                    color=p["color"],
                    layout=p["layout"],
                    origin=p.get("origin", "detector"),
                    points=p["points"],
                    crop=crop,
                )
            )
        archive.writestr(label, "\n".join(lines) + "\n", ZIP_DEFLATED)
        images.append(dict(image=photo, labels=label, split=group, width=w, height=h, regions=regions))
    validation = split.count("val")
    summary = dict(
        train=len(jobs) - validation,
        val=validation,
        plates=len(rows) - 1,
        duplicates=len(hashes) - len(set(hashes)),
    )
    manifest = dict(
        summary=summary,
        classes=["single", "double"],
        kpt_shape=[4, 2],
        corners=["TL", "TR", "BR", "BL"],
        images=images,
    )
    archive.writestr(
        "annotations.json", json.dumps(manifest, ensure_ascii=False, indent=2), ZIP_DEFLATED
    )
    archive.writestr("ocr.tsv", "\n".join(rows) + "\n", ZIP_DEFLATED)
    if validation:
        archive.writestr(
            "data.yaml",
            "train: images/train\nval: images/val\nkpt_shape: [4, 2]\nnames: [single, double]\n",
        )
    notice = (
        "可从解压目录中的 data.yaml 读取图片与标签。"
        if validation
        else "所有图片属于同一关联组，只有 train 目录。请补充独立的验证图片后再训练，未生成 data.yaml。"
    )
    if language == "en":
        guide = f"""{PRODUCT} · YOLO26 plate dataset
Training images {summary["train"]} · Validation images {validation} · Annotations {summary["plates"]}
{translate(notice, language)}
Images with the same reviewed plate, identical pixels or frames from one video job stay in one split. The target validation share is 20%. Group sizes determine the actual share.
Duplicate images {summary["duplicates"]}. Each manual annotation is kept. Check for duplicates, missing plates and ignored regions before training.
Images are unredacted JPGs in their displayed orientation. Keep the full frames private.
Each label line gives class, center x/y, width, height, then x/y pairs for the top left, top right, bottom right and bottom left corners.
Class 0 means single-row, 1 means double-row. Coordinates are normalized by full image width and height. Avoid horizontal flipping.
ocr.tsv is a UTF-8 tab-separated index of rectified crops. The line column counts from 1 in the corresponding label file. Two-row crops keep both rows.
annotations.json contains pixel coordinates and current readings. Ignored plates are omitted from labels but may still be visible. Machine-readable color and layout values keep their original vocabulary.
"""
    else:
        guide = f"""{PRODUCT} · YOLO26 车牌标注数据集
训练图片 {summary["train"]} 张，验证图片 {validation} 张，有效标注 {summary["plates"]} 条。
{notice}
按复核号码、画面内容和来源视频任务归组。同号、相同画面或同一视频任务的截帧不跨组。约 20% 图片用于验证，实际比例受分组大小影响。
重复画面 {summary["duplicates"]} 张，保留各次人工标注。训练前请检查重复项、漏标及已忽略区域。
图片是工作台显示方向的未遮挡 JPG，全图可能包含其他可识别信息。请妥善保管。
labels 每行依次为类别、中心 x、中心 y、宽、高、左上、右上、右下、左下四角的 x y。
类别 0 为单层，1 为双层。坐标按整图宽高归一化。车牌不宜左右镜像。
ocr.tsv 为 UTF-8 制表符分隔的校正裁图索引，line 从 1 起与对应标签行匹配。双层裁图保留上下两排。
annotations.json 保存像素坐标与当前号码。已忽略结果不写入标注，图片中仍可能可见。
"""
    archive.writestr("README.txt", guide, ZIP_DEFLATED)
    return summary
