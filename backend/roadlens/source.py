"""Offer the installed source without publishing a directory tree or writing a release ZIP."""

import io
import zipfile
from pathlib import Path

from . import PRODUCT
from .config import ROOT

INVENTORY = "tools/source-files.txt"
REQUIRED = {INVENTORY, "LICENSE", "NOTICE.md", "backend/app.py", "frontend/package.json"}
PRIVATE = {
    ".git",
    ".venv",
    ".roadlens-cache",
    ".legacy-v5",
    "artifacts",
    "backups",
    "dist",
    "env",
    "exports",
    "instance",
    "node_modules",
    "test-results",
    "var",
    "var-restored",
    "venv",
    "wheelhouse",
}
PRIVATE_EXTENSIONS = {".bak", ".csv", ".db", ".key", ".log", ".pem", ".sqlite", ".sqlite3", ".zip"}


def source_paths(root=ROOT):
    """Only the maintainer-reviewed release list can name files. Never walk the workspace."""
    manifest = root / INVENTORY
    if manifest.resolve() != manifest or not manifest.is_file():
        raise ValueError("Invalid source inventory")
    names = manifest.read_text(encoding="utf-8").splitlines()
    if not REQUIRED.issubset(names) or len(set(names)) != len(names):
        raise ValueError("Incomplete source inventory")
    paths = []
    for name in names:
        relative = Path(name)
        path = root / relative
        if (
            not name
            or name != relative.as_posix()
            or ":" in name
            or "\\" in name
            or relative.is_absolute()
            or relative.suffix.casefold() in PRIVATE_EXTENSIONS
            or ".." in relative.parts
            or any(p.casefold() in PRIVATE or p.lower().startswith(".env") for p in relative.parts)
            or not path.is_relative_to(root)
            or path.resolve() != path
            or not path.is_file()
        ):
            raise ValueError("Invalid source file")
        paths.append((name, path))
    return paths


class _Output(io.RawIOBase):
    """A non-seekable ZIP sink. Retain at most one chunk plus the ZIP directory."""

    def __init__(self):
        self.data = bytearray()

    def write(self, data):
        self.data.extend(data)
        return len(data)

    def take(self):
        block = bytes(self.data)
        self.data.clear()
        return block


def source_zip(paths):
    # The models and media dominate the size. Store them without recompressing during inference.
    target = _Output()
    with zipfile.ZipFile(target, "w") as archive:
        for name, path in paths:
            with path.open("rb") as src, archive.open(f"{PRODUCT}/{name}", "w") as dest:
                while chunk := src.read(256 * 1024):
                    dest.write(chunk)
                    if len(target.data) >= 256 * 1024:
                        yield target.take()
    yield target.take()
