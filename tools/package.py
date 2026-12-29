"""Prepare a RoadLens-ALPR source tree or a verified Windows release from explicit inputs."""

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from roadlens import LICENSE, PRODUCT, REPOSITORY, VERSION
from roadlens.config import WEIGHTS
from roadlens.source import INVENTORY, source_paths

AGPL_HASH = "0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0"
FONT_HASH = "a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da"

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts"
NAME = PRODUCT
MANIFEST = "SHA256SUMS.txt"
FILES = (
    ".gitignore",
    ".gitattributes",
    "LICENSE",
    "NOTICE.md",
    INVENTORY,
    "docs/licenses/AGPL-3.0.txt",
    "docs/licenses/yolov5-mit.txt",
    "docs/licenses/noto-sans-sc.txt",
    "docs/licenses/inter.txt",
    "docs/licenses/ibm-plex-mono.txt",
    "docs/licenses/heroui-styles.txt",
    "docs/licenses/lucide.txt",
    "docs/licenses/tailwindcss.txt",
    "docs/licenses/vue.txt",
    "locales/en.json",
    "README.md",
    "README_EN.md",
    "pyproject.toml",
    "start.ps1",
    "setup.ps1",
    f"{NAME}.cmd",
    "RoadLens.cmd",
    "快捷启动.cmd",
    "恢复备份.cmd",
    "停止服务.cmd",
    "backend/app.py",
    "backend/requirements.txt",
    "backend/requirements-cuda.txt",
    "backend/fonts/NotoSansSC.ttf",
    "backend/model/yolo26s-plate-detect.pt",
    "backend/model/plate_rec_color.pth",
    "frontend/index.html",
    "frontend/package.json",
    "frontend/package-lock.json",
    "frontend/playwright.config.ts",
    "frontend/tsconfig.json",
    "frontend/vite.config.js",
    "frontend/.prettierrc.json",
    "frontend/.prettierignore",
    "frontend/public/mark.svg",
    "frontend/public/color-mode.js",
    "frontend/dist/color-mode.js",
    "frontend/dist/index.html",
    "frontend/dist/mark.svg",
    "material/test.mp4",
    "material/imgs/avenue.png",
    "material/imgs/0.jpg",
    "material/imgs/Quicker_20220930_181044.png",
    "material/imgs/double_yellow.jpg",
    "material/imgs/single_green.jpg",
    "material/imgs/moto.png",
)
PATTERNS = (
    "backend/roadlens/*.py",
    "backend/plate_recognition/*.py",
    "backend/tests/*.py",
    "frontend/src/**/*.vue",
    "frontend/src/**/*.ts",
    "frontend/src/**/*.css",
    "frontend/src/fonts/*.woff2",
    "frontend/tests/*.ts",
    "frontend/dist/assets/*.css",
    "frontend/dist/assets/*.js",
    "frontend/dist/assets/*.woff2",
    "frontend/dist/assets/*.ttf",
    "tools/*.py",
    "docs/*.md",
    "docs/licenses/*.txt",
    "rendering/*.png",
    "rendering/en/*.png",
)


def files(*, source=False, refreshing=False):
    def included(path):
        return not (source and path.startswith("frontend/dist/"))

    selected = {ROOT / file for file in FILES if included(file)}
    for pattern in filter(included, PATTERNS):
        matched = list(ROOT.glob(pattern))
        if not matched:
            raise SystemExit(f"Missing release files: {pattern}")
        selected.update(matched)
    for path in sorted(selected):
        if refreshing and path == ROOT / INVENTORY:
            yield INVENTORY
            continue
        if not path.is_file() or path.resolve() != path:
            raise SystemExit(f"Invalid or missing release input: {path}")
        yield path.relative_to(ROOT).as_posix()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def refresh_sources():
    """Record reviewed public paths only. The running service never evaluates globs."""
    target = ROOT / INVENTORY
    if target.resolve() != target:
        raise SystemExit("Refusing to update a linked inventory")
    names = sorted(files(source=True, refreshing=True))
    target.write_text("\n".join(names) + "\n", encoding="utf8", newline="\n")
    print(f"Review {len(names)} public paths in {INVENTORY} before sharing.")


def check_sources():
    try:
        approved = {name for name, _ in source_paths(ROOT)}
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Check {INVENTORY} and the source files: {exc}") from exc
    changes = approved.symmetric_difference(files(source=True))
    if changes:
        raise SystemExit(f"Review {min(changes)} and run --refresh-sources to update {INVENTORY}.")
    for name, expected in {
        "LICENSE": AGPL_HASH,
        "docs/licenses/AGPL-3.0.txt": AGPL_HASH,
        "backend/fonts/NotoSansSC.ttf": FONT_HASH,
        **{f"backend/model/{name}": expected for name, expected in WEIGHTS.items()},
    }.items():
        if digest(ROOT / name) != expected:
            raise SystemExit(f"Release input checksum mismatch: {name}")
    notice = (ROOT / "NOTICE.md").read_text(encoding="utf8")
    if LICENSE not in notice or REPOSITORY not in notice:
        raise SystemExit("Check project attribution and license in NOTICE.md.")


def check_metadata(*, source=False):
    """Catch an outdated launcher, UI or README before sharing a new release."""
    check_sources()
    ui = ROOT / "frontend"
    package = json.loads((ui / "package.json").read_text(encoding="utf8"))
    lock = json.loads((ui / "package-lock.json").read_text(encoding="utf8"))
    if package.get("repository", {}).get("url") != f"git+{REPOSITORY}.git":
        raise SystemExit("Unexpected project URL in frontend/package.json.")
    for record in (package, lock["packages"][""]):
        if record.get("license") != LICENSE:
            raise SystemExit("Frontend license metadata does not match the release.")
    for record in (package, lock, lock["packages"][""]):
        if (record["name"], record["version"]) != (NAME.lower(), VERSION):
            raise SystemExit(f"Frontend package metadata must match {NAME} {VERSION}.")
    for readme in ("README.md", "README_EN.md"):
        content = (ROOT / readme).read_text(encoding="utf8")
        if (
            not content.startswith(f"# {NAME}\n")
            or VERSION not in content
            or REPOSITORY not in content
            or LICENSE not in content
            or "](NOTICE.md)" not in content
            or f"{NAME}.cmd" not in content
        ):
            raise SystemExit(f"Check the product name, version and launcher in {readme}.")
    pages = ["index.html"] if source else ["index.html", "dist/index.html"]
    for page in pages:
        if f"<title>{NAME}</title>" not in (ui / page).read_text(encoding="utf8"):
            raise SystemExit(f"Unexpected UI title in frontend/{page}. Rebuild before packaging.")


def output_dir(path):
    if path.resolve() != path or not path.is_relative_to(ROOT):
        raise SystemExit(f"Output must be local to this project: {path}")
    path.mkdir(exist_ok=True)


def github_source():
    """Stage the same inputs as the release, excluding compiled assets and its manifest."""
    check_metadata(source=True)
    output_dir(OUT)
    parent = OUT / "github"
    output_dir(parent)
    target = parent / NAME
    if target.exists() or target.resolve() != target:
        raise SystemExit(f"Will not overwrite an existing source tree: {target}")
    with tempfile.TemporaryDirectory(dir=parent) as scratch:
        stage = Path(scratch) / NAME
        count = 0
        for name in files(source=True):
            dest = stage / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, dest)
            if digest(dest) != digest(ROOT / name):
                raise SystemExit(f"Changed during copy: {name}")
            count += 1
        stage.rename(target)
    print(f"Prepared {count} source files in {target}")


def verify_folder(folder):
    manifest = folder / MANIFEST
    if not manifest.is_file() or manifest.resolve() != manifest:
        raise SystemExit(f"Expected {MANIFEST} at the root of an extracted release.")
    seen = set()
    for line in manifest.read_text(encoding="utf8").splitlines():
        expected, _, name = line.partition("  ")
        target = folder / name
        if (
            not name
            or name in seen
            or not target.is_relative_to(folder)
            or target.resolve() != target
            or not target.is_file()
            or digest(target) != expected
        ):
            raise SystemExit(f"Integrity check failed: {name or MANIFEST}")
        seen.add(name)
    missing = set(FILES) - seen
    if missing:
        raise SystemExit(f"Incomplete {MANIFEST}: {min(missing)}")
    print("Verified", len(seen), "release files in", folder)


def build(extract=False):
    check_metadata()
    output_dir(OUT)
    archive_path = OUT / (NAME + ".zip")
    if extract and (OUT / NAME).exists():
        raise SystemExit(f"Already exists: {OUT / NAME}. Will not overwrite an unpacked project.")
    manifest = {name: digest(ROOT / name) for name in files()}
    index = "".join(f"{sha}  {name}\n" for name, sha in manifest.items())
    with tempfile.TemporaryDirectory(dir=OUT) as scratch:
        temp = Path(scratch) / "release.zip"
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
            for name in manifest:
                z.write(ROOT / name, NAME + "/" + name)
            z.writestr(NAME + "/" + MANIFEST, index.encode("utf8"))
        with zipfile.ZipFile(temp) as z:
            if z.testzip() or len(z.infolist()) != len(manifest) + 1:
                raise SystemExit("Corrupt release archive")
            for name, expected in manifest.items():
                with z.open(NAME + "/" + name) as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                        raise SystemExit(f"Changed during build: {name}")
            if extract:
                z.extractall(OUT)
                verify_folder(OUT / NAME)
        os.replace(temp, archive_path)
    sha = digest(archive_path)
    (OUT / (NAME + ".zip.sha256")).write_text(sha + "  " + archive_path.name + "\n", encoding="utf8")
    print(archive_path, archive_path.stat().st_size, "bytes")
    print("SHA256", sha)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument(
        "--extract", action="store_true", help="Also create a fresh copy under artifacts"
    )
    options.add_argument(
        "--verify", action="store_true", help="Check an unpacked release against SHA256SUMS"
    )
    options.add_argument(
        "--github",
        action="store_true",
        help="Copy a clean source tree to artifacts/github, without Git history or compiled UI",
    )
    options.add_argument(
        "--refresh-sources",
        action="store_true",
        help="Regenerate the public source inventory after reviewing additions and removals",
    )
    args = parser.parse_args()
    if args.refresh_sources:
        refresh_sources()
    elif args.github:
        github_source()
    elif args.verify:
        verify_folder(ROOT)
    else:
        build(args.extract)
