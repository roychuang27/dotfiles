"""CLI entrypoint for the bash-review-mcp native script inspection pop-up."""

from __future__ import annotations

import argparse
import os
import sys
from typing import Sequence

from ..models import ReviewRequest, VALID_RISK_LEVELS
from .dialog import find_layer_shell_library, show_review_dialog


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bash-review-ui",
        description="Display a native pop-up to inspect a command script before execution.",
    )
    parser.add_argument(
        "--stdin-json",
        action="store_true",
        help="Read ReviewRequest JSON from stdin and print ReviewResult JSON to stdout.",
    )
    parser.add_argument(
        "-f",
        "--file",
        dest="script_path",
        help="Path to the script file (e.g. commands.sh) to display for inspection.",
    )
    parser.add_argument(
        "-c",
        "--command",
        help="Inline command string to display (used if --file is not provided).",
    )
    parser.add_argument("--cwd", help="Working directory where the script will run.")
    parser.add_argument("--reason", help="Optional explanation for why the script is needed.")
    parser.add_argument(
        "--title",
        default="Review Command Script",
        help="Dialog title (default: 'Review Command Script').",
    )
    parser.add_argument(
        "--risk",
        choices=VALID_RISK_LEVELS,
        default=None,
        help="Optional risk badge level (low, medium, high).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=None,
        help="Optional auto-close timeout in seconds.",
    )
    parser.add_argument(
        "--no-layer-shell",
        action="store_true",
        help="Disable Wayland wlr-layer-shell overlay and use a standard window.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the result as JSON.",
    )
    return parser


def _ensure_layer_shell_preload(use_layer_shell: bool) -> None:
    """Re-exec with LD_PRELOAD when invoked directly on Wayland if needed."""
    if not use_layer_shell or os.environ.get("_BASH_REVIEW_PRELOADED") == "1":
        return
    if "libgtk4-layer-shell" in os.environ.get("LD_PRELOAD", ""):
        return
    lib_path = find_layer_shell_library()
    if not lib_path:
        return

    env = dict(os.environ)
    existing = env.get("LD_PRELOAD", "")
    env["LD_PRELOAD"] = f"{lib_path}:{existing}" if existing else lib_path
    env["_BASH_REVIEW_PRELOADED"] = "1"
    os.execve(
        sys.executable,
        [sys.executable, "-m", "bash_review_mcp.ui", *sys.argv[1:]],
        env,
    )


def parse_request_from_args(
    args: argparse.Namespace, stdin_text: str | None = None
) -> ReviewRequest:
    if args.stdin_json:
        raw = sys.stdin.read() if stdin_text is None else stdin_text
        return ReviewRequest.from_json(raw)

    if not args.script_path and not args.command:
        raise ValueError("Either --stdin-json, --file, or --command must be provided.")

    return ReviewRequest(
        script_path=args.script_path,
        command=args.command,
        cwd=args.cwd,
        reason=args.reason,
        title=args.title,
        risk_level=args.risk,
        timeout_seconds=args.timeout,
        use_layer_shell=not args.no_layer_shell,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.stdin_json:
        request = parse_request_from_args(args)
    else:
        try:
            request = parse_request_from_args(args)
        except ValueError as exc:
            parser.error(str(exc))

    if not args.stdin_json:
        _ensure_layer_shell_preload(request.use_layer_shell)

    result = show_review_dialog(request)

    if args.stdin_json or args.json:
        print(result.to_json(), flush=True)
    else:
        fb = f" — {result.feedback}" if result.feedback else ""
        print(f"{result.decision} ({result.reason}){fb}", flush=True)

    return 0 if result.approved else 1


if __name__ == "__main__":
    raise SystemExit(main())
