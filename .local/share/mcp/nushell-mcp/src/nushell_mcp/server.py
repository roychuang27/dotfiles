"""Pure-stdlib JSON-RPC 2.0 MCP stdio server for sandboxed Nushell execution.

Designed to resemble Antigravity's factory `run_command` + `manage_task` tools
while preserving Nushell's native command discovery (`list_commands`, `command_help`).
"""

from __future__ import annotations

import json
import subprocess
import sys
from typing import Any

from . import __version__
from .sandbox import NU_BIN
from .tasks import DEFAULT_WAIT_MS, MAX_WAIT_MS, MIN_WAIT_MS, TaskManager

SERVER_NAME = "nushell"
SUPPORTED_PROTOCOL_VERSION = "2024-11-05"

SERVER_INSTRUCTIONS = """\
Execute Nushell commands in a sandboxed, stateless environment resembling \
Antigravity's factory `run_command` tool.

- Standard Sandbox Mode (`bypass_sandbox: false`, default): runs inside a \
Linux bubblewrap (`bwrap`) sandbox with full read/write access to the active \
workspace (`cwd`), `/tmp`, and Antigravity's brain/artifact directory, \
read-only system binaries, and NO network or sensitive host directory access.
- Always try sandboxed first (`bypass_sandbox: false`). Only set \
`bypass_sandbox: true` when network access, host paths outside the workspace, \
or elevated operations are genuinely needed.
- Each `run_nu` call starts a fresh `nu -n -c` session (working directory \
changes and environment variables do not persist across calls).
- Commands running longer than `wait_ms_before_async` automatically move to \
the background; inspect or control them via `manage_nu_task`.
- Use `list_commands` and `command_help` to verify exact Nushell 0.117+ \
built-in command names and flags.
"""

TOOLS: list[dict[str, Any]] = [
    {
        "name": "run_nu",
        "description": (
            "Execute a Nushell command in the workspace. Each call runs in a fresh "
            "`nu -n -c` session (cwd and env vars do not persist). Runs inside a "
            "bubblewrap (`bwrap`) sandbox by default (`bypass_sandbox: false`) with "
            "workspace, /tmp, and artifact access and no network. Commands that do "
            "not finish within `wait_ms_before_async` continue in the background as "
            "tasks manageable via `manage_nu_task`."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "The exact Nushell source code / command string to execute.",
                },
                "tool_summary": {
                    "type": "string",
                    "description": (
                        "Brief 2-5 word noun phrase describing the command task "
                        "(e.g., 'Git status check', 'Unit test execution')."
                    ),
                },
                "wait_ms_before_async": {
                    "type": "integer",
                    "minimum": MIN_WAIT_MS,
                    "maximum": MAX_WAIT_MS,
                    "default": DEFAULT_WAIT_MS,
                    "description": (
                        "Milliseconds to wait before backgrounding the command "
                        "(500 to 30000; default 5000)."
                    ),
                },
                "bypass_sandbox": {
                    "type": "boolean",
                    "default": False,
                    "description": (
                        "Set to true to run outside the bwrap sandbox (for network "
                        "access, host paths outside workspace, or privileged ops)."
                    ),
                },
                "is_daemon": {
                    "type": "boolean",
                    "default": False,
                    "description": (
                        "Set to true for long-running background support processes "
                        "(dev servers, file watchers) not expected to terminate."
                    ),
                },
                "cwd": {
                    "type": "string",
                    "description": "Optional working directory (defaults to workspace cwd).",
                },
                "timeout_seconds": {
                    "type": "integer",
                    "minimum": 1,
                    "description": (
                        "Optional hard timeout in seconds for non-daemon commands."
                    ),
                },
            },
            "required": ["command", "tool_summary"],
            "additionalProperties": False,
        },
    },
    {
        "name": "manage_nu_task",
        "description": (
            "Manage backgrounded or daemon Nushell tasks: 'list' all tasks, check "
            "'status' and recent output, 'send_input' to stdin, or 'kill' a task."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["list", "status", "send_input", "kill"],
                    "description": "Operation to perform on background Nushell tasks.",
                },
                "task_id": {
                    "type": "string",
                    "description": "Task ID (required for 'status', 'send_input', 'kill').",
                },
                "input": {
                    "type": "string",
                    "description": "Text to write to stdin (required for 'send_input').",
                },
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_commands",
        "description": (
            "List available native Nushell commands (`name - description`). "
            "Optionally filter case-insensitively with `find`."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "find": {
                    "type": ["string", "null"],
                    "description": "Optional substring filter on command names/descriptions/search terms.",
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "command_help",
        "description": (
            "Get help for a native Nushell command (usage, flags, parameters, "
            "description). Pass the full command name, e.g. 'str replace'."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "The Nushell command name (e.g. 'glob', 'str replace').",
                }
            },
            "required": ["name"],
            "additionalProperties": False,
        },
    },
]


def _jsonrpc_result(msg_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _jsonrpc_error(
    msg_id: Any, code: int, message: str, data: Any = None
) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": msg_id, "error": err}


def _tool_text(payload: Any, is_error: bool = False) -> dict[str, Any]:
    text = payload if isinstance(payload, str) else json.dumps(payload, indent=2)
    return {
        "content": [{"type": "text", "text": text}],
        "isError": is_error,
    }


def _run_nu_readonly(nu_code: str, *, nu_bin: str = NU_BIN) -> tuple[int, str, str]:
    proc = subprocess.run(
        [nu_bin, "-n", "-c", nu_code],
        capture_output=True,
        text=True,
        timeout=15,
    )
    return proc.returncode, proc.stdout, proc.stderr


def _handle_list_commands(arguments: dict[str, Any], *, nu_bin: str = NU_BIN) -> dict[str, Any]:
    find_str = arguments.get("find")
    if find_str is not None and not isinstance(find_str, str):
        return _tool_text({"error": "'find' must be a string or null."}, is_error=True)

    if find_str:
        # Escape single quotes safely for Nushell raw/double-quoted JSON literal
        encoded = json.dumps(find_str.lower())
        script = (
            f"let q = ({encoded}); "
            "help commands | where { |r| "
            "($r.name | str downcase | str contains $q) or "
            "($r.description | default '' | str downcase | str contains $q) or "
            "($r.search_terms | default '' | str downcase | str contains $q) "
            '} | each { |r| $"($r.name) - ($r.description | default \'\')" } | str join (char nl)'
        )
    else:
        script = (
            "help commands "
            '| each { |r| $"($r.name) - ($r.description | default \'\')" } | str join (char nl)'
        )

    code, out, err = _run_nu_readonly(script, nu_bin=nu_bin)
    if code != 0:
        return _tool_text({"error": err.strip() or f"nu exited with code {code}"}, is_error=True)
    if find_str and not out.strip():
        return _tool_text({"error": f"No Nushell commands matched '{find_str}'."}, is_error=True)
    return _tool_text(out.strip())


def _handle_command_help(arguments: dict[str, Any], *, nu_bin: str = NU_BIN) -> dict[str, Any]:
    name = arguments.get("name")
    if not isinstance(name, str) or not name.strip():
        return _tool_text({"error": "'name' must be a non-empty string."}, is_error=True)

    # Strictly validate command name to prevent code injection
    cleaned = name.strip()
    if any(ch in cleaned for ch in ";|&$`()<>\"'\n\r\\"):
        return _tool_text({"error": f"Invalid command name: {cleaned!r}"}, is_error=True)

    code, out, err = _run_nu_readonly(f"help {cleaned} | ansi strip", nu_bin=nu_bin)
    if code != 0:
        return _tool_text(
            {"error": err.strip() or f"Command help failed for '{cleaned}'."},
            is_error=True,
        )
    return _tool_text(out.strip())


class NushellMCPServer:
    """Stateful MCP server dispatcher holding the background TaskManager."""

    def __init__(self, task_manager: TaskManager | None = None, *, nu_bin: str = NU_BIN) -> None:
        self.tasks = task_manager or TaskManager(nu_bin=nu_bin)
        self.nu_bin = nu_bin

    def handle_tool_call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(arguments, dict):
            return _tool_text({"error": "Tool arguments must be a JSON object."}, is_error=True)

        if name == "run_nu":
            command = arguments.get("command")
            tool_summary = arguments.get("tool_summary")
            if not isinstance(command, str) or not command.strip():
                return _tool_text({"error": "'command' must be a non-empty string."}, is_error=True)
            if not isinstance(tool_summary, str) or not tool_summary.strip():
                return _tool_text(
                    {"error": "'tool_summary' must be a non-empty string."}, is_error=True
                )

            res = self.tasks.run_nu(
                command=command,
                tool_summary=tool_summary,
                wait_ms_before_async=int(arguments.get("wait_ms_before_async", DEFAULT_WAIT_MS)),
                bypass_sandbox=bool(arguments.get("bypass_sandbox", False)),
                is_daemon=bool(arguments.get("is_daemon", False)),
                cwd=arguments.get("cwd"),
                timeout_seconds=arguments.get("timeout_seconds"),
            )
            is_err = res.get("status") == "error" or (
                res.get("exit_code") not in (None, 0)
            )
            return _tool_text(res, is_error=is_err)

        if name == "manage_nu_task":
            action = arguments.get("action")
            task_id = arguments.get("task_id")
            if action == "list":
                return _tool_text(self.tasks.list_tasks())
            if not isinstance(task_id, str) or not task_id:
                return _tool_text(
                    {"error": f"'task_id' is required for action '{action}'."}, is_error=True
                )
            if action == "status":
                res = self.tasks.task_status(task_id)
                return _tool_text(res, is_error="error" in res)
            if action == "send_input":
                text = arguments.get("input")
                if not isinstance(text, str):
                    return _tool_text(
                        {"error": "'input' string is required for action 'send_input'."},
                        is_error=True,
                    )
                res = self.tasks.send_input(task_id, text)
                return _tool_text(res, is_error="error" in res)
            if action == "kill":
                res = self.tasks.kill_task(task_id)
                return _tool_text(res, is_error="error" in res)
            return _tool_text({"error": f"Unknown action: {action!r}"}, is_error=True)

        if name == "list_commands":
            return _handle_list_commands(arguments, nu_bin=self.nu_bin)

        if name == "command_help":
            return _handle_command_help(arguments, nu_bin=self.nu_bin)

        return _tool_text({"error": f"Unknown tool: {name!r}"}, is_error=True)

    def handle_message(self, message: dict[str, Any]) -> dict[str, Any] | None:
        method = message.get("method")
        msg_id = message.get("id")
        params = message.get("params") or {}

        # Notifications have no id and expect no response
        if msg_id is None and method in (
            "notifications/initialized",
            "notifications/cancelled",
            "initialized",
        ):
            return None

        if method == "initialize":
            client_version = params.get("protocolVersion") or SUPPORTED_PROTOCOL_VERSION
            return _jsonrpc_result(
                msg_id,
                {
                    "protocolVersion": client_version,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": SERVER_NAME, "version": __version__},
                    "instructions": SERVER_INSTRUCTIONS,
                },
            )

        if method == "ping":
            return _jsonrpc_result(msg_id, {})

        if method == "tools/list":
            return _jsonrpc_result(msg_id, {"tools": TOOLS})

        if method == "tools/call":
            tool_name = params.get("name")
            arguments = params.get("arguments") or {}
            if not isinstance(tool_name, str):
                return _jsonrpc_error(msg_id, -32602, "Missing tool name in tools/call.")
            return _jsonrpc_result(msg_id, self.handle_tool_call(tool_name, arguments))

        if msg_id is None:
            return None
        return _jsonrpc_error(msg_id, -32601, f"Method not found: {method}")


def main() -> int:
    server = NushellMCPServer()
    try:
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError as exc:
                resp = _jsonrpc_error(None, -32700, f"Parse error: {exc}")
                sys.stdout.write(json.dumps(resp) + "\n")
                sys.stdout.flush()
                continue

            if not isinstance(msg, dict):
                resp = _jsonrpc_error(None, -32600, "Invalid Request: expected JSON object.")
                sys.stdout.write(json.dumps(resp) + "\n")
                sys.stdout.flush()
                continue

            response = server.handle_message(msg)
            if response is not None:
                sys.stdout.write(json.dumps(response) + "\n")
                sys.stdout.flush()
    finally:
        server.tasks.shutdown()
    return 0
