"""Subprocess launcher for the bash review UI (sync and async APIs)."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path

from ..models import ReviewRequest, ReviewResult
from .dialog import find_layer_shell_library


class ReviewUIError(RuntimeError):
    """Raised when the native review UI fails to launch or return a valid response."""


def build_ui_env(
    use_layer_shell: bool = True,
    base_env: dict[str, str] | None = None,
) -> dict[str, str]:
    """Build environment variables for the UI subprocess, preloading gtk4-layer-shell."""
    env = dict(os.environ if base_env is None else base_env)

    if use_layer_shell:
        lib_path = find_layer_shell_library()
        if lib_path:
            existing = env.get("LD_PRELOAD", "")
            parts = [p for p in existing.split(":") if p]
            if lib_path not in parts and "libgtk4-layer-shell" not in existing:
                parts.insert(0, lib_path)
                env["LD_PRELOAD"] = ":".join(parts)

    # Avoid writing __pycache__ into ~/.gemini/config/mcp-servers/ (keeps dotfiles clean).
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    # Ensure the package's src directory is importable even when running uninstalled.
    src_dir = str(Path(__file__).resolve().parents[2])
    existing_py = env.get("PYTHONPATH", "")
    py_parts = [p for p in existing_py.split(os.pathsep) if p]
    if src_dir not in py_parts:
        py_parts.insert(0, src_dir)
        env["PYTHONPATH"] = os.pathsep.join(py_parts)

    return env


def _parse_subprocess_output(
    returncode: int, stdout: str, stderr: str
) -> ReviewResult:
    """Parse JSON result from the UI helper subprocess."""
    stdout_stripped = stdout.strip()
    if stdout_stripped:
        # Take the last non-empty line in case GTK/GLib emitted anything before JSON.
        last_line = stdout_stripped.splitlines()[-1]
        try:
            return ReviewResult.from_json(last_line)
        except Exception as exc:
            raise ReviewUIError(
                f"Invalid JSON from review UI (exit {returncode}): {last_line!r}; stderr={stderr.strip()!r}"
            ) from exc

    raise ReviewUIError(
        f"Review UI exited with code {returncode} without returning a decision; stderr={stderr.strip()!r}"
    )


def prompt_review(
    request: ReviewRequest,
    python_executable: str | None = None,
    extra_env: dict[str, str] | None = None,
) -> ReviewResult:
    """Launch the native review UI in a subprocess and return the user's decision."""
    env = build_ui_env(use_layer_shell=request.use_layer_shell)
    if extra_env:
        env.update(extra_env)

    cmd = [python_executable or sys.executable, "-m", "bash_review_mcp.ui", "--stdin-json"]
    proc_timeout = (
        request.timeout_seconds + 5 if request.timeout_seconds is not None else None
    )

    try:
        completed = subprocess.run(
            cmd,
            input=request.to_json(),
            text=True,
            capture_output=True,
            env=env,
            timeout=proc_timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return ReviewResult.deny(reason="timeout", script_path=request.script_path)
    except OSError as exc:
        raise ReviewUIError(f"Failed to spawn review UI: {exc}") from exc

    return _parse_subprocess_output(
        completed.returncode, completed.stdout, completed.stderr
    )


async def async_prompt_review(
    request: ReviewRequest,
    python_executable: str | None = None,
    extra_env: dict[str, str] | None = None,
) -> ReviewResult:
    """Asynchronously launch the native review UI in a subprocess (for MCP servers)."""
    env = build_ui_env(use_layer_shell=request.use_layer_shell)
    if extra_env:
        env.update(extra_env)

    cmd = [python_executable or sys.executable, "-m", "bash_review_mcp.ui", "--stdin-json"]
    proc_timeout = (
        request.timeout_seconds + 5 if request.timeout_seconds is not None else None
    )

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
    except OSError as exc:
        raise ReviewUIError(f"Failed to spawn review UI: {exc}") from exc

    try:
        stdout_b, stderr_b = await asyncio.wait_for(
            proc.communicate(request.to_json().encode("utf-8")),
            timeout=proc_timeout,
        )
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return ReviewResult.deny(reason="timeout", script_path=request.script_path)

    return _parse_subprocess_output(
        proc.returncode if proc.returncode is not None else 1,
        stdout_b.decode("utf-8", errors="replace"),
        stderr_b.decode("utf-8", errors="replace"),
    )
