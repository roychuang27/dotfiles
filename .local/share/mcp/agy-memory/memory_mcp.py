#!/usr/bin/env python3
"""Lightweight zero-dependency SQLite FTS5 Memory MCP server for Antigravity.

Exposes persistent cross-session memory tools over MCP stdio (JSON-RPC 2.0):
  - memory_save   : Save or update a memory entry (upserts by title).
  - memory_search : Full-text (FTS5) search across memories.
  - memory_list   : List recent memories, optionally filtered by tag or scope.
  - memory_delete : Delete a memory entry by numeric ID.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_PATH = Path(
    os.environ.get(
        "AGY_MEMORY_DB",
        str(Path(__file__).resolve().parent / "memory.db"),
    )
)

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "agy-memory", "version": "1.0.0"}

TOOLS = [
    {
        "name": "memory_save",
        "description": (
            "Save or update a persistent memory/lesson in the local SQLite FTS5 "
            "store. Upserts by exact title so repeated lessons update cleanly "
            "instead of creating duplicates."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Short, descriptive title (unique key for upsert).",
                },
                "content": {
                    "type": "string",
                    "description": "Concise lesson, fix, preference, or fact to remember.",
                },
                "tags": {
                    "type": "string",
                    "description": "Comma-separated tags (e.g. 'mangowm,wayland,config').",
                    "default": "",
                },
                "scope": {
                    "type": "string",
                    "description": "Scope such as 'global' or a project/repo name.",
                    "default": "global",
                },
            },
            "required": ["title", "content"],
        },
    },
    {
        "name": "memory_search",
        "description": (
            "Full-text search (SQLite FTS5) over saved cross-session memories "
            "by keywords, error messages, tool names, or tags."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search keywords (e.g. 'mangowm window_rule').",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results to return (default 10).",
                    "default": 10,
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "memory_list",
        "description": "List recent persistent memories, optionally filtered by tag or scope.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tag": {
                    "type": "string",
                    "description": "Optional substring filter on tags.",
                    "default": "",
                },
                "scope": {
                    "type": "string",
                    "description": "Optional exact filter on scope.",
                    "default": "",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum entries to return (default 20).",
                    "default": 20,
                },
            },
        },
    },
    {
        "name": "memory_delete",
        "description": "Delete an outdated or incorrect memory entry by its numeric ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {
                    "type": "integer",
                    "description": "Numeric ID of the memory entry to delete.",
                },
            },
            "required": ["id"],
        },
    },
]


def init_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL UNIQUE,
            content TEXT NOT NULL,
            tags TEXT NOT NULL DEFAULT '',
            scope TEXT NOT NULL DEFAULT 'global',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
            title, content, tags, scope,
            content='memories', content_rowid='id'
        );

        CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
            INSERT INTO memories_fts(rowid, title, content, tags, scope)
            VALUES (new.id, new.title, new.content, new.tags, new.scope);
        END;

        CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
            INSERT INTO memories_fts(memories_fts, rowid, title, content, tags, scope)
            VALUES ('delete', old.id, old.title, old.content, old.tags, old.scope);
        END;

        CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN
            INSERT INTO memories_fts(memories_fts, rowid, title, content, tags, scope)
            VALUES ('delete', old.id, old.title, old.content, old.tags, old.scope);
            INSERT INTO memories_fts(rowid, title, content, tags, scope)
            VALUES (new.id, new.title, new.content, new.tags, new.scope);
        END;
        """
    )
    conn.commit()
    return conn


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def format_rows(rows: list[sqlite3.Row]) -> str:
    if not rows:
        return "No matching memories found."
    parts: list[str] = []
    for r in rows:
        tag_str = f" | tags: {r['tags']}" if r["tags"] else ""
        parts.append(
            f"[#{r['id']}] {r['title']} (scope: {r['scope']}{tag_str}, updated: {r['updated_at']})\n"
            f"{r['content']}"
        )
    return "\n\n---\n\n".join(parts)


def build_fts_query(raw: str) -> str:
    tokens = [t.strip().replace('"', "") for t in raw.split() if t.strip()]
    if not tokens:
        return ""
    return " OR ".join(f'"{t}"*' for t in tokens)


def call_tool(conn: sqlite3.Connection, name: str, args: dict[str, Any]) -> str:
    if name == "memory_save":
        title = str(args["title"]).strip()
        content = str(args["content"]).strip()
        tags = str(args.get("tags", "")).strip()
        scope = str(args.get("scope", "global")).strip() or "global"
        ts = now_iso()
        conn.execute(
            """
            INSERT INTO memories (title, content, tags, scope, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(title) DO UPDATE SET
                content = excluded.content,
                tags = excluded.tags,
                scope = excluded.scope,
                updated_at = excluded.updated_at
            """,
            (title, content, tags, scope, ts, ts),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, title, updated_at FROM memories WHERE title = ?", (title,)
        ).fetchone()
        return f"Saved memory #{row['id']}: {row['title']} ({row['updated_at']})"

    if name == "memory_search":
        raw_q = str(args.get("query", "")).strip()
        limit = max(1, min(50, int(args.get("limit", 10))))
        fts_q = build_fts_query(raw_q)
        if not fts_q:
            return "Empty query."
        rows = conn.execute(
            """
            SELECT m.id, m.title, m.content, m.tags, m.scope, m.updated_at
            FROM memories_fts f
            JOIN memories m ON m.id = f.rowid
            WHERE memories_fts MATCH ?
            ORDER BY bm25(memories_fts), m.updated_at DESC
            LIMIT ?
            """,
            (fts_q, limit),
        ).fetchall()
        return format_rows(rows)

    if name == "memory_list":
        tag = str(args.get("tag", "")).strip()
        scope = str(args.get("scope", "")).strip()
        limit = max(1, min(100, int(args.get("limit", 20))))
        clauses = []
        params: list[Any] = []
        if tag:
            clauses.append("tags LIKE ?")
            params.append(f"%{tag}%")
        if scope:
            clauses.append("scope = ?")
            params.append(scope)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        rows = conn.execute(
            f"""
            SELECT id, title, content, tags, scope, updated_at
            FROM memories
            {where}
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
        return format_rows(rows)

    if name == "memory_delete":
        mem_id = int(args["id"])
        cur = conn.execute("DELETE FROM memories WHERE id = ?", (mem_id,))
        conn.commit()
        if cur.rowcount == 0:
            return f"Memory #{mem_id} not found."
        return f"Deleted memory #{mem_id}."

    raise ValueError(f"Unknown tool: {name}")


def send(msg: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def main() -> None:
    conn = init_db()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue

        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if req_id is None:
            continue

        try:
            if method == "initialize":
                client_proto = params.get("protocolVersion", PROTOCOL_VERSION)
                result: Any = {
                    "protocolVersion": client_proto,
                    "capabilities": {"tools": {}},
                    "serverInfo": SERVER_INFO,
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                tool_name = params.get("name", "")
                tool_args = params.get("arguments") or {}
                text = call_tool(conn, tool_name, tool_args)
                result = {"content": [{"type": "text", "text": text}]}
            else:
                send(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32601, "message": f"Method not found: {method}"},
                    }
                )
                continue

            send({"jsonrpc": "2.0", "id": req_id, "result": result})
        except Exception as exc:
            send(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32000, "message": str(exc)},
                }
            )


if __name__ == "__main__":
    main()
