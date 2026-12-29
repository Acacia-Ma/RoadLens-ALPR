"""Offline restore to a fresh workspace, called by the project launcher."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from roadlens.backup import restore
from roadlens.config import InvalidInput
from roadlens.i18n import cli_text, console_language, error_text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        jobs, people = restore(args.archive, args.destination)
    except InvalidInput as exc:
        raise SystemExit(cli_text("恢复失败，{0}", error_text(str(exc), console_language()))) from None
    except Exception as exc:
        raise SystemExit(
            cli_text(
                "恢复失败，请检查压缩包是否完整、目标目录可写或磁盘空间是否充足 ({0})",
                type(exc).__name__,
            )
        ) from None
    print(
        cli_text("已校验并恢复 {0} 个任务、{1} 条名单。工作区位于 {2}", jobs, people, args.destination),
        flush=True,
    )


if __name__ == "__main__":
    main()
