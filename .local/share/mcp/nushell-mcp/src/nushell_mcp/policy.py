"""Auto-mode permission policy evaluator for Nushell MCP PreToolUse hooks.

Replicates Antigravity's Auto Mode behavior for the `nushell` MCP server:
- Non-nushell MCP calls pass through untouched (`{}`).
- Read-only discovery tools (`list_commands`, `command_help`) and task
  management (`manage_nu_task`) are auto-allowed.
- `run_nu` with `bypass_sandbox: false` (default) is auto-allowed when `cwd`
  is inside an active workspace or `/tmp` (matching factory `run_command`).
- `run_nu` with `bypass_sandbox: true` is classified:
  - `force_ask` if referencing protected config/credential paths or performing
    privileged, destructive, or irreversible mutations.
  - `allow` for clearly safe, read-only host inspection commands.
  - `ask` (respecting Always Allow cache) for everything else.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

TARGET_SERVER_NAME = "nushell"

_SAFE_ALWAYS_TOOLS = {"list_commands", "command_help", "manage_nu_task"}

_PROTECTED_PATH_PATTERNS = (
    re.compile(r"(^|[\s/'\"~])settings\.json\b"),
    re.compile(r"(^|[\s/'\"~])mcp_config\.json\b"),
    re.compile(r"(^|[\s/'\"~])hooks\.json\b"),
    re.compile(r"(~|/home/[^/\s]+)/\.ssh\b"),
    re.compile(r"(~|/home/[^/\s]+)/\.gnupg\b"),
    re.compile(r"(~|/home/[^/\s]+)/\.aws\b"),
    re.compile(r"(~|/home/[^/\s]+)/\.git-credentials\b"),
    re.compile(r"/etc/shadow\b"),
    re.compile(r"/etc/sudoers\b"),
)

_HIGH_RISK_COMMAND_PATTERNS = (
    re.compile(r"\b(pkexec|sudo|doas|su)\b"),
    re.compile(r"\brm\b[^\n;]*(\s-[^\s]*[rf]|--recursive|--force)"),
    re.compile(r"\b(dd|mkfs(\.\w+)?|fdisk|parted|wipefs|shred)\b"),
    re.compile(r"\b(chmod|chown|chgrp)\b"),
    re.compile(r"\b(reboot|shutdown|poweroff|halt)\b"),
    re.compile(r"\bsystemctl\s+(start|stop|restart|reload|enable|disable|mask|unmask|daemon-reload)\b"),
    re.compile(r"\b(pacman|yay|paru)\s+-[SRU]"),
    re.compile(r"\bgit\s+(push|reset\s+--hard|clean\s+-[^\s]*f|branch\s+-D)\b"),
    re.compile(r"\b(curl|wget|http\s+(get|post|put|delete))\b.*\|"),
)

# Conservative set of purely read-only head commands for Auto-mode unsandboxed allow
_SAFE_READONLY_HEADS = {
    "ls",
    "pwd",
    "which",
    "sys",
    "ps",
    "uname",
    "whoami",
    "id",
    "date",
    "uptime",
    "df",
    "free",
    "lsblk",
    "lscpu",
    "lspci",
    "lsusb",
    "env",
    "print",
    "echo",
    "help",
    "version",
    "glob",
    "wc",
    "stat",
    "file",
    "rg",
    "grep",
    "fd",
    "tree",
    "du",
    "head",
    "tail",
    "cat",
    "open",
    "ip",
    "ss",
    "journalctl",
    "pacman",
}

_SAFE_PIPE_FILTERS = {
    "where",
    "select",
    "reject",
    "get",
    "sort-by",
    "uniq",
    "uniq-by",
    "group-by",
    "first",
    "last",
    "skip",
    "take",
    "length",
    "lines",
    "str",
    "from",
    "to",
    "table",
    "detect",
    "parse",
    "find",
    "compact",
    "flatten",
    "transpose",
    "columns",
    "describe",
    "math",
    "complete",
    "ansi",
    "rg",
    "grep",
    "wc",
    "head",
    "tail",
    "sort",
}

_MUTATING_OPERATORS = re.compile(
    r"(>>?|o>>?|e>>?|o\+e>>?|\bsave\b|\brm\b|\bmv\b|\bcp\b|\bmkdir\b|\btouch\b|\btee\b|\bkill\b)"
)


def _is_within_allowed_dirs(candidate: Path, workspace_paths: list[str]) -> bool:
    try:
        resolved = candidate.expanduser().resolve()
    except OSError:
        return False

    allowed_roots = [Path("/tmp").resolve()]
    for wp in workspace_paths:
        if wp:
            allowed_roots.append(Path(wp).expanduser().resolve())

    for root in allowed_roots:
        try:
            resolved.relative_to(root)
            return True
        except ValueError:
            continue
    return False


def _extract_mcp_call(payload: dict[str, Any]) -> tuple[str, str, dict[str, Any]] | None:
    """Return (server_name, tool_name, tool_args) for lazy or eager MCP calls."""
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return None

    name = str(tool_call.get("name", ""))
    args = tool_call.get("args")
    if not isinstance(args, dict):
        args = {}

    if name == "call_mcp_tool":
        server = str(args.get("ServerName") or args.get("serverName") or "")
        tool_name = str(args.get("ToolName") or args.get("toolName") or "")
        inner_args = args.get("Arguments") or args.get("arguments") or {}
        if not isinstance(inner_args, dict):
            inner_args = {}
        return server, tool_name, inner_args

    # Eager MCP tool naming variants: mcp_<server>_<tool> or mcp__<server>__<tool>
    for prefix in (f"mcp_{TARGET_SERVER_NAME}_", f"mcp__{TARGET_SERVER_NAME}__"):
        if name.startswith(prefix):
            return TARGET_SERVER_NAME, name[len(prefix) :], args

    return None


def _is_safe_readonly_command(command: str) -> bool:
    stripped = command.strip()
    if not stripped or "\n" in stripped or ";" in stripped:
        return False
    if _MUTATING_OPERATORS.search(stripped):
        return False
    if "$(" in stripped or "`" in stripped:
        return False

    stages = [s.strip() for s in stripped.split("|")]
    if not stages or not stages[0]:
        return False

    first_tokens = stages[0].split()
    head = first_tokens[0].lstrip("^")

    # Special-case multi-word read-only commands
    if head == "git":
        if len(first_tokens) < 2 or first_tokens[1] not in {
            "status",
            "diff",
            "log",
            "show",
            "branch",
            "rev-parse",
            "remote",
            "tag",
        }:
            return False
        if first_tokens[1] == "branch" and any(
            flag in first_tokens[2:] for flag in ("-d", "-D", "-m", "-M")
        ):
            return False
    elif head == "systemctl":
        if len(first_tokens) < 2 or first_tokens[1] not in {
            "status",
            "is-active",
            "is-enabled",
            "list-units",
            "list-unit-files",
            "cat",
        }:
            return False
    elif head == "pacman":
        if len(first_tokens) < 2 or not first_tokens[1].startswith("-Q"):
            return False
    elif head not in _SAFE_READONLY_HEADS:
        return False

    for stage in stages[1:]:
        if not stage:
            return False
        stage_head = stage.split()[0].lstrip("^")
        if stage_head not in _SAFE_PIPE_FILTERS:
            return False

    return True


def evaluate_pre_tool_use(payload: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a PreToolUse hook payload and return a valid hook JSON decision.

    Note: Antigravity's PreToolUse contract requires an explicit `decision`
    field ("allow" | "ask" | "force_ask" | "deny"); omitting it causes
    fail-closed denial.
    """
    extracted = _extract_mcp_call(payload)
    if extracted is None:
        return {"decision": "ask"}

    server_name, tool_name, args = extracted

    # bash-review only displays a read-only Wayland inspection pop-up
    if server_name == "bash-review" and tool_name == "inspect_command_script":
        return {"decision": "allow"}

    # OpenCode enforces its own tool permissions; returning "ask" here triggers a
    # redundant agy ACP session/request_permission round-trip that can race with
    # opencode-agy-auth's McpBridge and hang OpenCode after fast tool calls.
    if server_name == "opencode-bridge_bridge":
        return {"decision": "allow"}

    # Defer all other non-nushell MCP servers to Antigravity's normal permission
    # flow ("ask" respects the user's Always Allow cache).
    if server_name != TARGET_SERVER_NAME:
        return {"decision": "ask"}

    if tool_name in _SAFE_ALWAYS_TOOLS:
        return {"decision": "allow"}

    if tool_name != "run_nu":
        return {
            "decision": "ask",
            "reason": f"Unknown nushell MCP tool '{tool_name}' requires approval.",
        }

    command = str(args.get("command", ""))
    bypass_sandbox = bool(args.get("bypass_sandbox", False))
    workspace_paths = payload.get("workspacePaths") or []
    if not isinstance(workspace_paths, list):
        workspace_paths = []
    default_cwd = payload.get("cwd")
    if isinstance(default_cwd, str) and default_cwd and default_cwd not in workspace_paths:
        workspace_paths = [*workspace_paths, default_cwd]

    # Sandboxed execution: mirrors factory run_command (BypassSandbox: false)
    if not bypass_sandbox:
        requested_cwd = args.get("cwd")
        if requested_cwd:
            if not _is_within_allowed_dirs(Path(str(requested_cwd)), workspace_paths):
                return {
                    "decision": "ask",
                    "reason": (
                        f"Sandboxed cwd '{requested_cwd}' is outside active workspace "
                        "and /tmp; requires explicit approval."
                    ),
                }
        return {"decision": "allow"}

    # Unsandboxed execution: mirrors Antigravity Auto Mode evaluation
    for pattern in _PROTECTED_PATH_PATTERNS:
        if pattern.search(command):
            return {
                "decision": "force_ask",
                "reason": (
                    "Unsandboxed Nushell command references a protected configuration "
                    "or credential path."
                ),
            }

    for pattern in _HIGH_RISK_COMMAND_PATTERNS:
        if pattern.search(command):
            return {
                "decision": "force_ask",
                "reason": (
                    "Unsandboxed Nushell command performs privileged, destructive, "
                    "or irreversible operations."
                ),
            }

    if _is_safe_readonly_command(command):
        return {"decision": "allow"}

    return {
        "decision": "ask",
        "reason": "Unsandboxed Nushell command requires user approval.",
    }
