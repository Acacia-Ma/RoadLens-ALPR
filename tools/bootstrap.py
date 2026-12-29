"""First-run installation into the project's own venv, with per-process mirror failover."""

import os
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

# The installer needs translations before the project environment exists.
# roadlens.i18n and its configuration use only the standard library.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from roadlens.i18n import cli_text

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
CACHE = ROOT / ".roadlens-cache"
REQUIREMENTS = ROOT / "backend/requirements.txt"
PYPI = (
    "https://pypi.org/simple",
    "https://pypi.tuna.tsinghua.edu.cn/simple",
    "https://mirrors.aliyun.com/pypi/simple/",
)
CUDA = ("https://download.pytorch.org/whl/cu126", "https://mirror.sjtu.edu.cn/pytorch-wheels/cu126/")
NPM = ("https://registry.npmjs.org/", "https://registry.npmmirror.com/")
PIP = [
    str(PYTHON),
    "-I",
    "-X",
    "utf8",
    "-m",
    "pip",
    "--isolated",
    "--disable-pip-version-check",
    "--no-input",
    "--cache-dir",
    str(CACHE / "pip"),
    "--timeout",
    "24",
    "--retries",
    "1",
]


def say(message):
    print("[RoadLens-ALPR] " + message, flush=True)


@contextmanager
def installer_lock():
    """Concurrent double-clicks must not let two installers modify the same venv."""
    CACHE.mkdir(exist_ok=True)
    with (CACHE / "install.lock").open("a+b") as fd:
        if os.name == "nt":
            import msvcrt

            while True:
                fd.seek(0)
                try:
                    msvcrt.locking(fd.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as exc:
                    if exc.errno not in (11, 13, 36):
                        raise
                    say(cli_text("另一个窗口正在准备环境，等待安装完成…"))
                    time.sleep(3)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX)
        yield


def try_sources(label, sources, command, *, cwd=ROOT):
    for index, url in enumerate(sources):
        host = urlsplit(url).hostname or cli_text("本地")
        say(f"{cli_text(label)} · {host} ({index + 1}/{len(sources)})")
        result = subprocess.run(command(url), cwd=cwd, check=False)
        if result.returncode == 0:
            return True
        if index + 1 < len(sources):
            say(cli_text("当前源未能完成安装，自动切换下一个镜像。"))
    return False


def retry_until_ready(step, once):
    delay = 12
    while not step():
        if once:
            raise SystemExit(cli_text("所有候选源均失败。缓存已保留，可稍后重新启动。"))
        say(cli_text("依赖还未就绪，{0} 秒后自动重试。缓存已保留，按 Ctrl+C 可停止。", delay))
        time.sleep(delay)
        delay = min(90, delay * 2)


def local_python():
    check = "import sys, pathlib; sys.exit(pathlib.Path(sys.prefix).resolve()!=pathlib.Path(sys.argv[1]).resolve() or not (3,11)<=sys.version_info[:2]<=(3,13))"
    return (
        PYTHON.is_file()
        and subprocess.run(
            [str(PYTHON), "-I", "-c", check, str(ENV)],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode
        == 0
    )


def create_environment():
    if ENV.is_symlink() or ENV.resolve() != ROOT / ".venv":
        raise SystemExit(cli_text(".venv 必须是项目内的独立目录。"))
    if not local_python():
        if not (3, 11) <= sys.version_info[:2] <= (3, 13):
            raise SystemExit(cli_text("创建项目环境需要 64 位 Python 3.11 至 3.13。"))
        say(cli_text("正在创建项目独立环境 .venv"))
        subprocess.run([sys.executable, "-I", "-m", "venv", str(ENV)], check=True)
        if not local_python():
            raise SystemExit(cli_text("无法创建项目内的 .venv，请检查 Python 与项目目录权限。"))
    if not (
        ENV
        / (
            "Lib/site-packages"
            if os.name == "nt"
            else f"lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages"
        )
        / "pip"
    ).is_dir():
        subprocess.run([str(PYTHON), "-I", "-m", "ensurepip", "--upgrade"], check=True)


def ready(cuda=False):
    # Metadata + module presence keep a warm launch offline, without loading Torch twice.
    return (
        subprocess.run(
            [str(PYTHON), "-I", str(ROOT / "tools/probe.py"), "cuda" if cuda else "default"],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode
        == 0
    )


def nvidia():
    tool = shutil.which("nvidia-smi")
    if not tool:
        return False
    try:
        return subprocess.run(
            [tool, "-L"], capture_output=True, timeout=5, check=True
        ).stdout.startswith(b"GPU ")
    except (subprocess.SubprocessError, OSError):
        return False


def pip_install(args, label="Python 依赖"):
    wheels = CACHE / "wheels"
    wheels.mkdir(exist_ok=True)
    offline = ROOT / "wheelhouse"
    local = ["--find-links", str(wheels)]
    if offline.is_dir():
        local.extend(["--find-links", str(offline)])
    install = [*PIP, "install", "--prefer-binary", *local, *args]
    if offline.is_dir():
        say(cli_text("先检查本地离线包。"))
        if not subprocess.run([*install, "--no-index"], check=False, cwd=ROOT).returncode:
            return True
    return try_sources(label, PYPI, lambda url: [*install, "--index-url", url])


def cuda_wheels():
    pins = [
        line
        for line in (ROOT / "backend/requirements-cuda.txt").read_text(encoding="utf8").splitlines()
        if line.startswith(("torch==", "torchvision=="))
    ]
    wheels = CACHE / "wheels"
    wheels.mkdir(exist_ok=True)
    command = [*PIP, "download", "--only-binary=:all:", "--no-deps", "--dest", str(wheels), *pins]
    if (ROOT / "wheelhouse").is_dir():
        command.extend(["--find-links", str(ROOT / "wheelhouse")])
    if (ROOT / "wheelhouse").is_dir() or any(wheels.glob("torch-*.whl")):
        if (
            subprocess.run(
                [*command, "--no-index", "--find-links", str(wheels)], check=False
            ).returncode
            == 0
        ):
            return pins
    if try_sources("PyTorch CUDA 12.6", CUDA, lambda url: [*command, "--index-url", url]):
        return pins
    return []


def has_encoder():
    path = shutil.which("ffmpeg")
    if path:
        try:
            output = subprocess.run(
                [path, "-hide_banner", "-encoders"], capture_output=True, timeout=5, check=True
            )
            if b"libx264" in output.stdout.split():
                return True
        except (OSError, subprocess.SubprocessError):
            pass
    return (
        subprocess.run(
            [
                str(PYTHON),
                "-I",
                "-c",
                "import importlib.util,sys;sys.exit(importlib.util.find_spec('imageio_ffmpeg') is None)",
            ],
            check=False,
        ).returncode
        == 0
    )


def ensure_python(*, cpu=False, cuda=False, once=False, setup=False):
    create_environment()
    if not ready(cuda):
        prefer_gpu = cuda or (not cpu and nvidia())

        def attempt():
            pins = cuda_wheels() if prefer_gpu else []
            if prefer_gpu and not pins:
                if cuda:
                    return False
                say(cli_text("CUDA 安装包暂时不可用，将尝试通用版本，保留 CPU 推理能力。"))
            if not pip_install(["-r", str(REQUIREMENTS), *pins]):
                if not pins or cuda:
                    return False
                say(cli_text("GPU 依赖无法补齐，继续尝试通用版本。"))
                if not pip_install(["-r", str(REQUIREMENTS)]):
                    return False
            return ready(cuda) and subprocess.run([*PIP, "check"], check=False).returncode == 0

        retry_until_ready(attempt, once)
    elif setup:
        subprocess.run([*PIP, "check"], check=True)
    if not has_encoder():
        if not pip_install(["imageio-ffmpeg>=0.5,<1"], "视频编码器"):
            say(cli_text("视频编码器尚未就绪，图片和相机功能可继续使用。下次启动自动重试。"))
    say(cli_text("使用项目环境 {0}", PYTHON))


def ensure_frontend(reinstall=False, once=False):
    folder = ROOT / "frontend"
    if not reinstall and (folder / "dist/index.html").exists():
        return
    if os.name == "nt":
        nvm = Path(os.getenv("LOCALAPPDATA", "")) / "nvm"
        versions = {}
        for node in nvm.glob("v*.*.*/node.exe"):
            try:
                versions[tuple(map(int, node.parent.name[1:].split(".")))] = node.parent
            except ValueError:
                continue
        if versions:
            os.environ["PATH"] = str(versions[max(versions)]) + os.pathsep + os.environ["PATH"]
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise SystemExit(cli_text("首次构建需要 Node.js 22.12+ 和 npm。安装后请重新运行启动器。"))

    # CLI flags affect only these subprocesses. Do not change global registry settings.
    def install():
        return try_sources(
            "前端依赖",
            NPM,
            lambda url: [
                npm,
                "ci",
                "--prefer-offline",
                "--no-audit",
                "--no-fund",
                "--fetch-retries=1",
                "--fetch-timeout=30000",
                "--replace-registry-host=always",
                "--registry=" + url,
                "--cache=" + str(CACHE / "npm"),
            ],
            cwd=folder,
        )

    if reinstall or not (folder / "node_modules/vue-tsc").exists():
        retry_until_ready(install, once)
    subprocess.run([npm, "run", "build"], cwd=folder, check=True)
