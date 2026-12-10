"""Bubblewrap (bwrap) sandboxing for Nushell command execution.

Mirrors Antigravity's factory `run_command` Linux sandbox:
- Full namespace isolation (--unshare-all: user, mount, PID, IPC, UTS, net)
- Read-only system directories (/usr, /bin, /sbin, /lib, /lib64, /etc)
- Ephemeral tmpfs over $HOME so sensitive dirs (~/.ssh, ~/.config, ~/.gnupg,
  ~/.aws, ~/.gemini/antigravity-cli/settings.json, etc.) are invisible
- Read-write bind mounts for the active workspace (cwd), /tmp, and
  Antigravity's brain/artifact directory
"""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Sequence

NU_BIN = shutil.which("nu") or "/usr/bin/nu"
BWRAP_BIN = shutil.which("bwrap") or "/usr/bin/bwrap"

_RO_SYSTEM_PATHS = (
    "/usr",
    "/bin",
    "/sbin",
    "/lib",
    "/lib64",
    "/etc",
)

_SANDBOX_ERROR_PATTERNS = (
    re.compile(r"Permission denied", re.IGNORECASE),
    re.compile(r"Read-only file system", re.IGNORECASE),
    re.compile(r"Operation not permitted", re.IGNORECASE),
    re.compile(r"Network is unreachable", re.IGNORECASE),
    re.compile(r"Temporary failure in name resolution", re.IGNORECASE),
    re.compile(r"Could not resolve host", re.IGNORECASE),
    re.compile(r"Failed to resolve", re.IGNORECASE),
    re.compile(r"dns error", re.IGNORECASE),
    re.compile(r"No route to host", re.IGNORECASE),
    re.compile(r"Cannot assign requested address", re.IGNORECASE),
    re.compile(r"No such file or directory", re.IGNORECASE),
    re.compile(r"nu::shell::io::(file_not_found|permission_denied|access_denied)", re.IGNORECASE),
    re.compile(r"nu::shell::network", re.IGNORECASE),
)

SANDBOX_FAILURE_HINT = (
    "There were sandbox errors that may or may not be related to the failure. "
    "If you think the failure is because of running in the sandbox, you can "
    "run the command again with `bypass_sandbox` set to true to request "
    "explicit user permission."
)


def default_brain_dir() -> Path:
    return Path.home() / ".gemini" / "antigravity-cli" / "brain"


def is_subpath(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def build_nu_argv(command: str, *, nu_bin: str = NU_BIN) -> list[str]:
    """Return argv to execute a Nushell command in a clean, stateless session."""
    return [nu_bin, "-n", "-c", command]


def build_bwrap_argv(
    command: str,
    cwd: Path,
    *,
    extra_rw_paths: Sequence[Path] = (),
    nu_bin: str = NU_BIN,
    bwrap_bin: str = BWRAP_BIN,
    home_dir: Path | None = None,
    brain_dir: Path | None = None,
) -> list[str]:
    """Build a bubblewrap command line isolating Nushell execution."""
    resolved_cwd = cwd.resolve()
    home = (home_dir or Path.home()).resolve()
    brain = (brain_dir or default_brain_dir()).resolve()

    argv: list[str] = [
        bwrap_bin,
        "--unshare-all",
        "--die-with-parent",
        "--new-session",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
    ]

    for sys_path in _RO_SYSTEM_PATHS:
        if os.path.lexists(sys_path):
            if os.path.islink(sys_path):
                # Preserve top-level symlinks (e.g. /bin -> usr/bin on Arch Linux)
                argv.extend(["--symlink", os.readlink(sys_path), sys_path])
            else:
                argv.extend(["--ro-bind", sys_path, sys_path])

    # Mount /tmp read-write (matches factory run_command sandbox)
    if os.path.isdir("/tmp"):
        argv.extend(["--bind", "/tmp", "/tmp"])
    else:
        argv.extend(["--tmpfs", "/tmp"])

    # Hide the real home directory behind an empty tmpfs so credentials and
    # sensitive configs (~/.ssh, ~/.config, settings.json, etc.) are inaccessible.
    argv.extend(["--tmpfs", str(home)])

    # Collect unique RW mounts (workspace cwd, Antigravity brain dir, any extras)
    rw_mounts: list[Path] = []
    seen: set[str] = set()
    for candidate in (resolved_cwd, brain, *extra_rw_paths):
        resolved = candidate.resolve()
        key = str(resolved)
        if key in seen or key == "/":
            continue
        if resolved.exists():
            seen.add(key)
            rw_mounts.append(resolved)

    # Sort shortest path first so parent mounts never shadow child mounts
    rw_mounts.sort(key=lambda p: len(p.parts))
    for mount_path in rw_mounts:
        argv.extend(["--bind", str(mount_path), str(mount_path)])

    # Ensure clean, minimal environment inside the sandbox
    safe_path = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    argv.extend([
        "--clearenv",
        "--setenv", "HOME", str(home),
        "--setenv", "PATH", safe_path,
        "--setenv", "TMPDIR", "/tmp",
        "--setenv", "TERM", "dumb",
        "--setenv", "LANG", os.environ.get("LANG", "C.UTF-8"),
        "--setenv", "LC_ALL", os.environ.get("LC_ALL", os.environ.get("LANG", "C.UTF-8")),
        "--setenv", "NU_LOG_LEVEL", "warn",
        "--chdir", str(resolved_cwd),
        "--",
    ])

    argv.extend(build_nu_argv(command, nu_bin=nu_bin))
    return argv


def looks_like_sandbox_error(output: str, exit_code: int) -> bool:
    """Heuristic check for failures potentially caused by sandbox isolation."""
    if exit_code == 0 or not output:
        return False
    return any(pattern.search(output) for pattern in _SANDBOX_ERROR_PATTERNS)
