"""Module entrypoint: `python3 -m bash_review_mcp` runs the MCP stdio server."""

from .server import main

if __name__ == "__main__":
    raise SystemExit(main())
