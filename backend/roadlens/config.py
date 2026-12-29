import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend" / "dist"
FONTS = ROOT / "backend" / "fonts"
MODELS = ROOT / "backend" / "model"
MAX_IMAGE = 25 * 1024**2
MAX_VIDEO = 512 * 1024**2
IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEO_TYPES = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}
WEIGHTS = {
    "yolo26s-plate-detect.pt": "edb14a054b36d3edc6dfc06f4a9f7fe78912b28504bfb5dd261576886c3aeb0f",
    "plate_rec_color.pth": "786833c12c05aaaabf62db4e1acc94a83f72891c79ad22c1809389b26d802187",
}


@dataclass(frozen=True)
class Example:
    title: str
    filename: str
    synthetic: bool = False

    @property
    def path(self):
        return ROOT / "material" / self.filename

    @property
    def kind(self):
        return "video" if self.path.suffix in VIDEO_TYPES else "image"


EXAMPLES = {
    "avenue": Example("城市快速路", "imgs/avenue.png", True),
    "clip": Example("道路行车", "test.mp4"),
    "van": Example("双层黄牌", "imgs/double_yellow.jpg"),
    "crossing": Example("街角停车场", "imgs/Quicker_20220930_181044.png"),
    "electric": Example("新能源车", "imgs/single_green.jpg"),
    "street": Example("沿街停车", "imgs/0.jpg"),
    "bike": Example("摩托车", "imgs/moto.png"),
}


def data_root():
    return Path(os.getenv("ROADLENS_DATA", ROOT / "var")).resolve()


class InvalidInput(ValueError):
    """A safe, actionable message for the UI."""


class StaleRecord(Exception):
    """A user action raced a state transition."""


class Interrupted(Exception):
    """The user cancelled the current task or the worker is shutting down."""
