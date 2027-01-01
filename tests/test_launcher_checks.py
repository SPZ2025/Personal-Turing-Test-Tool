"""Offline checks use synthetic weights and never open a browser or change the clipboard."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import socket
import sys
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from test_pipeline import TemporaryDirectory
import start_workbench as launcher


class LauncherChecks(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.model = Path(tmp.name) / "private-model-folder"
        self.model.mkdir()
        for name in ("tokenizer.json", "config.json", "model.safetensors"):
            (self.model / name).write_bytes(b"{}")
        self.settings = {"python": "private-user", "model": str(self.model),
                         "session": "secret-session", "key": "secret-key"}
        self.start_patch(patch.object(launcher, "load_settings", return_value=self.settings))
        # CI installs only the small core dependencies.
        self.find_spec = self.start_patch(patch.object(launcher, "find_spec", return_value=object()))

    def start_patch(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_check_cli_does_not_start_and_copies_only_when_requested(self):
        with patch.object(launcher, "launch") as launch, patch.object(launcher, "copy_report") as copy:
            args = ["--check", "--model-path", str(self.model), "--port", "0"]
            output = StringIO()
            with redirect_stdout(output):
                self.assertEqual(launcher.main(args), 0)
            self.assertEqual(output.getvalue().count("[OK]"), 3)
            copy.assert_not_called()
            with redirect_stdout(StringIO()):
                self.assertEqual(launcher.main(args + ["--copy"]), 0)
            copy.assert_called_once_with(output.getvalue().strip())
            launch.assert_not_called()

    def test_combined_issues_keep_private_values_out_of_report(self):
        self.find_spec.side_effect = lambda name: None if name == "markdown_it" else object()
        (self.model / "model.safetensors").write_bytes(b"")
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            output = StringIO()
            with redirect_stdout(output):
                code = launcher.main(["--check", "--model-path", str(self.model),
                                      "--port", str(server.getsockname()[1])])
        self.assertEqual(code, 1)
        report = output.getvalue()
        self.assertEqual(report.count("[!]"), 3)
        for text in ("markdown-it-py", "model.safetensors", "端口已占用", "--port 0"):
            self.assertIn(text, report)
        for private in (*self.settings.values(), self.model.name):
            self.assertNotIn(private, report)

    def test_sharded_weights_require_all_parts(self):
        (self.model / "model.safetensors").unlink()
        index = self.model / "model.safetensors.index.json"
        index.write_text("{", encoding="utf-8")
        self.assertFalse(launcher.valid_model(self.model))
        index.write_text(json.dumps({"weight_map": {"a": "part1", "b": "part2"}}), encoding="utf-8")
        (self.model / "part1").write_bytes(b"data")
        self.assertFalse(launcher.valid_model(self.model))
        (self.model / "part2").write_bytes(b"data")
        self.assertTrue(launcher.valid_model(self.model))
        index.write_text(json.dumps({"weight_map": {"a": str(self.model / "part1")}}), encoding="utf-8")
        self.assertFalse(launcher.valid_model(self.model))

    def test_manual_selection_can_recover_from_incomplete_model(self):
        other = self.model.parent / "private-incomplete-model"
        other.mkdir()
        (other / "tokenizer.json").write_bytes(b"{}")
        with patch.object(launcher, "configured_model", return_value=None), \
                patch.object(launcher, "alert") as alert, \
                patch.object(launcher.subprocess, "check_output", side_effect=[
                    str(other).encode(), str(self.model).encode()]):
            self.assertEqual(launcher.choose_model({}), self.model)
            alert.assert_called_once()
            self.assertIn("config.json", alert.call_args.args[0])
            self.assertNotIn(other.name, str(alert.call_args))

    def test_out_of_range_port_does_not_start(self):
        with patch.object(launcher, "launch") as launch, patch.object(sys, "stderr", new_callable=StringIO):
            with self.assertRaises(SystemExit) as result:
                launcher.main(["--check", "--port", "65536"])
            self.assertEqual(result.exception.code, 2)
            launch.assert_not_called()

    def test_incompatible_python_or_tokenizer_prompts_to_reselect_environment(self):
        with patch.object(launcher, "alert") as alert, patch.object(sys, "version_info", (3, 9)):
            self.assertEqual(launcher.main([]), 78)
            self.assertIn("3.10", alert.call_args.args[0])
        with patch.dict(sys.modules, tokenizers=SimpleNamespace(Tokenizer=object)):
            self.assertIn("requirements-core.txt", launcher.environment_issue())

    def test_only_matching_local_session_is_reused(self):
        with patch.object(launcher.http.client, "HTTPConnection") as connection:
            self.settings["url"] = "https://example.org/"
            self.assertIsNone(launcher.running_url(self.settings))
            connection.assert_not_called()
            self.settings["url"] = "http://127.0.0.1:8000/"
            response = connection.return_value.getresponse.return_value
            response.status = 200
            response.getheader.return_value = "other-session"
            self.assertIsNone(launcher.running_url(self.settings))
            response.getheader.return_value = self.settings["session"]
            with patch.object(launcher.webbrowser, "open") as browser, patch.object(launcher, "alert") as alert:
                self.assertEqual(launcher.main([]), 0)
                browser.assert_called_once_with(self.settings["url"])
                alert.assert_not_called()
            self.find_spec.assert_not_called()

    def test_unexpected_error_never_includes_exception_text_in_report(self):
        with patch.object(launcher, "launch", side_effect=OSError("secret-path")), \
                patch.object(launcher, "alert") as alert:
            self.assertEqual(launcher.main([]), 1)
            self.assertNotIn("secret-path", str(alert.call_args))

    def test_copy_dialog_requires_an_explicit_yes(self):
        with patch.object(launcher.os, "name", "nt"), patch.object(launcher.ctypes, "windll", create=True) as win, \
                patch.object(launcher.subprocess, "run") as clipboard, redirect_stdout(StringIO()):
            win.user32.MessageBoxW.side_effect = [7, 6]  # No, then Yes.
            launcher.alert("message", "检查报告")
            clipboard.assert_not_called()
            launcher.alert("message", "检查报告")
            clipboard.assert_called_once()
            self.assertEqual(clipboard.call_args.kwargs["input"], "检查报告".encode("utf-8"))
