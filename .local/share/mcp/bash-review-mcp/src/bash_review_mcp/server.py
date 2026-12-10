"""Pure-stdlib JSON-RPC 2.0 MCP stdio server for command script inspection."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Awaitable, Callable

from .models import ReviewRequest, ReviewResult, VALID_RISK_LEVELS
from .ui.runner import ReviewUIError, async_prompt_review

SERVER_NAME = "bash-review-mcp"
SERVER_VERSION = "0.1.0"
SUPPORTED_PROTOCOL_VERSION = "2024-11-05"

TOOL_NAME = "inspect_command_script"

TOOL_DEFINITION: dict[str, Any] = {
    "name": TOOL_NAME,
    "description": (
        "Display a native Wayland/GTK4 review pop-up showing the exact contents of a "
        "command script file (preferring Nushell .nu scripts such as commands.nu, or "
        ".sh scripts when POSIX shell is required) with Approve and Deny buttons plus "
        "an optional feedback input. ONLY call this immediately before executing a "
        "script that will be blocked or prompted by Antigravity's command approval "
        "system (such as BypassSandbox: true, pkexec, or privileged/mutating scripts). "
        "Do NOT call this for routine auto-approved sandboxed commands. "
        "CRITICAL: Check the returned 'approved' / 'decision' field. If 'approved' is "
        "false ('decision': 'deny'), you MUST NOT execute the script — stop, read any "
        "user 'feedback', and revise or ask the user before retrying."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "script_path": {
                "type": "string",
                "description": (
                    "Absolute path to the script file (e.g. /tmp/commands.nu or "
                    "/tmp/commands.sh) to display byte-for-byte for human review."
                ),
            },
            "cwd": {
                "type": "string",
                "description": "Optional working directory where the script will be executed.",
            },
            "reason": {
                "type": "string",
                "description": "Optional brief explanation of why the script is being run.",
            },
            "title": {
                "type": "string",
                "description": "Optional pop-up title (default: 'Review Command Script').",
            },
            "risk_level": {
                "type": "string",
                "enum": list(VALID_RISK_LEVELS),
                "description": "Optional risk badge shown in the pop-up header.",
            },
            "timeout_seconds": {
                "type": "integer",
                "minimum": 1,
                "description": "Optional auto-deny timeout in seconds.",
            },
        },
        "required": ["script_path"],
        "additionalProperties": False,
    },
}

ReviewPromptFn = Callable[[ReviewRequest], Awaitable[ReviewResult]]


def _jsonrpc_result(msg_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _jsonrpc_error(
    msg_id: Any, code: int, message: str, data: Any = None
) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": msg_id, "error": err}


def _tool_text_response(payload: dict[str, Any], is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
        "isError": is_error,
    }


async def handle_inspect_tool(
    arguments: dict[str, Any],
    prompt_fn: ReviewPromptFn = async_prompt_review,
) -> dict[str, Any]:
    """Validate arguments, launch the inspection pop-up, and return the MCP tool result."""
    if not isinstance(arguments, dict):
        return _tool_text_response(
            {"error": "Tool arguments must be a JSON object."}, is_error=True
        )

    raw_path = arguments.get("script_path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        return _tool_text_response(
            {"error": "script_path must be a non-empty string."}, is_error=True
        )

    script_path = Path(raw_path).expanduser()
    if not script_path.exists():
        return _tool_text_response(
            {"error": f"Script file does not exist: {script_path}"}, is_error=True
        )
    if not script_path.is_file():
        return _tool_text_response(
            {"error": f"script_path is not a regular file: {script_path}"},
            is_error=True,
        )

    try:
        request = ReviewRequest(
            script_path=str(script_path.resolve()),
            cwd=arguments.get("cwd"),
            reason=arguments.get("reason"),
            title=arguments.get("title") or "Review Command Script",
            risk_level=arguments.get("risk_level"),
            timeout_seconds=arguments.get("timeout_seconds"),
            use_layer_shell=True,
        )
    except ValueError as exc:
        return _tool_text_response({"error": str(exc)}, is_error=True)

    try:
        result = await prompt_fn(request)
    except ReviewUIError as exc:
        return _tool_text_response({"error": str(exc)}, is_error=True)

    return _tool_text_response(result.to_dict(), is_error=False)


async def handle_jsonrpc_message(
    message: dict[str, Any],
    prompt_fn: ReviewPromptFn = async_prompt_review,
) -> dict[str, Any] | None:
    """Handle one JSON-RPC 2.0 request/notification. Returns None for notifications."""
    method = message.get("method")
    msg_id = message.get("id")
    params = message.get("params") or {}

    # Notifications have no "id" and must not receive a response.
    if msg_id is None:
        return None

    if method == "initialize":
        client_version = params.get("protocolVersion")
        negotiated = (
            client_version
            if isinstance(client_version, str) and client_version
            else SUPPORTED_PROTOCOL_VERSION
        )
        return _jsonrpc_result(
            msg_id,
            {
                "protocolVersion": negotiated,
                "capabilities": {"tools": {}},
                "serverInfo": {
                    "name": SERVER_NAME,
                    "version": SERVER_VERSION,
                },
            },
        )

    if method == "ping":
        return _jsonrpc_result(msg_id, {})

    if method == "tools/list":
        return _jsonrpc_result(msg_id, {"tools": [TOOL_DEFINITION]})

    if method == "tools/call":
        tool_name = params.get("name")
        arguments = params.get("arguments") or {}
        if tool_name != TOOL_NAME:
            return _jsonrpc_error(
                msg_id, -32602, f"Unknown tool: {tool_name!r}"
            )
        tool_result = await handle_inspect_tool(arguments, prompt_fn=prompt_fn)
        return _jsonrpc_result(msg_id, tool_result)

    return _jsonrpc_error(msg_id, -32601, f"Method not found: {method!r}")


async def serve_stdio(
    prompt_fn: ReviewPromptFn = async_prompt_review,
) -> None:
    """Run the newline-delimited JSON-RPC 2.0 MCP loop on stdin/stdout."""
    loop = asyncio.get_running_loop()

    while True:
        raw_line = await loop.run_in_executor(None, sys.stdin.readline)
        if not raw_line:
            break
        line = raw_line.strip()
        if not line:
            continue

        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            err = _jsonrpc_error(None, -32700, f"Parse error: {exc}")
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue

        if not isinstance(message, dict):
            err = _jsonrpc_error(None, -32600, "Invalid Request: expected JSON object")
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue

        response = await handle_jsonrpc_message(message, prompt_fn=prompt_fn)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


def main() -> int:
    try:
        asyncio.run(serve_stdio())
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
