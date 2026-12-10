"""Unit tests for the bash-review-mcp UI framework."""

from __future__ import annotations

import asyncio
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# Ensure src/ is on sys.path for unittest discovery.
SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from bash_review_mcp.models import ReviewRequest, ReviewResult
from bash_review_mcp.ui.__main__ import build_parser, parse_request_from_args
from bash_review_mcp.ui.dialog import detect_script_language
from bash_review_mcp.ui.runner import (
    ReviewUIError,
    _parse_subprocess_output,
    async_prompt_review,
    build_ui_env,
    prompt_review,
)


class TestModels(unittest.TestCase):
    def test_request_roundtrip_with_script_path(self) -> None:
        req = ReviewRequest(
            script_path="/tmp/commands.nu",
            cwd="/tmp",
            reason="Review script before execution",
            title="Review Command Script",
            risk_level="medium",
            timeout_seconds=30,
            use_layer_shell=False,
        )
        restored = ReviewRequest.from_json(req.to_json())
        self.assertEqual(req, restored)

    def test_resolve_content_from_file_and_inline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            script = Path(tmp_dir) / "commands.nu"
            content = "#!/usr/bin/env nu\nprint hello\n"
            script.write_text(content, encoding="utf-8")

            req = ReviewRequest(script_path=str(script))
            text, digest = req.resolve_content()
            self.assertEqual(text, content)
            self.assertEqual(digest, hashlib.sha256(content.encode()).hexdigest())

        inline_req = ReviewRequest(command="print inline")
        text2, digest2 = inline_req.resolve_content()
        self.assertEqual(text2, "print inline")
        self.assertEqual(digest2, hashlib.sha256(b"print inline").hexdigest())

    def test_request_validation(self) -> None:
        with self.assertRaises(ValueError):
            ReviewRequest()
        with self.assertRaises(ValueError):
            ReviewRequest(command="   ")
        with self.assertRaises(ValueError):
            ReviewRequest(command="ls", risk_level="critical")  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            ReviewRequest(command="ls", timeout_seconds=0)

    def test_result_approve_deny_and_feedback_roundtrip(self) -> None:
        ok = ReviewResult.approve(
            feedback="  looks good  ",
            script_path="/tmp/commands.nu",
            sha256="abc123",
        )
        self.assertTrue(ok.approved)
        self.assertEqual(ok.decision, "approve")
        self.assertEqual(ok.feedback, "looks good")
        self.assertEqual(ReviewResult.from_json(ok.to_json()), ok)

        denied = ReviewResult.deny(
            reason="user_denied",
            feedback="don't delete /tmp/keep",
            script_path="/tmp/commands.nu",
            sha256="abc123",
        )
        self.assertFalse(denied.approved)
        self.assertEqual(denied.decision, "deny")
        self.assertEqual(denied.feedback, "don't delete /tmp/keep")
        self.assertEqual(ReviewResult.from_json(denied.to_json()), denied)

        # Blank feedback normalizes to None
        blank = ReviewResult.deny(feedback="   ")
        self.assertIsNone(blank.feedback)

    def test_result_mismatch_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ReviewResult(decision="approve", approved=False, reason="bad")
        with self.assertRaises(ValueError):
            ReviewResult(decision="deny", approved=True, reason="bad")


class TestCLIAndEnv(unittest.TestCase):
    def test_cli_file_flag_parsing(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "--file",
                "/tmp/commands.nu",
                "--cwd",
                "/tmp",
                "--reason",
                "cleanup",
                "--risk",
                "high",
                "--timeout",
                "15",
                "--no-layer-shell",
            ]
        )
        req = parse_request_from_args(args)
        self.assertEqual(req.script_path, "/tmp/commands.nu")
        self.assertIsNone(req.command)
        self.assertEqual(req.cwd, "/tmp")
        self.assertEqual(req.reason, "cleanup")
        self.assertEqual(req.risk_level, "high")
        self.assertEqual(req.timeout_seconds, 15)
        self.assertFalse(req.use_layer_shell)

    def test_cli_stdin_json_parsing(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--stdin-json"])
        payload = ReviewRequest(script_path="/tmp/commands.nu", cwd="/home").to_json()
        req = parse_request_from_args(args, stdin_text=payload)
        self.assertEqual(req.script_path, "/tmp/commands.nu")
        self.assertEqual(req.cwd, "/home")

    def test_build_ui_env_preloads_layer_shell(self) -> None:
        with mock.patch(
            "bash_review_mcp.ui.runner.find_layer_shell_library",
            return_value="/usr/lib/libgtk4-layer-shell.so",
        ):
            env = build_ui_env(use_layer_shell=True, base_env={})
            self.assertEqual(env["LD_PRELOAD"], "/usr/lib/libgtk4-layer-shell.so")
            self.assertEqual(env["PYTHONDONTWRITEBYTECODE"], "1")
            self.assertIn(str(SRC_DIR), env["PYTHONPATH"])

            env_no_ls = build_ui_env(use_layer_shell=False, base_env={})
            self.assertNotIn("LD_PRELOAD", env_no_ls)


class TestRunnerIPC(unittest.TestCase):
    def test_parse_subprocess_output_ignores_prefix_noise(self) -> None:
        noisy_stdout = "Gtk-Message: something\n" + ReviewResult.approve().to_json() + "\n"
        result = _parse_subprocess_output(0, noisy_stdout, "")
        self.assertTrue(result.approved)
        self.assertEqual(result.decision, "approve")

    def test_parse_subprocess_output_errors_on_empty_or_invalid(self) -> None:
        with self.assertRaises(ReviewUIError):
            _parse_subprocess_output(1, "", "cannot open display")
        with self.assertRaises(ReviewUIError):
            _parse_subprocess_output(0, "not-json", "")

    def _create_fake_python_driver(
        self, tmp_dir: str, decision: str, feedback: str | None = None
    ) -> str:
        """Create an executable script mimicking `python -m bash_review_mcp.ui --stdin-json`."""
        script = Path(tmp_dir) / f"fake_python_{decision}.py"
        script.write_text(
            f"#!{sys.executable}\n"
            "import json, sys\n"
            "data = json.loads(sys.stdin.read())\n"
            "assert data['script_path'] == '/tmp/commands.nu'\n"
            f"decision = {decision!r}\n"
            f"feedback = {feedback!r}\n"
            "approved = decision == 'approve'\n"
            "reason = 'user_approved' if approved else 'user_denied'\n"
            "print(json.dumps({'decision': decision, 'approved': approved, 'reason': reason, 'feedback': feedback, 'script_path': data['script_path'], 'sha256': 'deadbeef'}))\n"
            "sys.exit(0 if approved else 1)\n",
            encoding="utf-8",
        )
        script.chmod(0o755)
        return str(script)

    def test_sync_and_async_prompt_review(self) -> None:
        req = ReviewRequest(script_path="/tmp/commands.nu", use_layer_shell=False)
        with tempfile.TemporaryDirectory() as tmp_dir:
            fake_approve = self._create_fake_python_driver(tmp_dir, "approve")
            res = prompt_review(req, python_executable=fake_approve)
            self.assertEqual(
                res,
                ReviewResult.approve(
                    reason="user_approved",
                    script_path="/tmp/commands.nu",
                    sha256="deadbeef",
                ),
            )

            fake_deny = self._create_fake_python_driver(
                tmp_dir, "deny", feedback="use dry-run first"
            )
            res_async = asyncio.run(
                async_prompt_review(req, python_executable=fake_deny)
            )
            self.assertEqual(
                res_async,
                ReviewResult.deny(
                    reason="user_denied",
                    feedback="use dry-run first",
                    script_path="/tmp/commands.nu",
                    sha256="deadbeef",
                ),
            )


class TestCSSValidity(unittest.TestCase):
    def test_detect_script_language(self) -> None:
        self.assertEqual(detect_script_language("/tmp/commands.nu", "print 1"), "NUSHELL")
        self.assertEqual(
            detect_script_language(None, "#!/usr/bin/env nu\nprint 1\n"), "NUSHELL"
        )
        self.assertEqual(detect_script_language("/tmp/commands.sh", "echo 1"), "SHELL")
        self.assertEqual(
            detect_script_language(None, "#!/usr/bin/env bash\necho 1\n"), "BASH"
        )

    def test_style_css_loads_cleanly(self) -> None:
        import gi

        gi.require_version("Gtk", "4.0")
        from gi.repository import Gtk

        css_path = SRC_DIR / "bash_review_mcp" / "ui" / "style.css"
        self.assertTrue(css_path.exists())
        errors: list[str] = []
        provider = Gtk.CssProvider()
        provider.connect(
            "parsing-error",
            lambda _p, _section, err: errors.append(str(err)),
        )
        provider.load_from_path(str(css_path))
        self.assertEqual(errors, [], f"CSS parsing errors: {errors}")


if __name__ == "__main__":
    unittest.main()
