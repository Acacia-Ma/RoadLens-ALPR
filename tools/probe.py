"""Run only inside the target virtual environment."""

import sys
from importlib import metadata, util
from pathlib import Path


def main():
    try:
        from packaging.requirements import Requirement

        root = Path(__file__).resolve().parents[1]
        files = ["requirements.txt"]
        if sys.argv[1] == "cuda":
            files.append("requirements-cuda.txt")
        pending = []
        for name in files:
            for line in (root / "backend" / name).read_text(encoding="utf8").splitlines():
                if line and not line.startswith(("-", "#")):
                    pending.append(Requirement(line))
        # Follow runtime dependencies as well, so a partially installed environment
        # (e.g. one missing a Flask or Torch dependency) can repair itself.
        checked = set()
        while pending:
            dep = pending.pop()
            if dep.marker and not dep.marker.evaluate({"extra": ""}):
                continue
            dist = metadata.distribution(dep.name)
            if not dep.specifier.contains(dist.version):
                return 1
            key = dist.name.casefold()
            if key not in checked:
                checked.add(key)
                pending.extend(Requirement(spec) for spec in dist.requires or ())
        required = (
            "torch",
            "torchvision",
            "flask",
            "waitress",
            "ultralytics",
            "numpy",
            "cv2",
            "PIL",
            "yaml",
            "scipy",
            "requests",
        )
        if any(util.find_spec(name) is None for name in required):
            return 1
    except (ImportError, metadata.PackageNotFoundError, OSError, ValueError):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
