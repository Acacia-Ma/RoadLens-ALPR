"""The public source tree and the prebuilt Windows archive share one release identity."""

import io
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from roadlens import LICENSE, PRODUCT, REPOSITORY, VERSION, source
from roadlens.api import create_app
from roadlens.config import ROOT, WEIGHTS
from roadlens.exports import font

from tools import package


class PackagingTest(unittest.TestCase):
    def test_public_source_matches_the_product_and_includes_both_languages(self):
        package.check_metadata(source=True)
        self.assertEqual(PRODUCT, "RoadLens-ALPR")
        files = set(package.files(source=True))
        self.assertIn(f"{PRODUCT}.cmd", files)
        self.assertIn("RoadLens.cmd", files)
        self.assertIn("LICENSE", files)
        self.assertIn("rendering/workbench.png", files)
        self.assertIn("rendering/en/workbench.png", files)
        self.assertFalse(any(f.startswith("frontend/dist/") for f in files))
        self.assertNotIn(package.MANIFEST, files)
        for f in files:
            self.assertFalse(
                set(Path(f).parts)
                & {".git", ".venv", ".roadlens-cache", "artifacts", "node_modules", "var"},
                f,
            )

    def test_bundled_models_and_local_fonts_are_ready_for_distribution(self):
        approved = dict(source.source_paths())
        self.assertEqual(set(approved), set(package.files(source=True)))
        self.assertEqual(
            {n for n in approved if n.startswith("backend/model/")},
            {f"backend/model/{n}" for n in WEIGHTS},
        )
        for name, expected in WEIGHTS.items():
            self.assertEqual(package.digest(approved[f"backend/model/{name}"]), expected)
        self.assertNotIn("backend/fonts/platech.ttf", approved)
        self.assertIn("backend/fonts/NotoSansSC.ttf", approved)
        css = approved["frontend/src/fonts/fonts.css"].read_text("utf8")
        webfonts = [path for path in approved.values() if path.suffix == ".woff2"]
        self.assertEqual(len(webfonts), 9)
        for path in webfonts:
            self.assertIn(path.name, css)
            self.assertEqual(path.read_bytes()[:4], b"wOF2")
        for family in ("inter", "ibm-plex-mono", "noto-sans-sc"):
            notice = approved[f"docs/licenses/{family}.txt"].read_text("utf8")
            self.assertIn("SIL OPEN FONT LICENSE", notice.upper())
        face = font(24)
        glyphs = {bytes(face.getmask(c)) for c in "沪京粤川藏未识别"}
        self.assertEqual(len(glyphs), 8)

    def test_source_offer_serves_the_installed_version_and_ignores_other_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(tmp, start=False)
            client = app.test_client()
            for route, file in (("license", "LICENSE"), ("notices", "NOTICE.md")):
                with client.get(f"/api/{route}") as response:
                    self.assertEqual(response.mimetype, "text/plain")
                    self.assertEqual(response.data, (ROOT / file).read_bytes())
            notice = (ROOT / "NOTICE.md").read_text("utf8")
            self.assertIn(LICENSE, notice)
            self.assertIn(REPOSITORY, notice)
            self.assertEqual(
                client.get("/api/source", headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403
            )
            # No disk archive or real model copies are needed for the transport test.
            example = Path(tmp) / "sample.bin"
            example.write_bytes(b"test" * 150000)
            selected = [("LICENSE", ROOT / "LICENSE"), ("sample.bin", example)]
            with (
                patch("roadlens.api.source_paths", return_value=selected),
                client.get("/api/source") as response,
            ):
                self.assertEqual(response.mimetype, "application/zip")
                self.assertIn(
                    f"{PRODUCT}-{VERSION}-source.zip", response.headers["Content-Disposition"]
                )
                with zipfile.ZipFile(io.BytesIO(response.data)) as archive:
                    self.assertEqual(archive.namelist(), [f"{PRODUCT}/{n}" for n, _ in selected])
                    for name, local in selected:
                        self.assertEqual(archive.read(f"{PRODUCT}/{name}"), local.read_bytes())
            with patch("roadlens.api.source_paths", side_effect=ValueError("internal path")):
                unavailable = client.get("/api/source", headers={"X-RoadLens-Language": "en"})
                self.assertEqual(unavailable.status_code, 503)
                self.assertIn("missing", unavailable.json["error"])
                self.assertNotIn("internal path", unavailable.json["error"])

    def test_public_inventory_rejects_unlisted_private_and_ambiguous_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for name in (
                *source.REQUIRED,
                "extra.py",
                "var/test.py",
                ".env.local",
                "unlisted.py",
                "backups/export.jpg",
                "docs/config.key",
                "tasks.sqlite3",
                "report.zip",
            ):
                path = root / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_text("data", encoding="utf8")
            inventory = root / source.INVENTORY
            names = sorted(source.REQUIRED)
            inventory.write_text("\n".join(names), encoding="utf8")
            self.assertEqual([n for n, _ in source.source_paths(root)], names)
            for invalid in (
                "LICENSE",
                "../extra.py",
                root.as_posix() + "/extra.py",
                "var/test.py",
                ".env.local",
                "backups/export.jpg",
                "docs/config.key",
                "tasks.sqlite3",
                "report.zip",
                "missing",
            ):
                with self.subTest(invalid=invalid):
                    inventory.write_text("\n".join([*names, invalid]), encoding="utf8")
                    with self.assertRaises(ValueError):
                        source.source_paths(root)

    def fixture(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        out = root / "artifacts"
        for name in ("README.md", "frontend/dist/index.html", "var/private.db"):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name, encoding="utf8")
        self.enterContext(
            patch.multiple(
                package,
                ROOT=root,
                OUT=out,
                FILES=("README.md", "frontend/dist/index.html"),
                PATTERNS=(),
            )
        )
        self.enterContext(patch.object(package, "check_metadata"))
        self.enterContext(redirect_stdout(io.StringIO()))
        return out

    def test_github_export_excludes_runtime_files_and_protects_existing_edits(self):
        out = self.fixture()
        package.github_source()
        tree = out / "github" / PRODUCT
        self.assertEqual([f.name for f in tree.iterdir()], ["README.md"])
        readme = tree / "README.md"
        readme.write_text("local edit", encoding="utf8")
        with self.assertRaises(SystemExit):
            package.github_source()
        self.assertEqual(readme.read_text(encoding="utf8"), "local edit")

    def test_release_layout_checksum_and_file_verification(self):
        out = self.fixture()
        package.build(extract=True)
        path = out / f"{PRODUCT}.zip"
        checksum = (out / f"{PRODUCT}.zip.sha256").read_text("utf8")
        self.assertEqual(checksum.strip(), f"{package.digest(path)}  {path.name}")
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(
                set(archive.namelist()),
                {f"{PRODUCT}/{f}" for f in (*package.FILES, package.MANIFEST)},
            )
        release = out / PRODUCT
        with self.assertRaises(SystemExit):
            package.build(extract=True)
        manifest = release / package.MANIFEST
        original = manifest.read_text("utf8")
        for broken in ("", original.splitlines()[0], original + original):
            with self.subTest(broken=broken):
                manifest.write_text(broken, encoding="utf8")
                with self.assertRaises(SystemExit):
                    package.verify_folder(release)
        manifest.write_text(original, encoding="utf8")
        (release / "README.md").write_text("changed", encoding="utf8")
        with self.assertRaisesRegex(SystemExit, "README.md"):
            package.verify_folder(release)
