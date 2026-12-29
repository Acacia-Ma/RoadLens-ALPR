"""Offline report and spreadsheet for a selected set of completed jobs."""

import csv
import io
import json
from datetime import datetime
from html import escape
from zipfile import ZIP_DEFLATED

from . import PRODUCT
from .config import ROOT
from .i18n import translate
from .repository import crop_name

DECISIONS = {"confirmed": "已确认", "corrected": "已修正", "pending": "待复核", "ignored": "已忽略"}
DIRECTIONS = {"in": "入口", "out": "出口", "unknown": "未指定"}


def safe(value):
    field = "" if value is None else str(value)
    if field.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + field
    return field


def local(ms):
    return datetime.fromtimestamp(ms / 1000).strftime("%Y-%m-%d %H:%M:%S") if ms is not None else ""


# Inline the same self-contained stylesheet as the browser's traffic export.
PRINT_CSS = ROOT / "frontend/src/styles/report.css"


def write_report(archive, jobs, root, progress, language="zh"):
    def tr(text):
        return translate(text, language)

    csv_file = io.StringIO(newline="")
    writer = csv.writer(csv_file)
    writer.writerow(
        tr(key)
        for key in [
            "序号",
            "文件名",
            "导入时间",
            "点位",
            "方向",
            "拍摄时间",
            "当前号码",
            "模型读数",
            "颜色",
            "版式",
            "检测分数",
            "OCR 均分",
            "状态",
            "备注",
            "出现帧数",
            "最佳帧秒数",
            "任务 ID",
            "定位来源",
            "时间依据",
        ]
    )
    plates = [p for j in jobs for p in j["plates"]]
    effective = [p for p in plates if p["decision"] != "ignored"]
    pending = sum(p["decision"] == "pending" for p in plates)
    unique = len({p["number"] for p in effective if p["number"]})
    counts = [
        ("任务总数", len(jobs)),
        ("有效记录", len(effective)),
        ("不同号码", unique),
        ("待复核", pending),
    ]
    summary = "".join(f"<span>{tr(label)}<b>{number}</b></span>" for label, number in counts)
    columns = ("裁图", "当前号码", "模型读数", "类型", "检测 / 文字", "状态", "备注")
    header = "".join(f"<th>{tr(key)}</th>" for key in columns)
    html = [
        f'<!DOCTYPE html><html lang="{"en" if language == "en" else "zh-CN"}"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src &apos;none&apos;; img-src &apos;self&apos; file:; style-src &apos;unsafe-inline&apos;">',
        f"<title>{PRODUCT} · {tr('识别报告')}</title>",
        f"<style>{PRINT_CSS.read_text(encoding='utf-8')}</style><body>",
        f"<header><b>{PRODUCT}<span>YOLO26</span></b><time>{tr('导出于')} {datetime.now():%Y-%m-%d %H:%M}</time></header>",
        f"<h1>{tr('车牌识别报告')}</h1><section>{summary}</section>",
        "<p>"
        + tr(
            "视频按连续轨迹计数。有效记录排除已忽略项，表中保留原读数供复核。报告含车牌及缩略图，请妥善保管。"
        )
        + "</p>",
    ]
    for n, job in enumerate(jobs, 1):
        progress(n - 1, 0)
        folder = root / job["id"] / "results"
        details = job.get("context", {})
        station = details.get("station", "")
        direction = details.get("direction", "unknown")
        gate = tr(DIRECTIONS[direction])
        when = local(details.get("captured"))
        basis = {
            "exif": "照片 EXIF",
            "manual": "手动填写",
            "filename": "文件名",
            "camera": "相机采集",
            "video": "视频帧时间",
        }.get(details.get("timeSource"), "拍摄" if when else "导入")
        at = (tr("拍摄于") + " " + when) if when else (tr("导入于") + " " + local(job["created"]))
        info = f"{station} {gate}" if station or direction != "unknown" else ""
        metadata = "　·　".join(
            filter(None, (at, info, f"{job['width']} × {job['height']}", job["device"]))
        )
        thumb = f"crops/{n:03d}-scene.jpg"
        archive.write(folder / "thumb.jpg", thumb)
        html.extend(
            [
                f'<article><img src="{thumb}" alt=""><div><h2><span>{n:03d}</span>{escape(job["name"])}</h2>',
                f"<small>{escape(metadata)}</small></div></article>",
                f'<div><table class="plates"><thead><tr>{header}</tr></thead><tbody>',
            ]
        )
        if not job["plates"]:
            html.append(f'<tr><td colspan="7">{tr("未检出车牌")}</td></tr>')
        for index, p in enumerate(job["plates"]):
            progress(n - 1, index / len(job["plates"]))
            decision = tr(DECISIONS[p["decision"]])
            origin = tr({"manual": "手动补录", "refined": "选区调整"}.get(p.get("origin"), "模型检测"))
            score = f"{p['score']:.1%}" if p["score"] is not None else origin
            fields = [
                n,
                job["name"],
                local(job["created"]),
                station,
                gate,
                when,
                p["number"],
                p["original"],
                tr(p["color"]),
                tr(p["layout"]),
                p["score"],
                p["ocr"],
                decision,
                p["note"],
                p.get("hits"),
                p.get("at"),
                job["id"],
                origin,
                tr(basis),
            ]
            writer.writerow([safe(v) for v in fields])
            path = f"crops/{n:03d}-{index + 1}.jpg"
            archive.write(folder / crop_name(p), path)
            cells = [
                p["number"] or tr("未读出"),
                p["original"] or "—",
                tr(p["color"]) + " · " + tr(p["layout"]),
                f"{score} / {p['ocr']:.1%}",
                decision,
                p["note"],
            ]
            html.append(
                f'<tr><td><img src="{path}" alt=""></td>'
                + "".join(f"<td>{escape(v)}</td>" for v in cells)
                + "</tr>"
            )
        html.append("</tbody></table></div>")
    html.append("</body></html>")
    archive.writestr("report.html", "".join(html).encode("utf8"), ZIP_DEFLATED)
    archive.writestr("records.csv", csv_file.getvalue().encode("utf-8-sig"), ZIP_DEFLATED)
    archive.writestr(
        "tasks.json", json.dumps(jobs, ensure_ascii=False, indent=2).encode("utf8"), ZIP_DEFLATED
    )
