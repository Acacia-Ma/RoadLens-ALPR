"""Windows entry point. The installed version needs only Python and the local runtime."""

import argparse
import datetime
import http.client
import json
import os
import re
import subprocess
import time
import webbrowser
from pathlib import Path

from bootstrap import PYTHON, ROOT, ensure_frontend, ensure_python, installer_lock
from roadlens import PRODUCT, VERSION
from roadlens.i18n import cli_text, launch_url


def marker_record(root):
    try:
        # Byte zero belongs to the Windows advisory lock.
        with (root / "server.lock").open("rb", buffering=0) as marker:
            marker.seek(1)
            record = json.loads(marker.read(4096))
        port, identity = record["port"], record["id"]
        if (
            Path(record["root"]) != root
            or type(port) is not int
            or not 1 <= port <= 65535
            or not isinstance(identity, str)
            or not re.fullmatch("[a-f0-9]{32}", identity)
        ):
            return None
    except (OSError, ValueError, TypeError, KeyError):
        return None
    return record


def identify(root, *, stopping=False):
    """Only reuse a live server that owns this workspace, even after copying a project."""
    record = marker_record(root)
    if not record:
        return None
    port, identity = record["port"], record["id"]
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        connection.request("GET", "/api/system")
        response = connection.getresponse()
        if response.status == 200:
            data = json.loads(response.read(65536))
            if (
                isinstance(data, dict)
                and data.get("product") in (PRODUCT, "YOLOv26-Car-Detection-System")
                and data.get("serviceId") == identity
            ):
                # A verified older instance can be stopped but must not serve the new UI.
                if data["product"] != PRODUCT and not stopping:
                    raise SystemExit(
                        cli_text("此工作区仍在运行旧版。请先停止旧服务，再启动 RoadLens-ALPR。")
                    )
                return record, data.get("engine", {}).get("requested") if isinstance(
                    data.get("engine"), dict
                ) else None
    except (OSError, http.client.HTTPException, ValueError):
        pass
    finally:
        connection.close()
    return None


def running_service(root):
    result = identify(root)
    if result:
        record, device = result
        return record["port"], device
    return None


def stop_service(root, port=None):
    found = identify(root, stopping=True)
    if not found:
        marker = root / "server.lock"
        if marker.exists() and marker.stat().st_size > 1:
            raise SystemExit(cli_text("未核实当前工作区的服务身份，未发送停止请求。请检查启动窗口。"))
        print(cli_text("当前工作区未启动服务。"), flush=True)
        return
    record, _ = found
    if port is not None and record["port"] != port:
        raise SystemExit(cli_text("端口与此工作区不符，未发送停止请求。"))
    if record.get("localStop") is not True:
        raise SystemExit(cli_text("正在运行的版本不支持停止入口，请在原启动窗口按 Ctrl+C。"))
    identity = record["id"]
    conn = http.client.HTTPConnection("127.0.0.1", record["port"], timeout=3)
    try:
        conn.request("GET", "/api/pulse")
        res = conn.getresponse()
        if res.status != 200:
            raise ValueError
        state = json.loads(res.read(4 * 1024**2))
        if not isinstance(state, dict) or "active" not in state or "bundle" not in state:
            raise ValueError
        if state["active"]:
            raise SystemExit(cli_text("还有排队或识别中的任务，请等待完成或先在任务中心取消。"))
        if state["bundle"]:
            raise SystemExit(cli_text("有未完成或未取走的导出，请先下载或关闭导出。"))
    except (OSError, http.client.HTTPException, ValueError) as exc:
        raise SystemExit(cli_text("未能确认任务状态，未发送停止请求。")) from exc
    finally:
        conn.close()
    request = root / (".stop-" + identity + ".request")
    token = str(time.time() + 4).encode("ascii")
    try:
        with request.open("xb") as f:
            f.write(token)
    except FileExistsError as exc:
        raise SystemExit(cli_text("此工作区已有停止请求。请查看原启动窗口。")) from exc
    try:
        until = time.monotonic() + 8
        while time.monotonic() < until:
            time.sleep(0.18)
            if not marker_record(root):
                print(cli_text("RoadLens-ALPR | 已停止本工作区的服务。"), flush=True)
                return
        raise SystemExit(cli_text("服务仍在运行。请等待上传、下载、收件扫描或导出结束后重试。"))
    finally:
        if (
            not request.is_symlink()
            and request.is_file()
            and request.stat().st_size == len(token)
            and request.read_bytes() == token
        ):
            request.unlink()


def show_help():
    """Available before the project environment has been created."""
    print(f"{PRODUCT} {VERSION}  | ", cli_text("本机车牌识别工作台"))
    print(cli_text("不带参数时自动准备项目环境并打开工作台。"))
    print()
    options = (
        ("-Lang zh|en", cli_text("启动提示和打开页面的语言，zh 为简体中文，en 为英文。")),
        ("-DataDir PATH", cli_text("指定工作区目录，默认使用项目下的 var。")),
        ("-Port N", cli_text("固定本机端口。默认优先用 5026，被占用时由系统分配。")),
        ("-Cpu", cli_text("使用 CPU 推理，保留已安装的 GPU 依赖。")),
        ("-Cuda", cli_text("要求 CUDA 依赖。与 -Cpu 互斥。")),
        ("-Setup", cli_text("检查或安装项目内的 Python 依赖后退出。")),
        ("-Check", cli_text("验证模型并识别两张内置样图后退出。")),
        ("-Build", cli_text("重新安装前端依赖并构建界面，需要 Node.js 和 npm。")),
        ("-Once", cli_text("仍会自动换源。所有源均失败时退出，跳过下一轮重试。")),
        ("-Open", cli_text("在浏览器中打开工作台，快捷启动默认开启。")),
        ("-NoBrowser", cli_text("只启动服务，不打开浏览器标签页。")),
        ("-Restore [ZIP]", cli_text("校验备份并恢复到新目录。省略 ZIP 路径时可拖入文件。")),
        ("-Stop", cli_text("停止指定工作区的空闲服务。")),
        ("-Help, -h", cli_text("显示帮助后退出，不会安装依赖或启动服务。")),
    )
    for flag, description in options:
        print(f"  {flag:<16} {description}")
    print()
    print(cli_text("使用示例"))
    print(r"  .\RoadLens-ALPR.cmd -Lang en")
    print(r"  .\RoadLens-ALPR.cmd -Check -Cpu")
    print(r'  .\RoadLens-ALPR.cmd -DataDir "D:\RoadLens-ALPR Data" -Port 5030')
    print(r'  .\RoadLens-ALPR.cmd -Stop -DataDir "D:\RoadLens-ALPR Data"')
    print(cli_text("也可用小写双横线参数，如 --lang en。"))


def main():
    parser = argparse.ArgumentParser(prog="RoadLens-ALPR.cmd", add_help=False)
    parser.add_argument("-h", "-Help", "--help", action="store_true", dest="help")
    parser.add_argument("-Lang", "--lang", choices=["zh", "en"], type=str.lower)
    parser.add_argument("-Port", "--port", type=int)
    parser.add_argument("-DataDir", "--data-dir", type=Path)
    parser.add_argument("-Stop", "--stop", action="store_true")
    parser.add_argument("-Restore", "--restore", nargs="?", const="")
    for flag in ["Setup", "Cuda", "Check", "Build", "Cpu", "Open", "NoBrowser", "Once"]:
        parser.add_argument("-" + flag, "--" + flag.lower(), action="store_true")
    args = parser.parse_args()
    if args.lang:
        os.environ["ROADLENS_LANG"] = args.lang
    if args.help:
        show_help()
        return
    if args.port is not None and not 1 <= args.port <= 65535:
        parser.error(cli_text("端口号应在 1 到 65535 之间。"))
    if args.restore is not None and (args.check or args.setup):
        parser.error(cli_text("恢复备份不能与 -Setup 或 -Check 一同使用。"))
    if args.stop:
        if args.restore is not None or any([args.cpu, args.cuda, args.setup, args.check, args.build]):
            parser.error(cli_text("停止服务仅接受 -DataDir、-Port 和 -Lang 参数。"))
        stop_service(
            (args.data_dir or Path(os.environ.get("ROADLENS_DATA", ROOT / "var"))).resolve(), args.port
        )
        return
    args.open = args.open and not args.nobrowser
    if args.cpu and args.cuda:
        parser.error(cli_text("请在 -Cpu 和 -Cuda 之间选择一项。"))
    os.environ.pop("PYTHONPATH", None)
    os.environ.pop("PYTHONHOME", None)
    os.environ["PYTHONUTF8"] = "1"
    os.environ["PYTHONNOUSERSITE"] = "1"
    os.environ["VIRTUAL_ENV"] = str(ROOT / ".venv")
    with installer_lock():
        ensure_python(cpu=args.cpu, cuda=args.cuda, once=args.once, setup=args.setup)
        if args.setup:
            return
        if not args.check:
            ensure_frontend(args.build, args.once)
    os.environ["PORT"] = str(args.port or 5026)
    if args.cpu:
        os.environ["MODEL_DEVICE"] = "cpu"
    root = (args.data_dir or Path(os.environ.get("ROADLENS_DATA", ROOT / "var"))).resolve()
    if args.restore is not None:
        raw = args.restore or input(
            cli_text("请将 RoadLens-ALPR 备份 ZIP 拖入此窗口，然后按回车") + "\n"
        ).strip().strip('"')
        if not raw:
            raise SystemExit(cli_text("未选择备份"))
        if not args.data_dir:
            root = ROOT / "var-restored" / datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        subprocess.run(
            [str(PYTHON), "tools/restore.py", str(Path(raw).resolve()), str(root)], cwd=ROOT, check=True
        )
        print(
            cli_text("下次打开此工作区请运行 {0}", f'.\\RoadLens-ALPR.cmd -DataDir "{root}"'),
            flush=True,
        )
    os.environ["ROADLENS_DATA"] = str(root)
    if args.check:
        subprocess.run([str(PYTHON), "tools/check.py"], cwd=ROOT, check=True)
        return
    service = running_service(root)
    if service:
        port, device = service
        url = launch_url(port)
        if (
            (args.port is not None and args.port != port)
            or (args.cpu and device != "cpu")
            or (args.cuda and device == "cpu")
        ):
            raise SystemExit(
                cli_text("此工作区已在 {0} 运行。更换端口或推理设备前，请先关闭原服务。", url)
            )
        print(cli_text("RoadLens-ALPR | 已在此工作区运行 |"), url, flush=True)
        if args.open:
            webbrowser.open(url)
        return
    command = [str(PYTHON), "backend/app.py"]
    if args.port is None:
        command.append("--auto-port")
    if args.open:
        command.append("--open")
    subprocess.run(command, cwd=ROOT, check=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode) from None
