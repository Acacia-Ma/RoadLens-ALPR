"""Verify the shipped weights and run end-to-end inference against two fixtures."""

import argparse
import hashlib
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def main():
    from roadlens.config import EXAMPLES, FRONTEND, WEIGHTS, data_root
    from roadlens.i18n import cli_text
    from roadlens.media import decode_image, ffmpeg_path
    from roadlens.recognition import Engine

    parser = argparse.ArgumentParser()
    parser.add_argument("--compare", type=Path, help="Path to the supplied YOLOv26 repository")
    args = parser.parse_args()
    engine = Engine(data_root(), os.getenv("MODEL_DEVICE", "auto"))
    for name, check in engine.checks.items():
        if not check["valid"]:
            raise SystemExit(cli_text("权重缺失或校验失败，{0}", name))
        if args.compare:
            with (args.compare / "backend" / "model" / name).open("rb") as handle:
                if hashlib.file_digest(handle, "sha256").hexdigest() != WEIGHTS[name]:
                    raise SystemExit(cli_text("权重与来源仓库不一致，{0}", name))
        print("OK", name, check["digest"])
    if args.compare:
        for local in sorted((ROOT / "backend" / "plate_recognition").glob("*.py")):
            reference = args.compare / local.relative_to(ROOT)
            if local.read_bytes() != reference.read_bytes():
                raise SystemExit(cli_text("OCR 源码与来源仓库不一致，{0}", local.name))
            print("OK", local.name)
    for slug, numbers in [("avenue", {"沪A6K219", "沪AD58271"}), ("van", {"京EA5331"})]:
        frame = decode_image(EXAMPLES[slug].path.read_bytes())
        start = time.perf_counter()
        plates = engine.read(frame, 0.30)
        print(
            slug, engine.device, engine.device_name, round((time.perf_counter() - start) * 1000), "ms"
        )
        for r in plates:
            print(
                r.info["number"], cli_text(r.info["color"]), cli_text(r.info["layout"]), r.info["score"]
            )
        if set(r.info["number"] for r in plates) != numbers:
            raise SystemExit(cli_text("示例识别结果与预期不符，请核对模型和推理设备。"))
    print("FFmpeg (libx264)", ffmpeg_path() or cli_text("不可用，视频功能受限"))
    print(cli_text("前端已构建") if (FRONTEND / "index.html").exists() else cli_text("需要构建前端"))


if __name__ == "__main__":
    main()
