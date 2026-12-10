"""Unit tests for the bash-review-mcp JSON-RPC 2.0 MCP server."""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from bash_review_mcp.models import ReviewRequest, ReviewResult
from bash_review_mcp.server import (
    SERVER_NAME,
    TOOL_NAME,
    handle_jsonrpc_message,
)
from bash_review_mcp.ui.runner import ReviewUIError


class TestMCPServer(unittest.TestCase):
    def test_initialize_and_notifications(self) -> None:
        resp = asyncio.run(
            handle_jsonrpc_message(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-03-26"},
                }
            )
        )
        assert resp is not None
        self.assertEqual(resp["id"], 1)
        self.assertEqual(resp["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(resp["result"]["serverInfo"]["name"], SERVER_NAME)

        notif = asyncio.run(
            handle_jsonrpc_message(
                {"jsonrpc": "2.0", "method": "notifications/initialized"}
            )
        )
        self.assertIsNone(notif)

    def test_tools_list(self) -> None:
        resp = asyncio.run(
            handle_jsonrpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        )
        assert resp is not None
        tools = resp["result"]["tools"]
        self.assertEqual(len(tools), 1)
        self.assertEqual(tools[0]["name"], TOOL_NAME)
        self.assertIn("script_path", tools[0]["inputSchema"]["required"])
        self.assertIn("Deny", tools[0]["description"])

    def test_tools_call_approve(self) -> None:
        captured: list[ReviewRequest] = []

        async def fake_approve(req: ReviewRequest) -> ReviewResult:
            captured.append(req)
            return ReviewResult.approve(
                reason="user_approved",
                script_path=req.script_path,
                sha256="abcdef0123",
            )

        with tempfile.TemporaryDirectory() as tmp_dir:
            script = Path(tmp_dir) / "commands.nu"
            script.write_text("#!/usr/bin/env nu\nprint ok\n", encoding="utf-8")

            resp = asyncio.run(
                handle_jsonrpc_message(
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {
                            "name": TOOL_NAME,
                            "arguments": {
                                "script_path": str(script),
                                "cwd": tmp_dir,
                                "reason": "Run test script",
                                "risk_level": "medium",
                            },
                        },
                    },
                    prompt_fn=fake_approve,
                )
            )

            assert resp is not None
            self.assertFalse(resp["result"]["isError"])
            payload = json.loads(resp["result"]["content"][0]["text"])
            self.assertEqual(payload["decision"], "approve")
            self.assertTrue(payload["approved"])
            self.assertIsNone(payload["feedback"])
            self.assertEqual(payload["sha256"], "abcdef0123")
            self.assertEqual(len(captured), 1)
            self.assertEqual(captured[0].script_path, str(script.resolve()))

    def test_tools_call_deny_with_feedback(self) -> None:
        async def fake_deny(req: ReviewRequest) -> ReviewResult:
            return ReviewResult.deny(
                reason="user_denied",
                feedback="remove rm -rf line first",
                script_path=req.script_path,
                sha256="9999999999",
            )

        with tempfile.TemporaryDirectory() as tmp_dir:
            script = Path(tmp_dir) / "commands.nu"
            script.write_text("#!/usr/bin/env nu\nrm -rf /tmp/foo\n", encoding="utf-8")

            resp = asyncio.run(
                handle_jsonrpc_message(
                    {
                        "jsonrpc": "2.0",
                        "id": 4,
                        "method": "tools/call",
                        "params": {
                            "name": TOOL_NAME,
                            "arguments": {"script_path": str(script)},
                        },
                    },
                    prompt_fn=fake_deny,
                )
            )

            assert resp is not None
            self.assertFalse(resp["result"]["isError"])
            payload = json.loads(resp["result"]["content"][0]["text"])
            self.assertEqual(payload["decision"], "deny")
            self.assertFalse(payload["approved"])
            self.assertEqual(payload["reason"], "user_denied")
            self.assertEqual(payload["feedback"], "remove rm -rf line first")

    def test_tools_call_missing_file_returns_error(self) -> None:
        resp = asyncio.run(
            handle_jsonrpc_message(
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {
                        "name": TOOL_NAME,
                        "arguments": {"script_path": "/nonexistent/commands.nu"},
                    },
                }
            )
        )
        assert resp is not None
        self.assertTrue(resp["result"]["isError"])
        payload = json.loads(resp["result"]["content"][0]["text"])
        self.assertIn("does not exist", payload["error"])

    def test_tools_call_ui_error_returns_is_error(self) -> None:
        async def failing_prompt(_req: ReviewRequest) -> ReviewResult:
            raise ReviewUIError("No Wayland display")

        with tempfile.TemporaryDirectory() as tmp_dir:
            script = Path(tmp_dir) / "commands.nu"
            script.write_text("print hi\n", encoding="utf-8")

            resp = asyncio.run(
                handle_jsonrpc_message(
                    {
                        "jsonrpc": "2.0",
                        "id": 6,
                        "method": "tools/call",
                        "params": {
                            "name": TOOL_NAME,
                            "arguments": {"script_path": str(script)},
                        },
                    },
                    prompt_fn=failing_prompt,
                )
            )
            assert resp is not None
            self.assertTrue(resp["result"]["isError"])
            self.assertIn("No Wayland display", resp["result"]["content"][0]["text"])

    def test_unknown_tool_and_method(self) -> None:
        resp_tool = asyncio.run(
            handle_jsonrpc_message(
                {
                    "jsonrpc": "2.0",
                    "id": 7,
                    "method": "tools/call",
                    "params": {"name": "other_tool", "arguments": {}},
                }
            )
        )
        assert resp_tool is not None
        self.assertEqual(resp_tool["error"]["code"], -32602)

        resp_method = asyncio.run(
            handle_jsonrpc_message({"jsonrpc": "2.0", "id": 8, "method": "nope"})
        )
        assert resp_method is not None
        self.assertEqual(resp_method["error"]["code"], -32601)


if __name__ == "__main__":
    unittest.main()
