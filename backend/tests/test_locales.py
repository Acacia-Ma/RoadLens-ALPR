"""Hold the browser, launcher and report translations to the same contract."""

import ast
import hashlib
import json
import re
import unittest

from roadlens.config import EXAMPLES, ROOT
from roadlens.i18n import english, error_text

PLACEHOLDER = re.compile(r"\{(\d+)(?::[^{}|]*\|[^{}|]*)?\}")
HAN = re.compile(r"[\u3400-\u9fff]")


class LocaleTest(unittest.TestCase):
    def test_readmes_and_gallery_use_matching_localized_screenshots(self):
        gallery = (ROOT / "docs/screenshots.md").read_text("utf-8")
        screenshots = ROOT / "rendering"
        names = {image.name for image in screenshots.glob("*.png")}
        self.assertTrue(names)
        self.assertEqual(names, {image.name for image in (screenshots / "en").glob("*.png")})
        embeds = []
        digests = set()
        for readme, prefix in (("README.md", "rendering/"), ("README_EN.md", "rendering/en/")):
            body = (ROOT / readme).read_text("utf-8")
            links = re.findall(r"!\[[^\]\n]+\]\(([^)\n]+\.png)\)", body)
            self.assertIn(f'srcset="{prefix}workbench-dark.png"', body)
            self.assertIn(f'src="{prefix}workbench.png"', body)
            links = re.findall(r'<img\s+[^>]*src="([^"]+\.png)"', body) + links
            self.assertTrue(links, readme)
            self.assertTrue(set(links) <= {prefix + name for name in names}, readme)
            embeds.append([link.removeprefix(prefix) for link in links])
            for name in names:
                path = prefix + name
                self.assertIn(f"](../{path})", gallery)
                picture = (ROOT / path).read_bytes()
                self.assertTrue(picture.startswith(b"\x89PNG\r\n\x1a\n"), path)
                digest = hashlib.sha256(picture).digest()
                self.assertNotIn(digest, digests, f"Duplicate capture: {path}")
                digests.add(digest)
        self.assertEqual(embeds[0], embeds[1])

    def test_catalog_is_unambiguous_and_preserves_arguments(self):
        pairs = json.loads((ROOT / "locales/en.json").read_text("utf-8"), object_pairs_hook=list)
        self.assertEqual(len(pairs), len(english()), "Duplicate translation keys")
        for source, target in pairs:
            with self.subTest(source=source):
                self.assertTrue(target.strip())
                self.assertEqual(set(PLACEHOLDER.findall(source)), set(PLACEHOLDER.findall(target)))
                self.assertNotRegex(PLACEHOLDER.sub("", target), r"[{}]")

    def test_literal_interface_labels_and_examples_have_translations(self):
        messages = english()
        for sample in EXAMPLES.values():
            self.assertIn(sample.title, messages)
        for file in (ROOT / "frontend/src").rglob("*"):
            if file.suffix not in {".ts", ".vue"}:
                continue
            # tr() also appears inside Vue expressions. Check string literals,
            # leaving enum values and user-supplied arguments to integration tests.
            for _, label in re.findall(r"\btr\(\s*(['\"])([^'\"]*)\1", file.read_text("utf-8")):
                if HAN.search(label):
                    self.assertIn(label, messages, str(file.relative_to(ROOT)))

    def test_service_and_installer_messages_have_translations(self):
        files = [
            ROOT / "backend/app.py",
            *(ROOT / "backend/roadlens").glob("*.py"),
            *(ROOT / "tools").glob("*.py"),
        ]
        for file in files:
            for call in ast.walk(ast.parse(file.read_text("utf-8"))):
                if (
                    not isinstance(call, ast.Call)
                    or not isinstance(call.func, ast.Name)
                    or not call.args
                ):
                    continue
                if call.func.id not in {
                    "cli_text",
                    "tr",
                    "translate",
                    "InvalidInput",
                    "StaleRecord",
                    "failure",
                }:
                    continue
                key = call.args[0]
                if (
                    isinstance(key, ast.Constant)
                    and isinstance(key.value, str)
                    and HAN.search(key.value)
                ):
                    self.assertIn(key.value, english(), f"{file.name}:{key.lineno}")

    def test_dynamic_errors_keep_arbitrary_filenames_and_data(self):
        filename = "入口 {0} <test> 待复核.png"
        original = "请先完成复核，并至少保留一个车牌：" + filename
        self.assertEqual(error_text(original, "zh"), original)
        translated = error_text(original, "en")
        self.assertIn(filename, translated)
        self.assertNotIn("请先完成复核", translated)
        self.assertEqual(error_text(filename, "en"), filename)
