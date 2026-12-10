# bash-review-mcp

Native human-in-the-loop script review pop-up UI & MCP server for commands that require human review on Linux/Wayland.

## Pipeline

1. Agent writes the exact commands to a script file (preferring Nushell `.nu` scripts such as `commands.nu`, or `.sh` when POSIX shell is required).
2. Before executing a script that will be blocked/prompted by Antigravity's approval system (e.g. `BypassSandbox: true`, `pkexec`, or privileged/mutating scripts), the agent calls `inspect_command_script(script_path, ...)`.
3. The native Wayland pop-up displays the exact script byte-for-byte with **Deny** (`Esc`, focused by default) and **Approve** (`Ctrl+Enter`) buttons, plus an optional feedback text box for notes to the agent.
4. If the user clicks **Deny** (`approved: false`), the agent **must not** execute the script and instead reads any `feedback` note and revises/asks before retrying. If **Approve** (`approved: true`), the agent proceeds to execute the script.

## Quick Test (Nushell)

```nu
"#!/usr/bin/env nu\nprint 'Hello from commands.nu'\n" | save -f /tmp/commands.nu

with-env { PYTHONPATH: "/home/roychuang/Vibe/bash-review-mcp/src" } {
    python3 -B -m bash_review_mcp.ui --file /tmp/commands.nu --cwd "/home/roychuang/Vibe" --reason "Test Approve/Deny pop-up" --risk medium --json
}
```
