"""Subprocess and background task manager for Nushell MCP execution.

Replicates Antigravity's factory `run_command` + `manage_task` lifecycle:
- Synchronous wait up to `wait_ms_before_async`, then auto-backgrounding
- Explicit daemon mode (`is_daemon=True`)
- Combined stdout/stderr streaming to both an in-memory tail buffer and a
  per-task log file under `/tmp/nushell-mcp-logs/`
- Output truncation at 32 KiB with pointer to the full log file
- Process-group isolation (`start_new_session=True`) for clean cancellation
"""

from __future__ import annotations

import atexit
import os
import signal
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .sandbox import (
    BWRAP_BIN,
    NU_BIN,
    SANDBOX_FAILURE_HINT,
    build_bwrap_argv,
    build_nu_argv,
    looks_like_sandbox_error,
)

MAX_INLINE_BYTES = 32 * 1024
DEFAULT_WAIT_MS = 5000
MIN_WAIT_MS = 500
MAX_WAIT_MS = 30000
LOG_DIR = Path("/tmp/nushell-mcp-logs")


@dataclass
class TaskRecord:
    task_id: str
    command: str
    tool_summary: str
    cwd: Path
    sandboxed: bool
    is_daemon: bool
    log_path: Path
    started_at: float
    process: subprocess.Popen[bytes]
    timeout_seconds: int | None = None
    finished_at: float | None = None
    exit_code: int | None = None
    timed_out: bool = False
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _tail_chunks: deque[bytes] = field(default_factory=deque)
    _tail_bytes: int = 0
    _total_bytes: int = 0
    _done_event: threading.Event = field(default_factory=threading.Event)

    def append_output(self, chunk: bytes) -> None:
        with self._lock:
            self._total_bytes += len(chunk)
            self._tail_chunks.append(chunk)
            self._tail_bytes += len(chunk)
            while self._tail_bytes > MAX_INLINE_BYTES and len(self._tail_chunks) > 1:
                dropped = self._tail_chunks.popleft()
                self._tail_bytes -= len(dropped)

    def snapshot_output(self) -> tuple[str, bool, int]:
        with self._lock:
            raw = b"".join(self._tail_chunks)
            truncated = self._total_bytes > len(raw) or len(raw) > MAX_INLINE_BYTES
            if len(raw) > MAX_INLINE_BYTES:
                raw = raw[-MAX_INLINE_BYTES:]
            return raw.decode("utf-8", errors="replace"), truncated, self._total_bytes

    @property
    def status(self) -> str:
        if self.timed_out:
            return "timed_out"
        if self.exit_code is None:
            return "running"
        return "exited"

    @property
    def elapsed_seconds(self) -> float:
        end = self.finished_at if self.finished_at is not None else time.monotonic()
        return round(max(0.0, end - self.started_at), 3)


def _terminate_process_group(proc: subprocess.Popen[bytes], grace_s: float = 1.5) -> None:
    if proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    except PermissionError:
        proc.terminate()

    deadline = time.monotonic() + grace_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return
        time.sleep(0.05)

    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        return
    except PermissionError:
        proc.kill()


class TaskManager:
    """Manages synchronous and backgrounded Nushell command executions."""

    def __init__(
        self,
        *,
        default_cwd: Path | None = None,
        nu_bin: str = NU_BIN,
        bwrap_bin: str = BWRAP_BIN,
        log_dir: Path = LOG_DIR,
    ) -> None:
        self._default_cwd = (default_cwd or Path.cwd()).resolve()
        self._nu_bin = nu_bin
        self._bwrap_bin = bwrap_bin
        self._log_dir = log_dir
        self._lock = threading.Lock()
        self._counter = 0
        self._tasks: dict[str, TaskRecord] = {}
        atexit.register(self.shutdown)

    def _next_id(self) -> str:
        with self._lock:
            self._counter += 1
            return f"nu-{self._counter}"

    def _reader_loop(self, task: TaskRecord) -> None:
        assert task.process.stdout is not None
        try:
            with task.log_path.open("wb") as log_file:
                while True:
                    chunk = task.process.stdout.read(4096)
                    if not chunk:
                        break
                    log_file.write(chunk)
                    log_file.flush()
                    task.append_output(chunk)
        except OSError:
            pass
        finally:
            code = task.process.wait()
            task.exit_code = code
            task.finished_at = time.monotonic()
            task._done_event.set()

    def _timeout_watcher(self, task: TaskRecord, timeout_seconds: int) -> None:
        if task._done_event.wait(timeout=timeout_seconds):
            return
        if task.process.poll() is None:
            task.timed_out = True
            _terminate_process_group(task.process)

    def run_nu(
        self,
        *,
        command: str,
        tool_summary: str,
        wait_ms_before_async: int = DEFAULT_WAIT_MS,
        bypass_sandbox: bool = False,
        is_daemon: bool = False,
        cwd: str | None = None,
        timeout_seconds: int | None = None,
    ) -> dict[str, Any]:
        target_cwd = Path(cwd).expanduser().resolve() if cwd else self._default_cwd
        if not target_cwd.is_dir():
            return {
                "status": "error",
                "error": f"Working directory does not exist: {target_cwd}",
                "cwd": str(target_cwd),
            }

        sandboxed = not bypass_sandbox
        if sandboxed:
            argv = build_bwrap_argv(
                command,
                target_cwd,
                nu_bin=self._nu_bin,
                bwrap_bin=self._bwrap_bin,
            )
            popen_cwd = str(target_cwd)
        else:
            argv = build_nu_argv(command, nu_bin=self._nu_bin)
            popen_cwd = str(target_cwd)

        self._log_dir.mkdir(parents=True, exist_ok=True)
        task_id = self._next_id()
        log_path = self._log_dir / f"{task_id}-{os.getpid()}.log"

        try:
            proc = subprocess.Popen(
                argv,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                cwd=popen_cwd,
                start_new_session=True,
            )
        except OSError as exc:
            return {
                "status": "error",
                "error": f"Failed to launch Nushell process: {exc}",
                "sandboxed": sandboxed,
                "cwd": str(target_cwd),
            }

        task = TaskRecord(
            task_id=task_id,
            command=command,
            tool_summary=tool_summary,
            cwd=target_cwd,
            sandboxed=sandboxed,
            is_daemon=is_daemon,
            log_path=log_path,
            started_at=time.monotonic(),
            process=proc,
            timeout_seconds=timeout_seconds,
        )
        with self._lock:
            self._tasks[task_id] = task

        reader = threading.Thread(
            target=self._reader_loop, args=(task,), name=f"reader-{task_id}", daemon=True
        )
        reader.start()

        if timeout_seconds is not None and not is_daemon:
            watcher = threading.Thread(
                target=self._timeout_watcher,
                args=(task, timeout_seconds),
                name=f"timeout-{task_id}",
                daemon=True,
            )
            watcher.start()

        clamped_wait_ms = max(MIN_WAIT_MS, min(MAX_WAIT_MS, int(wait_ms_before_async)))
        wait_s = min(clamped_wait_ms, 500) / 1000.0 if is_daemon else clamped_wait_ms / 1000.0

        finished = task._done_event.wait(timeout=wait_s)
        output, truncated, total_bytes = task.snapshot_output()

        result: dict[str, Any] = {
            "task_id": task.task_id,
            "tool_summary": task.tool_summary,
            "status": task.status,
            "sandboxed": task.sandboxed,
            "is_daemon": task.is_daemon,
            "cwd": str(task.cwd),
            "elapsed_seconds": task.elapsed_seconds,
            "output": output,
        }

        if truncated:
            result["output_truncated"] = True
            result["total_output_bytes"] = total_bytes
            result["log_path"] = str(task.log_path)

        if finished:
            result["exit_code"] = task.exit_code
            if task.timed_out:
                result["timed_out"] = True
            if task.sandboxed and task.exit_code is not None and task.exit_code != 0:
                if looks_like_sandbox_error(output, task.exit_code):
                    result["sandbox_hint"] = SANDBOX_FAILURE_HINT
        else:
            result["backgrounded"] = True
            result["log_path"] = str(task.log_path)
            result["note"] = (
                f"Command is still running in the background as task '{task.task_id}'. "
                "Use manage_nu_task with action='status', 'send_input', or 'kill'."
            )

        return result

    def list_tasks(self) -> dict[str, Any]:
        with self._lock:
            tasks = list(self._tasks.values())
        return {
            "tasks": [
                {
                    "task_id": t.task_id,
                    "tool_summary": t.tool_summary,
                    "status": t.status,
                    "exit_code": t.exit_code,
                    "sandboxed": t.sandboxed,
                    "is_daemon": t.is_daemon,
                    "cwd": str(t.cwd),
                    "elapsed_seconds": t.elapsed_seconds,
                }
                for t in tasks
            ]
        }

    def task_status(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            task = self._tasks.get(task_id)
        if task is None:
            return {"error": f"Unknown task_id: {task_id}"}
        output, truncated, total_bytes = task.snapshot_output()
        res: dict[str, Any] = {
            "task_id": task.task_id,
            "tool_summary": task.tool_summary,
            "status": task.status,
            "exit_code": task.exit_code,
            "timed_out": task.timed_out,
            "sandboxed": task.sandboxed,
            "is_daemon": task.is_daemon,
            "cwd": str(task.cwd),
            "elapsed_seconds": task.elapsed_seconds,
            "output": output,
            "log_path": str(task.log_path),
        }
        if truncated:
            res["output_truncated"] = True
            res["total_output_bytes"] = total_bytes
        if task.sandboxed and task.exit_code is not None and task.exit_code != 0:
            if looks_like_sandbox_error(output, task.exit_code):
                res["sandbox_hint"] = SANDBOX_FAILURE_HINT
        return res

    def send_input(self, task_id: str, text: str) -> dict[str, Any]:
        with self._lock:
            task = self._tasks.get(task_id)
        if task is None:
            return {"error": f"Unknown task_id: {task_id}"}
        if task.process.poll() is not None:
            return {
                "error": f"Task '{task_id}' has already exited with code {task.exit_code}."
            }
        if task.process.stdin is None:
            return {"error": f"Task '{task_id}' stdin is closed."}
        try:
            task.process.stdin.write(text.encode("utf-8"))
            task.process.stdin.flush()
        except OSError as exc:
            return {"error": f"Failed to write to stdin of '{task_id}': {exc}"}
        return {"task_id": task_id, "status": "input_sent", "bytes_written": len(text.encode("utf-8"))}

    def kill_task(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            task = self._tasks.get(task_id)
        if task is None:
            return {"error": f"Unknown task_id: {task_id}"}
        if task.process.poll() is not None:
            return {
                "task_id": task_id,
                "status": "already_exited",
                "exit_code": task.exit_code,
            }
        _terminate_process_group(task.process)
        task._done_event.wait(timeout=2.0)
        return {
            "task_id": task_id,
            "status": "killed",
            "exit_code": task.exit_code,
        }

    def shutdown(self) -> None:
        with self._lock:
            tasks = list(self._tasks.values())
        for task in tasks:
            if task.process.poll() is None:
                _terminate_process_group(task.process, grace_s=0.5)
