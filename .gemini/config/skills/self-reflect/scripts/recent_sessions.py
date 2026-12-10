#!/usr/bin/env python3
"""Summarize recent Antigravity conversation transcripts for self-reflection.

Reads compact transcript.jsonl files under ~/.gemini/antigravity-cli/brain/
and prints a concise digest of user requests, tool errors, and edited files.
Skips internal Hindsight LLM-provider transcripts by default.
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

INTERNAL_MARKERS = (
    "You keep a long-term memory",
    "Extract SIGNIFICANT facts",
    "Reply with the single word OK",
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


def is_internal_transcript(user_msgs: list[str]) -> bool:
    if not user_msgs:
        return False
    first = user_msgs[0]
    return any(marker in first for marker in INTERNAL_MARKERS)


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
            if tool_name in ("edit_file", "write_file", "edit", "write"):
                args = rec.get("args") or rec.get("arguments") or rec.get("input") or {}
                if isinstance(args, dict):
                    p = args.get("Path") or args.get("path")
                    if p:
                        p_str = str(p)
                        if p_str not in edited_files:
                            edited_files.append(p_str)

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
        "is_internal": is_internal_transcript(user_msgs),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Digest recent AGY transcripts.")
    parser.add_argument(
        "--limit", type=int, default=8, help="Number of recent sessions (default 8)"
    )
    parser.add_argument("--session", type=str, default="", help="Specific conversation ID")
    parser.add_argument(
        "--include-internal",
        action="store_true",
        help="Include internal Hindsight LLM-provider transcripts",
    )
    args = parser.parse_args()

    if not BRAIN_DIR.exists():
        print(f"No brain directory found at {BRAIN_DIR}")
        return

    if args.session:
        candidates = [
            BRAIN_DIR / args.session / ".system_generated" / "logs" / "transcript.jsonl"
        ]
        candidates = [p for p in candidates if p.exists()]
    else:
        candidates = sorted(
            BRAIN_DIR.glob("*/.system_generated/logs/transcript.jsonl"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )

    if not candidates:
        print("No transcripts found.")
        return

    shown = 0
    limit = max(1, args.limit)
    for path in candidates:
        info = summarize_transcript(path)
        if not args.session and not args.include_internal and info["is_internal"]:
            continue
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
        shown += 1
        if not args.session and shown >= limit:
            break

    if shown == 0:
        print("No matching user transcripts found.")


if __name__ == "__main__":
    main()
