"""Localize presentation fields only. Stored records and machine exports stay canonical."""

import json
import locale
import os
import re
from functools import lru_cache

from .config import ROOT


@lru_cache(maxsize=1)
def english():
    return json.loads((ROOT / "locales" / "en.json").read_text(encoding="utf-8"))


def translate(text, language):
    return english().get(text, text) if language == "en" else text


def console_language():
    """Resolve the console independently from each browser's preference."""
    chosen = os.getenv("ROADLENS_LANG", "").lower()
    if chosen in ("zh", "en"):
        return chosen
    try:
        system = (locale.getlocale()[0] or "").lower()
    except ValueError:
        return "zh"
    return "en" if re.split("[-_]", system)[0] in {"en", "english"} else "zh"


def cli_text(source, *values):
    label = translate(source, console_language())
    return label.format(*values) if values else label


def launch_url(port):
    # Only an explicit override may change a saved browser language.
    lang = os.getenv("ROADLENS_LANG", "").lower()
    url = f"http://127.0.0.1:{port}/"
    return url + f"?lang={lang}" if lang in ("en", "zh") else url


# Only service-generated messages are passed here, never notes or plate values.
# Placeholders can contain a filename. Those arguments must remain unchanged.
_PATTERNS = (
    (r"请先完成复核，并至少保留一个车牌：(.+)", "请先完成复核，并至少保留一个车牌：{0}"),
    (r"(.+) 第 (\d+) 项角点或版式异常，请先框选调整", "{0} 第 {1} 项角点或版式异常，请先框选调整"),
    (
        r"(.+) 与识别时的内容不一致，请先核对文件或从可信备份恢复",
        "{0} 与识别时的内容不一致，请先核对文件或从可信备份恢复",
    ),
    (r"视频在第 (\d+) 帧中断，请检查源文件", "视频在第 {0} 帧中断，请检查源文件"),
    (r"文件超过 (\d+) MiB", "文件超过 {0} MiB"),
    (r"单个文件不能超过 (\d+) MiB", "单个文件不能超过 {0} MiB"),
    (
        r"模型缺失或校验不匹配，请恢复 backend/model/(.+)",
        "模型缺失或校验不匹配，请恢复 backend/model/{0}",
    ),
    (r"每次可操作 1 至 (\d+) 条记录", "每次可操作 1 至 {0} 条记录"),
    (r"第 (\d+) 行多于 4 列", "第 {0} 行多于 4 列"),
    (r"第 (\d+) 行与前面的号码重复", "第 {0} 行与前面的号码重复"),
    (r"第 (\d+) 行的 CSV 格式错误", "第 {0} 行的 CSV 格式错误"),
    (r"选区与第 (\d+) 项重叠，请调整已有车牌", "选区与第 {0} 项重叠，请调整已有车牌"),
)


def error_text(message, language):
    if language != "en":
        return message
    catalog = english()
    if message in catalog:
        return catalog[message]
    if row := re.fullmatch(r"第 (\d+) 行 · (.+)", message):
        return catalog["第 {0} 行 · {1}"].format(row[1], error_text(row[2], language))
    if field := re.fullmatch(r"(子目录|点位|备注|有效期)限 (\d+) 个字符，不能含换行或制表符", message):
        return catalog["{0}限 {1} 个字符，不能含换行或制表符"].format(catalog[field[1]], field[2])
    for pattern, key in _PATTERNS:
        if match := re.fullmatch(pattern, message, flags=re.DOTALL):
            return catalog[key].format(*match.groups())
    return message
