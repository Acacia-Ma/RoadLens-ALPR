"""Installer regression tests. All installer subprocesses here are mocked."""

import importlib.util
import io
import json
import os
import socket
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import MagicMock, patch

spec = importlib.util.spec_from_file_location(
    "bootstrap", Path(__file__).resolve().parents[2] / "tools/bootstrap.py"
)
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)
launch_spec = importlib.util.spec_from_file_location("launch", bootstrap.ROOT / "tools/launch.py")
launch = importlib.util.module_from_spec(launch_spec)
with patch.dict("sys.modules", bootstrap=bootstrap):
    launch_spec.loader.exec_module(launch)


@patch.object(bootstrap, "say")
class LaunchTest(unittest.TestCase):
    def test_no_download_on_a_healthy_warm_start(self, _):
        with (
            patch.object(bootstrap, "create_environment"),
            patch.object(bootstrap, "ready", return_value=True),
            patch.object(bootstrap, "has_encoder", return_value=True),
            patch.object(bootstrap, "pip_install") as pip,
        ):
            bootstrap.ensure_python()
            pip.assert_not_called()

    def test_source_failover_applies_to_all_registries(self, _):
        for sources in (bootstrap.PYPI, bootstrap.CUDA, bootstrap.NPM):
            with (
                self.subTest(sources=sources),
                patch.object(
                    bootstrap.subprocess,
                    "run",
                    side_effect=[CompletedProcess([], 1), CompletedProcess([], 0)],
                ) as run,
            ):
                self.assertTrue(bootstrap.try_sources("test", sources, lambda url: ["fetch", url]))
                self.assertEqual([c.args[0][1] for c in run.call_args_list], list(sources[:2]))

    def test_automatic_retry_after_all_mirrors_fail(self, _):
        step = MagicMock(side_effect=[False, False, True])
        with patch.object(bootstrap.time, "sleep") as sleep:
            bootstrap.retry_until_ready(step, False)
            self.assertEqual([call.args[0] for call in sleep.call_args_list], [12, 24])
            self.assertEqual(step.call_count, 3)
        with self.assertRaises(SystemExit):
            bootstrap.retry_until_ready(lambda: False, True)

    def test_missing_environment_uses_project_only(self, _):
        with (
            patch.object(bootstrap, "local_python", side_effect=[False, True]),
            patch.object(bootstrap.subprocess, "run") as run,
        ):
            bootstrap.create_environment()
            args = run.call_args_list[0].args[0]
            self.assertIn("venv", args)
            self.assertEqual(Path(args[-1]), bootstrap.ROOT / ".venv")
            self.assertTrue(bootstrap.PYTHON.is_relative_to(bootstrap.ROOT / ".venv"))
            self.assertNotIn("--system-site-packages", args)

    def test_automatic_cuda_fallback_keeps_installing(self, _):
        with (
            patch.object(bootstrap, "create_environment"),
            patch.object(bootstrap, "ready", side_effect=[False, True]),
            patch.object(bootstrap, "nvidia", return_value=True),
            patch.object(bootstrap, "cuda_wheels", return_value=[]),
            patch.object(bootstrap, "pip_install", return_value=True) as pip,
            patch.object(bootstrap, "has_encoder", return_value=True),
            patch.object(bootstrap.subprocess, "run", return_value=CompletedProcess([], 0)),
        ):
            bootstrap.ensure_python(once=True)
            pip.assert_called_once_with(["-r", str(bootstrap.REQUIREMENTS)])


class WorkspaceTest(unittest.TestCase):
    def test_identity_must_match_a_live_local_workspace(self):
        from app import workspace_lock

        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(launch.http.client, "HTTPConnection") as connect,
        ):
            root = Path(folder).resolve()
            record = dict(id="a" * 32, port=5233, root=str(root))
            system = dict(product="RoadLens-ALPR", serviceId="b" * 32, engine=dict(requested="cpu"))
            response = connect.return_value.getresponse.return_value
            response.status = 200
            with workspace_lock(root) as marker:
                marker.truncate(1)
                marker.seek(1)
                marker.write(json.dumps(record).encode())
                marker.flush()
                response.read.return_value = json.dumps(system).encode()
                self.assertIsNone(launch.running_service(root))
                system["serviceId"] = record["id"]
                response.read.return_value = json.dumps(system).encode()
                self.assertEqual(launch.running_service(root), (5233, "cpu"))
                connect.assert_called_with("127.0.0.1", 5233, timeout=2)
                system["product"] = "unrelated"
                response.read.return_value = json.dumps(system).encode()
                self.assertIsNone(launch.running_service(root))
                system["product"] = "YOLOv26-Car-Detection-System"
                response.read.return_value = json.dumps(system).encode()
                with self.assertRaises(SystemExit):
                    launch.running_service(root)
                self.assertEqual(launch.identify(root, stopping=True), (record, "cpu"))
                with self.assertRaises(SystemExit):
                    with workspace_lock(root):
                        self.fail("Another process must not own the same workspace")
            self.assertIsNone(launch.running_service(root))

    def test_partial_corrupt_or_copied_markers_do_not_probe_another_workspace(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(launch.http.client, "HTTPConnection") as connect,
        ):
            root = Path(folder).resolve()
            self.assertIsNone(launch.running_service(root))
            for payload in (
                b"{",
                b"null",
                b"[]",
                b"{}",
                b'{"id":"x","port":null}',
                json.dumps(dict(id="a" * 32, port=5026, root=str(root.parent))).encode(),
            ):
                (root / "server.lock").write_bytes(b"\0" + payload)
                self.assertIsNone(launch.running_service(root))
            connect.assert_not_called()

    def test_auto_fallback_only_when_port_not_explicit(self):
        from app import local_listener

        with socket.create_server(("127.0.0.1", 0)) as occupied:
            port = occupied.getsockname()[1]
            with self.assertRaises(SystemExit):
                local_listener(port, False)
            with local_listener(port, True) as acquired:
                self.assertEqual(acquired.getsockname()[0], "127.0.0.1")
                self.assertNotEqual(acquired.getsockname()[1], port)


class LauncherLanguageTests(unittest.TestCase):
    @patch.dict(os.environ, ROADLENS_LANG="")
    def test_help_is_localized_before_any_setup_or_launch(self):
        for language, name, args in (
            ("zh", "本机车牌识别工作台", ["-Lang", "zh", "-h"]),
            ("en", "Local plate recognition workspace", ["-Help", "-Lang", "EN"]),
            ("en", "Local plate recognition workspace", ["--lang=en", "--help"]),
        ):
            with (
                self.subTest(args=args),
                patch("sys.argv", ["launch.py", "-Open", *args]),
                patch.object(launch, "installer_lock") as lock,
                patch.object(launch, "ensure_python") as install,
                patch.object(launch, "running_service") as service,
                patch.object(launch.webbrowser, "open") as browser,
                patch("sys.stdout", new_callable=io.StringIO) as output,
            ):
                launch.main()
                self.assertEqual(os.environ["ROADLENS_LANG"], language)
                text = output.getvalue()
                self.assertIn(name, text)
                self.assertIn("RoadLens-ALPR", text)
                self.assertIn("RoadLens-ALPR.cmd", text)
                self.assertRegex(text, r"-Build +.*Node\.js")
                self.assertRegex(text, r"-Stop +.*(空闲|idle)")
                self.assertIn("使用示例" if language == "zh" else "Examples", text)
                for option in ("-Lang", "-DataDir", "-Once", "-Restore", "-Check", "-Stop"):
                    self.assertIn(option, output.getvalue())
                for step in (lock, install, service, browser):
                    step.assert_not_called()

    @patch.dict(os.environ, ROADLENS_LANG="en")
    def test_mirrors_and_retries_use_english_before_installation(self):
        sources = ["https://one.example", "https://two.example"]
        with (
            patch.object(bootstrap, "say") as say,
            patch.object(
                bootstrap.subprocess,
                "run",
                side_effect=[CompletedProcess([], 1), CompletedProcess([], 0)],
            ),
        ):
            self.assertTrue(bootstrap.try_sources("Python 依赖", sources, lambda _: []))
            self.assertIn("Python packages", say.call_args_list[0].args[0])
            self.assertIn("next mirror", say.call_args_list[1].args[0])
        with self.assertRaisesRegex(SystemExit, "All sources failed"):
            bootstrap.retry_until_ready(lambda: False, True)

    @patch.dict(os.environ, ROADLENS_LANG="")
    def test_only_explicit_launch_language_overrides_the_browser(self):
        from roadlens.i18n import console_language

        with patch("locale.getlocale", return_value=("English_United States", "1252")):
            self.assertEqual(console_language(), "en")
            self.assertEqual(launch.launch_url(5026), "http://127.0.0.1:5026/")
        for language in ("en", "zh"):
            with (
                patch("sys.argv", ["launch.py", "-Open", "-Lang", language]),
                patch.object(launch, "installer_lock"),
                patch.object(launch, "ensure_python"),
                patch.object(launch, "ensure_frontend"),
                patch.object(launch, "running_service", return_value=(5100, "cpu")),
                patch.object(launch.webbrowser, "open") as opened,
                patch("builtins.print"),
            ):
                launch.main()
                self.assertEqual(os.environ["ROADLENS_LANG"], language)
                opened.assert_called_once_with(f"http://127.0.0.1:5100/?lang={language}")


@patch.dict(os.environ, ROADLENS_LANG="zh")
class LocalStopTests(unittest.TestCase):
    def test_stop_never_targets_another_workspace_or_an_unavailable_port(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(launch.http.client, "HTTPConnection") as connect,
        ):
            root = Path(directory).resolve()
            record = dict(id="a" * 32, root=str(root), port=5050, localStop=True)
            for value in (dict(record, root=str(root.parent)), dict(record, id="x" * 32)):
                (root / "server.lock").write_bytes(b"\0" + json.dumps(value).encode())
                with self.assertRaisesRegex(SystemExit, "服务身份"):
                    launch.stop_service(root)
            connect.assert_not_called()
            (root / "server.lock").write_bytes(b"\0" + json.dumps(record).encode())
            res = connect.return_value.getresponse.return_value
            res.status = 200
            res.read.return_value = json.dumps(
                dict(product="RoadLens-ALPR", serviceId="b" * 32)
            ).encode()
            with self.assertRaisesRegex(SystemExit, "服务身份"):
                launch.stop_service(root)
            res.read.return_value = json.dumps(
                dict(product="RoadLens-ALPR", serviceId=record["id"])
            ).encode()
            with self.assertRaisesRegex(SystemExit, "端口"):
                launch.stop_service(root, port=5010)
            self.assertFalse(list(root.glob(".stop-*")))

    def test_stop_rejects_work_or_undownloaded_files_and_leaves_no_signal(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(launch.http.client, "HTTPConnection") as connect,
        ):
            root = Path(directory).resolve()
            record = dict(id="c" * 32, root=str(root), port=5432, localStop=True)
            system = dict(product="RoadLens-ALPR", serviceId=record["id"])
            response = connect.return_value.getresponse.return_value
            response.status = 200
            signal = root / (".stop-" + record["id"] + ".request")
            marker = root / "server.lock"
            marker.write_bytes(b"\0" + json.dumps(record).encode())
            for active, bundle in [
                ([{"id": "foo"}], None),
                ([], {"state": "done"}),
                ([], {"state": "running"}),
            ]:
                response.read.side_effect = [
                    json.dumps(system).encode(),
                    json.dumps(dict(active=active, bundle=bundle)).encode(),
                ]
                with self.assertRaises(SystemExit):
                    launch.stop_service(root)
                self.assertFalse(signal.exists())

            def respond(_):
                from app import requested

                self.assertTrue(requested(signal))
                marker.write_bytes(b"\0")

            response.read.side_effect = [json.dumps(system).encode(), b'{"active":[],"bundle":null}']
            with patch.object(launch.time, "sleep", side_effect=respond), patch("builtins.print"):
                launch.stop_service(root)
            self.assertFalse(signal.exists())

    def test_stop_only_on_idle_queue_and_expired_requests_are_ignored(self):
        from app import can_stop, requested

        queue = MagicMock()
        queue.inbox.info = {"checking": False}
        queue.bundles.busy = set()
        queue.bundles.current = None
        queue.catalog.pulse.return_value = {"active": []}
        for field in ("request", "requests", "total_outbufs_len"):
            channel = type("Channel", (), {field: 1})()
            self.assertFalse(can_stop(queue, {3: channel}))
        queue.bundles.busy.add("active")
        self.assertFalse(can_stop(queue, {}))
        queue.bundles.busy.clear()
        queue.inbox.info["checking"] = True
        self.assertFalse(can_stop(queue, {}))
        queue.inbox.info["checking"] = False
        queue.catalog.pulse.return_value = {"active": [{"id": "active"}]}
        self.assertFalse(can_stop(queue, {}))
        queue.catalog.pulse.return_value = {"active": []}
        queue.stopping.set.assert_not_called()
        self.assertTrue(can_stop(queue, {}))
        queue.stopping.set.assert_called_once()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.request"
            for token in ("", "0", "nan", "inf", "garbage", "9" * 33):
                path.write_text(token)
                self.assertFalse(requested(path))
