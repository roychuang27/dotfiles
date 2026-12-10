#!/usr/bin/env python3
"""Summarize recent Antigravity conversation transcripts for self-reflection.

Reads compact transcript.jsonl files under ~/.gemini/antigravity-cli/brain/
and prints a concise digest of user requests, tool errors, and edited files.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BRAIN_DIR = Path(
    os.environ.get(
        "AGY_BRAIN_DIR",
        os.path.expanduser("~/.gemini/antigravity-cli/brain"),
    )
)


def extract_text(obj: Any) -> str:
    if isinstance(obj, str):
        return obj
    if isinstance(obj, list):
        return " ".join(extract_text(x) for x in obj)
    if isinstance(obj, dict):
        for key in ("text", "content", "message", "user_request", "prompt"):
            if key in obj and isinstance(obj[key], (str, list, dict)):
                return extract_text(obj[key])
    return ""


def summarize_transcript(path: Path, max_chars: int = 240) -> dict[str, Any]:
    conv_id = path.parent.parent.parent.name
    mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).strftime(
        "%Y-%m-%d %H:%M UTC"
    )
    user_msgs: list[str] = []
    errors: list[str] = []
    edited_files: list[str] = []

    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue

            role = str(rec.get("role", rec.get("type", ""))).lower()
            if "user" in role:
                txt = " ".join(extract_text(rec).split())
                if txt:
                    user_msgs.append(txt[:max_chars])

            # Capture edited/written file paths
            raw = json.dumps(rec, ensure_ascii=False)
            tool_name = str(rec.get("tool", rec.get("name", ""))).lower()
            if tool_name in ("edit_file", "write_file"):
                args = rec.get("args") or rec.get("arguments") or rec.get("input") or {}
                if isinstance(args, dict) and args.get("Path"):
                    p = str(args["Path"])
                    if p not in edited_files:
                        edited_files.append(p)

            # Capture error snippets
            if rec.get("error") or '"error":' in raw[:200] or "Permission denied" in raw:
                err_txt = str(rec.get("error") or extract_text(rec) or raw)
                err_txt = " ".join(err_txt.split())[:max_chars]
                if err_txt and err_txt not in errors:
                    errors.append(err_txt)

    return {
        "conversation_id": conv_id,
        "updated": mtime,
        "user_messages": user_msgs[-12:],
        "edited_files": edited_files[:15],
        "errors": errors[:10],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Digest recent AGY transcripts.")
    parser.add_argument("--limit", type=int, default=5, help="Number of recent sessions (default 5)")
    parser.add_argument("--session", type=str, default="", help="Specific conversation ID")
    args = parser.parse_args()

    if not BRAIN_DIR.exists():
        print(f"No brain directory found at {BRAIN_DIR}")
        return

    if args.session:
        candidates = [BRAIN_DIR / args.session / ".system_generated" / "logs" / "transcript.jsonl"]
        candidates = [p for p in candidates if p.exists()]
    else:
        candidates = sorted(
            BRAIN_DIR.glob("*/.system_generated/logs/transcript.jsonl"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )[: max(1, args.limit)]

    if not candidates:
        print("No transcripts found.")
        return

    for path in candidates:
        info = summarize_transcript(path)
        print(f"=== Session {info['conversation_id']} ({info['updated']}) ===")
        if info["user_messages"]:
            print("User messages:")
            for m in info["user_messages"]:
                print(f"  - {m}")
        if info["edited_files"]:
            print("Edited files:")
            for f in info["edited_files"]:
                print(f"  - {f}")
        if info["errors"]:
            print("Errors / friction:")
            for e in info["errors"]:
                print(f"  - {e}")
        print()


if __name__ == "__main__":
    main()
