#!/usr/bin/env python3
"""Standalone launcher for the sandboxed nushell MCP stdio server."""

from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True

SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from nushell_mcp.server import main

if __name__ == "__main__":
    raise SystemExit(main())
