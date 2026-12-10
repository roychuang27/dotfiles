#!/usr/bin/env python3
"""fuzzel-open — Fast Wayland file opener using native fuzzel launcher.

Two modes:
  1. No file argument (or directory argument):
     Opens a fuzzel --dmenu file picker with directory browsing, ~ / partial-path
     completion, hidden-file toggle, and fd-powered recursive search.
  2. File argument (or after picking a file):
     Launches fuzzel directly in its native executable/application launcher mode
     (--list-executables-in-path) via --launch-prefix so it opens instantaneously
     with your full fuzzel experience, then runs the chosen app with the file.
"""

from __future__ import annotations

import argparse
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Iterable


MAX_ICON_DIR_ENTRIES = 250

# Known TUI / CLI tools that need a terminal window when launched without a TTY
TUI_BINARIES = frozenset({
    "nvim", "vim", "vi", "hx", "helix", "nano", "micro", "emacs",
    "less", "most", "more", "bat", "glow", "mdcat",
    "yazi", "ranger", "lf", "nnn", "mc", "broot",
    "chafa", "timg", "viu", "catimg",
    "sqlite3", "visidata", "vd", "hexyl", "xxd", "radare2", "r2",
    "ncdu", "gdu", "tig", "lazygit", "gitui",
    "python", "python3", "ipython", "nu", "bash", "zsh", "fish",
})

TERMINAL_BINARIES = frozenset({
    "foot", "footclient", "kitty", "alacritty", "wezterm", "xterm", "ghostty",
})

EXT_ICONS = {
    ".pdf": "application-pdf",
    ".epub": "application-epub+zip",
    ".png": "image-png",
    ".jpg": "image-jpeg",
    ".jpeg": "image-jpeg",
    ".webp": "image-x-generic",
    ".gif": "image-gif",
    ".svg": "image-svg+xml",
    ".mp3": "audio-mpeg",
    ".flac": "audio-flac",
    ".ogg": "audio-x-generic",
    ".opus": "audio-x-generic",
    ".wav": "audio-x-wav",
    ".mp4": "video-mp4",
    ".mkv": "video-x-matroska",
    ".webm": "video-webm",
    ".zip": "application-zip",
    ".tar": "application-x-tar",
    ".gz": "application-gzip",
    ".xz": "application-x-xz",
    ".7z": "application-x-7z-compressed",
    ".md": "text-markdown",
    ".txt": "text-plain",
    ".json": "application-json",
    ".py": "text-x-python",
    ".rs": "text-x-rust",
    ".sh": "application-x-shellscript",
    ".nu": "application-x-shellscript",
    ".html": "text-html",
    ".desktop": "application-x-desktop",
}


def short_path(p: Path, max_len: int = 44) -> str:
    home = Path.home()
    try:
        rel = p.relative_to(home)
        s = "~" if str(rel) == "." else f"~/{rel}"
    except ValueError:
        s = str(p)
    if len(s) > max_len:
        return "…" + s[-(max_len - 1):]
    return s


def icon_for_file(p: Path) -> str:
    if p.is_dir():
        return "folder"
    ext = p.suffix.lower()
    if ext in EXT_ICONS:
        return EXT_ICONS[ext]
    if os.access(p, os.X_OK):
        return "application-x-executable"
    return "text-x-generic"


def run_fuzzel_dmenu(
    entries: Iterable[tuple[str, str]],
    *,
    prompt: str,
    placeholder: str = "",
    mesg: str = "",
    search: str = "",
    no_icons: bool = False,
    lines: int = 18,
) -> tuple[int, str]:
    cmd = [
        "fuzzel",
        "--dmenu",
        "--prompt", prompt,
        "--lines", str(lines),
    ]
    if placeholder:
        cmd.extend(["--placeholder", placeholder])
    if mesg:
        cmd.extend(["--mesg", mesg])
    if search:
        cmd.extend(["--search", search])
    if no_icons:
        cmd.append("--no-icons")

    payload_lines: list[str] = []
    for label, icon in entries:
        if icon and not no_icons:
            payload_lines.append(f"{label}\0icon\x1f{icon}")
        else:
            payload_lines.append(label)

    proc = subprocess.run(
        cmd,
        input="\n".join(payload_lines),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return proc.returncode, proc.stdout.rstrip("\r\n")


def list_directory_entries(cwd: Path, show_hidden: bool) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    if cwd != cwd.parent:
        entries.append(("../", "go-up"))

    entries.append(("[Search recursively here...]", "system-search"))
    hidden_state = "on" if show_hidden else "off"
    entries.append((f"[Toggle hidden files: {hidden_state}]", "view-hidden"))

    dirs: list[Path] = []
    files: list[Path] = []
    try:
        with os.scandir(cwd) as it:
            for de in it:
                if not show_hidden and de.name.startswith("."):
                    continue
                try:
                    if de.is_dir(follow_symlinks=True):
                        dirs.append(Path(de.path))
                    else:
                        files.append(Path(de.path))
                except OSError:
                    files.append(Path(de.path))
    except PermissionError:
        pass

    dirs.sort(key=lambda p: p.name.casefold())
    files.sort(key=lambda p: p.name.casefold())

    use_icons = (len(dirs) + len(files)) <= MAX_ICON_DIR_ENTRIES
    for d in dirs:
        entries.append((f"{d.name}/", "folder" if use_icons else ""))
    for f in files:
        entries.append((f.name, icon_for_file(f) if use_icons else ""))

    return entries


def pick_file_recursive(cwd: Path, show_hidden: bool) -> Path | None:
    rel_paths: list[tuple[str, str]] = []
    fd_bin = shutil.which("fd")
    if fd_bin:
        cmd = [fd_bin, "--color=never", "--type", "f", "--type", "l", "--max-results", "20000"]
        if show_hidden:
            cmd.append("--hidden")
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        for line in proc.stdout.splitlines():
            line = line.strip()
            if line:
                rel_paths.append((line, ""))
    else:
        count = 0
        for root, dirnames, filenames in os.walk(cwd):
            if not show_hidden:
                dirnames[:] = [d for d in dirnames if not d.startswith(".")]
                filenames = [f for f in filenames if not f.startswith(".")]
            root_path = Path(root)
            for fname in filenames:
                rel_paths.append((str((root_path / fname).relative_to(cwd)), ""))
                count += 1
                if count >= 20000:
                    break
            if count >= 20000:
                break

    rc, choice = run_fuzzel_dmenu(
        rel_paths,
        prompt=f"Find ({short_path(cwd)}) > ",
        placeholder="Fuzzy-search files recursively (Esc to go back)...",
        mesg=f"{len(rel_paths)} files under {short_path(cwd, 60)}",
        no_icons=True,
    )
    if rc != 0 or not choice:
        return None

    candidate = Path(os.path.expanduser(choice))
    if not candidate.is_absolute():
        candidate = cwd / candidate
    return candidate.resolve() if candidate.exists() else None


def pick_file(
    start_dir: Path,
    *,
    show_hidden: bool = False,
    start_recursive: bool = False,
    no_icons: bool = False,
) -> Path | None:
    cwd = start_dir.resolve()
    if not cwd.is_dir():
        cwd = Path.home()

    if start_recursive:
        picked = pick_file_recursive(cwd, show_hidden)
        if picked and picked.is_file():
            return picked
        if picked and picked.is_dir():
            cwd = picked
        elif picked is None:
            return None

    initial_search = ""
    status_mesg = "Enter: open / cd   |   type /path or ~/path to jump & complete   |   Esc: quit"

    while True:
        entries = list_directory_entries(cwd, show_hidden)
        prompt_dir = short_path(cwd)
        prompt = f"{prompt_dir}/ > " if prompt_dir != "/" else "/ > "

        rc, choice = run_fuzzel_dmenu(
            entries,
            prompt=prompt,
            placeholder="Filter, pick a file, or type a path...",
            mesg=status_mesg,
            search=initial_search,
            no_icons=no_icons,
        )
        initial_search = ""
        status_mesg = "Enter: open / cd   |   type /path or ~/path to jump & complete   |   Esc: quit"

        if rc != 0 or not choice:
            return None

        if choice == "../":
            cwd = cwd.parent
            continue

        if choice == "[Search recursively here...]":
            picked = pick_file_recursive(cwd, show_hidden)
            if picked is None:
                continue
            if picked.is_dir():
                cwd = picked
                continue
            if picked.is_file():
                return picked
            continue

        if choice.startswith("[Toggle hidden files:"):
            show_hidden = not show_hidden
            continue

        raw = choice.strip()
        candidate = Path(os.path.expanduser(raw))
        if not candidate.is_absolute():
            candidate = cwd / candidate

        if candidate.is_dir():
            cwd = candidate.resolve()
            continue

        if candidate.is_file():
            return candidate.resolve()

        # Partial path completion: jump to existing parent and pre-fill basename in --search
        parent = candidate.parent
        if parent.is_dir():
            cwd = parent.resolve()
            initial_search = candidate.name
            status_mesg = f"Completing '{candidate.name}' in {short_path(cwd, 55)}"
            continue

        initial_search = raw
        status_mesg = f"Path not found: {raw}"


def wrap_in_terminal(argv: list[str], title: str) -> list[str]:
    if shutil.which("footclient"):
        return ["footclient", "-T", title, "--", *argv]
    env_term = os.environ.get("TERMINAL")
    if env_term and shutil.which(env_term):
        return [env_term, "-e", *argv]
    for candidate in ("foot", "kitty", "alacritty", "wezterm", "xterm"):
        if shutil.which(candidate):
            flag = "--" if candidate == "foot" else "-e"
            return [candidate, flag, *argv]
    return argv


def exec_target_callback(cmd_argv: list[str]) -> int:
    """Invoked by fuzzel via --launch-prefix to run the chosen app with FUZZEL_OPEN_TARGET."""
    target_str = os.environ.get("FUZZEL_OPEN_TARGET", "")
    if not cmd_argv or not target_str:
        return 1

    target = Path(target_str)
    force_term = os.environ.get("FUZZEL_OPEN_TERMINAL") == "1"
    dry_run = os.environ.get("FUZZEL_OPEN_DRY_RUN") == "1"
    in_tty = os.environ.get("FUZZEL_OPEN_IN_TTY") == "1" and sys.stdin.isatty() and sys.stdout.isatty()

    argv = list(cmd_argv)
    if any("{}" in tok for tok in argv):
        argv = [tok.replace("{}", target_str) for tok in argv]
    else:
        argv.append(target_str)

    base_bin = os.path.basename(argv[0])
    already_in_term = base_bin in TERMINAL_BINARIES
    needs_term = (not already_in_term) and (base_bin in TUI_BINARIES)

    if needs_term and (force_term or not in_tty):
        final_argv = wrap_in_terminal(argv, f"{base_bin} — {target.name}")
        run_foreground = False
    elif needs_term and in_tty:
        final_argv = argv
        run_foreground = True
    else:
        final_argv = argv
        run_foreground = False

    if dry_run:
        print(shlex.join(final_argv))
        return 0

    try:
        if run_foreground:
            os.chdir(target.parent)
            os.execvp(final_argv[0], final_argv)
        else:
            subprocess.Popen(
                final_argv,
                cwd=target.parent,
                start_new_session=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return 0
    except FileNotFoundError:
        print(f"fuzzel-open: command not found: {final_argv[0]}", file=sys.stderr)
        return 127
    except OSError as exc:
        print(f"fuzzel-open: failed to launch {final_argv[0]}: {exc}", file=sys.stderr)
        return 1


def launch_native_fuzzel_for_file(
    target: Path,
    *,
    force_terminal: bool = False,
    no_icons: bool = False,
    dry_run: bool = False,
) -> int:
    """Launch native fuzzel (--list-executables-in-path) to pick any app/executable for `target`."""
    env = os.environ.copy()

    # Ensure user bin dirs are on PATH (e.g., when invoked from footclient/desktop launchers)
    path_parts = env.get("PATH", "").split(":") if env.get("PATH") else []
    for extra in (str(Path.home() / "Vibe/bin"), str(Path.home() / ".local/bin")):
        if extra not in path_parts and os.path.isdir(extra):
            path_parts.insert(0, extra)
    env["PATH"] = ":".join(path_parts)

    env["FUZZEL_OPEN_TARGET"] = str(target)
    if force_terminal:
        env["FUZZEL_OPEN_TERMINAL"] = "1"
    if dry_run:
        env["FUZZEL_OPEN_DRY_RUN"] = "1"
    if sys.stdin.isatty() and sys.stdout.isatty():
        env["FUZZEL_OPEN_IN_TTY"] = "1"

    self_path = str(Path(__file__).resolve())
    cmd = [
        "fuzzel",
        "--list-executables-in-path",
        "--prompt", f"Open {target.name} > ",
        "--placeholder", "Choose app or executable...",
        "--launch-prefix", f"{self_path} --exec-target",
    ]
    if shutil.which("footclient"):
        cmd.extend(["--terminal", "footclient -e"])
    if no_icons:
        cmd.append("--no-icons")

    os.execvpe("fuzzel", cmd, env)
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="fuzzel-open",
        description="Interactive file picker (with completion) and native fuzzel program launcher.",
    )
    parser.add_argument(
        "path",
        nargs="?",
        help="File to open directly, or starting directory for the file picker.",
    )
    parser.add_argument(
        "-d", "--dir",
        help="Starting directory for the file picker.",
    )
    parser.add_argument(
        "-r", "--recursive",
        action="store_true",
        help="Start directly in recursive fuzzy file search mode (uses fd).",
    )
    parser.add_argument(
        "-H", "--hidden",
        action="store_true",
        help="Show hidden dotfiles by default.",
    )
    parser.add_argument(
        "-t", "--terminal",
        action="store_true",
        help="Always launch TUI programs in a new terminal window (footclient).",
    )
    parser.add_argument(
        "--no-icons",
        action="store_true",
        help="Disable icons in fuzzel.",
    )
    parser.add_argument(
        "--dry-run", "--print-cmd",
        dest="dry_run",
        action="store_true",
        help="Print the resolved launch command instead of executing it.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    raw_argv = sys.argv[1:] if argv is None else argv

    # Internal callback mode from fuzzel --launch-prefix: preserve all remaining tokens verbatim
    if raw_argv and raw_argv[0] == "--exec-target":
        return exec_target_callback(raw_argv[1:])

    args = parse_args(raw_argv)

    if not shutil.which("fuzzel"):
        print("fuzzel-open: 'fuzzel' not found in PATH.", file=sys.stderr)
        return 1

    target: Path | None = None
    start_dir = Path.cwd()
    if str(start_dir) == "/":
        start_dir = Path.home()

    if args.dir:
        start_dir = Path(os.path.expanduser(args.dir))

    if args.path:
        p = Path(os.path.expanduser(args.path))
        if p.is_file():
            target = p.resolve()
        elif p.is_dir():
            start_dir = p.resolve()
        elif p.parent.is_dir():
            start_dir = p.parent.resolve()
        else:
            print(f"fuzzel-open: path not found: {args.path}", file=sys.stderr)
            return 1

    if target is None:
        target = pick_file(
            start_dir,
            show_hidden=args.hidden,
            start_recursive=args.recursive,
            no_icons=args.no_icons,
        )
        if target is None:
            return 0

    return launch_native_fuzzel_for_file(
        target,
        force_terminal=args.terminal,
        no_icons=args.no_icons,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
