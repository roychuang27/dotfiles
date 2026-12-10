#!/usr/bin/env python3
"""Antigravity PreToolUse hook implementing Auto-mode policy for nushell MCP.

Reads the Antigravity hook JSON payload from stdin and writes a valid JSON
decision object to stdout:
- `{}` (passthrough) for non-nushell MCP tools
- `{"decision": "allow"}` for sandboxed workspace runs and safe read-only tools
- `{"decision": "force_ask", "reason": ...}` for protected paths / risky unsandboxed ops
- `{"decision": "ask", "reason": ...}` for general unsandboxed commands
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True

SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from nushell_mcp.policy import evaluate_pre_tool_use


def main() -> int:
    raw = sys.stdin.read()
    if not raw.strip():
        sys.stdout.write(json.dumps({"decision": "ask"}) + "\n")
        return 0
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        sys.stdout.write(
            json.dumps(
                {
                    "decision": "ask",
                    "reason": "Failed to parse PreToolUse hook payload; falling back to ask.",
                }
            )
            + "\n"
        )
        return 0

    if not isinstance(payload, dict):
        sys.stdout.write(json.dumps({"decision": "ask"}) + "\n")
        return 0

    decision = evaluate_pre_tool_use(payload)
    sys.stdout.write(json.dumps(decision) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
