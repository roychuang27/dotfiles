# nushell-mcp

Custom pure-stdlib Python MCP stdio server that makes Nushell command execution
resemble Antigravity's factory `run_command` + `manage_task` tools, paired with
an Antigravity `PreToolUse` hook that mirrors Auto Mode.

## Components

- `run_mcp.py` — MCP stdio server exposing:
  - `run_nu` — Stateless `nu -n -c` execution inside a `bwrap` sandbox by default (`bypass_sandbox: false`), with `wait_ms_before_async` auto-backgrounding, `is_daemon`, `timeout_seconds`, 32 KiB inline output truncation + log file, and sandbox failure hints.
  - `manage_nu_task` — `list`, `status`, `send_input`, and `kill` for backgrounded/daemon tasks.
  - `list_commands` — Native Nushell command discovery.
  - `command_help` — Native Nushell `help <name>` lookup.
- `pre_tool_use_hook.py` — Antigravity `PreToolUse` hook (`~/.gemini/config/hooks.json`) that:
  - Passes through (`{}`) all non-`nushell` MCP calls.
  - Auto-allows `list_commands`, `command_help`, `manage_nu_task`, and sandboxed `run_nu` inside active workspace/`/tmp`.
  - Evaluates `bypass_sandbox: true` calls: `force_ask` on protected paths or privileged/destructive commands, `allow` on safe read-only host inspection, `ask` on everything else.
