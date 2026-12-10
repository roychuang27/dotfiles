"""GTK4 + Libadwaita (+ optional Gtk4LayerShell) native pop-up for script review."""

from __future__ import annotations

import ctypes
import os
from pathlib import Path
from typing import Any

from ..models import ReviewRequest, ReviewResult

_LAYER_SHELL_CANDIDATES = (
    "/usr/lib/libgtk4-layer-shell.so",
    "/usr/lib64/libgtk4-layer-shell.so",
    "/usr/lib/x86_64-linux-gnu/libgtk4-layer-shell.so",
    "libgtk4-layer-shell.so",
)


def find_layer_shell_library() -> str | None:
    """Return the path to libgtk4-layer-shell.so if installed on the system."""
    for candidate in _LAYER_SHELL_CANDIDATES:
        if candidate.startswith("/") and os.path.exists(candidate):
            return candidate
    return None


def _preload_layer_shell() -> None:
    """Ensure libgtk4-layer-shell is loaded globally before GTK initializes Wayland."""
    lib_path = find_layer_shell_library()
    if not lib_path:
        return
    try:
        ctypes.CDLL(lib_path, mode=ctypes.RTLD_GLOBAL)
    except OSError:
        pass


def _load_gtk() -> tuple[Any, Any, Any, Any, Any | None]:
    """Import GTK4, Libadwaita, Gdk, GLib, and optionally Gtk4LayerShell."""
    _preload_layer_shell()

    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Gdk", "4.0")
    gi.require_version("Adw", "1")

    from gi.repository import Adw, Gdk, GLib, Gtk

    layer_shell: Any | None = None
    try:
        gi.require_version("Gtk4LayerShell", "1.0")
        from gi.repository import Gtk4LayerShell

        layer_shell = Gtk4LayerShell
    except (ValueError, ImportError):
        layer_shell = None

    return Gtk, Gdk, GLib, Adw, layer_shell


def detect_script_language(script_path: str | None, content: str) -> str:
    """Return a concise uppercase language label for the script header."""
    if script_path:
        suffix = Path(script_path).suffix.lower()
        ext_map = {
            ".nu": "NUSHELL",
            ".sh": "SHELL",
            ".bash": "BASH",
            ".zsh": "ZSH",
            ".py": "PYTHON",
        }
        if suffix in ext_map:
            return ext_map[suffix]

    first_line = content.lstrip().splitlines()[0] if content.strip() else ""
    if first_line.startswith("#!"):
        lowered = first_line.lower()
        if "nu" in lowered.split("/")[-1].split():
            return "NUSHELL"
        if "bash" in lowered:
            return "BASH"
        if "python" in lowered:
            return "PYTHON"
        if "sh" in lowered:
            return "SHELL"

    return "SCRIPT"


def show_review_dialog(request: ReviewRequest) -> ReviewResult:
    """Display the native GTK4 review pop-up and return Approve or Deny."""
    display_text, sha256_hex = request.resolve_content()
    line_count = len(display_text.splitlines()) or 1
    lang_label = detect_script_language(request.script_path, display_text)

    Gtk, Gdk, GLib, Adw, Gtk4LayerShell = _load_gtk()

    result_holder: dict[str, ReviewResult | None] = {"result": None}
    timeout_source_id: dict[str, int | None] = {"id": None}

    class ScriptReviewApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id=None)

        def do_activate(self) -> None:
            self._load_css()
            win = Adw.Window(application=self)
            win.set_title(request.title)
            win.set_default_size(680, -1)
            win.add_css_class("review-window")

            using_layer_shell = False
            if (
                request.use_layer_shell
                and Gtk4LayerShell is not None
                and Gtk4LayerShell.is_supported()
            ):
                Gtk4LayerShell.init_for_window(win)
                Gtk4LayerShell.set_namespace(win, "bash-review-mcp")
                Gtk4LayerShell.set_layer(win, Gtk4LayerShell.Layer.OVERLAY)
                Gtk4LayerShell.set_keyboard_mode(
                    win, Gtk4LayerShell.KeyboardMode.EXCLUSIVE
                )
                win.add_css_class("layer-shell-popup")
                using_layer_shell = True
            else:
                win.set_modal(True)
                win.set_resizable(True)

            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            root.add_css_class("review-root")

            # --- Header ---
            header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            header.set_valign(Gtk.Align.CENTER)

            icon = Gtk.Image.new_from_icon_name("utilities-terminal-symbolic")
            icon.set_pixel_size(24)
            header.append(icon)

            title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            title_box.set_hexpand(True)

            title_label = Gtk.Label(label=request.title, xalign=0.0)
            title_label.add_css_class("review-title")
            title_box.append(title_label)

            subtitle_label = Gtk.Label(
                label="Approve or deny execution of the script below.",
                xalign=0.0,
            )
            subtitle_label.add_css_class("review-subtitle")
            title_box.append(subtitle_label)

            header.append(title_box)

            if request.risk_level is not None:
                badge = Gtk.Label(label=f"{request.risk_level.upper()} RISK")
                badge.add_css_class("risk-badge")
                badge.add_css_class(f"risk-{request.risk_level}")
                badge.set_valign(Gtk.Align.CENTER)
                header.append(badge)

            root.append(header)

            # --- Optional metadata (script_path / cwd / reason) ---
            if request.script_path or request.cwd or request.reason:
                meta_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
                meta_box.add_css_class("meta-box")

                if request.script_path:
                    path_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                    script_icon = Gtk.Image.new_from_icon_name("text-x-script-symbolic")
                    script_icon.set_pixel_size(14)
                    path_row.append(script_icon)

                    path_label = Gtk.Label(label=request.script_path, xalign=0.0)
                    path_label.set_selectable(True)
                    path_label.set_ellipsize(2)  # Pango.EllipsizeMode.MIDDLE
                    path_label.add_css_class("meta-cwd")
                    path_row.append(path_label)
                    meta_box.append(path_row)

                if request.cwd:
                    cwd_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                    folder_icon = Gtk.Image.new_from_icon_name("folder-symbolic")
                    folder_icon.set_pixel_size(14)
                    cwd_row.append(folder_icon)

                    cwd_label = Gtk.Label(label=request.cwd, xalign=0.0)
                    cwd_label.set_selectable(True)
                    cwd_label.set_ellipsize(3)  # Pango.EllipsizeMode.END
                    cwd_label.add_css_class("meta-cwd")
                    cwd_row.append(cwd_label)
                    meta_box.append(cwd_row)

                if request.reason:
                    reason_label = Gtk.Label(label=request.reason, xalign=0.0)
                    reason_label.set_wrap(True)
                    reason_label.set_selectable(True)
                    reason_label.add_css_class("meta-label")
                    meta_box.append(reason_label)

                root.append(meta_box)

            # --- Script / Command Preview Card ---
            cmd_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            cmd_card.add_css_class("command-card")
            cmd_card.set_vexpand(True)

            cmd_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            cmd_header.add_css_class("command-header")

            header_text = (
                f"{lang_label}  ·  {Path(request.script_path).name}  ·  {line_count} lines  ·  sha256:{sha256_hex[:10]}"
                if request.script_path
                else f"{lang_label}  ·  {line_count} lines"
            )
            cmd_header_label = Gtk.Label(label=header_text, xalign=0.0)
            cmd_header_label.set_hexpand(True)
            cmd_header_label.add_css_class("command-header-label")
            cmd_header.append(cmd_header_label)

            copy_btn = Gtk.Button(label="Copy")
            copy_btn.add_css_class("flat")
            copy_btn.set_focus_on_click(False)

            def on_copy(_btn: Any) -> None:
                display = Gdk.Display.get_default()
                if display is not None:
                    display.get_clipboard().set(display_text)
                    copy_btn.set_label("Copied")
                    GLib.timeout_add(
                        1500, lambda: (copy_btn.set_label("Copy"), False)[1]
                    )

            copy_btn.connect("clicked", on_copy)
            cmd_header.append(copy_btn)
            cmd_card.append(cmd_header)

            text_view = Gtk.TextView()
            text_view.set_editable(False)
            text_view.set_cursor_visible(False)
            text_view.set_monospace(True)
            text_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
            text_view.set_top_margin(12)
            text_view.set_bottom_margin(12)
            text_view.set_left_margin(14)
            text_view.set_right_margin(14)
            text_view.add_css_class("command-view")
            text_view.get_buffer().set_text(display_text)

            scrolled = Gtk.ScrolledWindow()
            scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            scrolled.set_propagate_natural_height(True)
            scrolled.set_min_content_height(84)
            scrolled.set_max_content_height(360)
            scrolled.set_child(text_view)
            cmd_card.append(scrolled)

            root.append(cmd_card)

            # --- Optional Feedback Note (e.g. reason for denial or requested edits) ---
            feedback_entry = Gtk.Entry()
            feedback_entry.set_placeholder_text(
                "Optional note for the agent (e.g. why denied or what to change)..."
            )
            feedback_entry.add_css_class("feedback-entry")
            root.append(feedback_entry)

            # --- Footer Actions (Deny + Approve) ---
            footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            footer.set_margin_top(4)

            hint_label = Gtk.Label(
                label="Esc to deny  ·  Ctrl+Enter to approve",
                xalign=0.0,
            )
            hint_label.set_hexpand(True)
            hint_label.add_css_class("shortcut-hint")
            footer.append(hint_label)

            def current_feedback() -> str | None:
                text = feedback_entry.get_text().strip()
                return text or None

            def finish(result: ReviewResult) -> None:
                if result_holder["result"] is not None:
                    return
                result_holder["result"] = result
                if timeout_source_id["id"] is not None:
                    GLib.source_remove(timeout_source_id["id"])
                    timeout_source_id["id"] = None
                win.close()

            deny_btn = Gtk.Button(label="Deny")
            deny_btn.add_css_class("pill")
            deny_btn.add_css_class("destructive-action")
            deny_btn.add_css_class("action-button")
            deny_btn.connect(
                "clicked",
                lambda _b: finish(
                    ReviewResult.deny(
                        reason="user_denied",
                        feedback=current_feedback(),
                        script_path=request.script_path,
                        sha256=sha256_hex,
                    )
                ),
            )
            footer.append(deny_btn)

            approve_btn = Gtk.Button(label="Approve")
            approve_btn.add_css_class("pill")
            approve_btn.add_css_class("suggested-action")
            approve_btn.add_css_class("action-button")
            approve_btn.connect(
                "clicked",
                lambda _b: finish(
                    ReviewResult.approve(
                        reason="user_approved",
                        feedback=current_feedback(),
                        script_path=request.script_path,
                        sha256=sha256_hex,
                    )
                ),
            )
            footer.append(approve_btn)

            root.append(footer)
            win.set_content(root)

            # Focus Deny by default so accidental Enter/Space cannot approve execution.
            win.set_focus(deny_btn)

            # Keyboard shortcuts: Escape -> Deny, Ctrl+Enter -> Approve
            key_controller = Gtk.EventControllerKey()

            def on_key_pressed(
                _controller: Any, keyval: int, _keycode: int, state: Any
            ) -> bool:
                if keyval == Gdk.KEY_Escape:
                    finish(
                        ReviewResult.deny(
                            reason="user_denied",
                            feedback=current_feedback(),
                            script_path=request.script_path,
                            sha256=sha256_hex,
                        )
                    )
                    return True
                ctrl_pressed = bool(state & Gdk.ModifierType.CONTROL_MASK)
                if ctrl_pressed and keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
                    finish(
                        ReviewResult.approve(
                            reason="user_approved",
                            feedback=current_feedback(),
                            script_path=request.script_path,
                            sha256=sha256_hex,
                        )
                    )
                    return True
                return False

            key_controller.connect("key-pressed", on_key_pressed)
            win.add_controller(key_controller)

            def on_close_request(_win: Any) -> bool:
                if result_holder["result"] is None:
                    result_holder["result"] = ReviewResult.deny(
                        reason="window_closed",
                        feedback=current_feedback(),
                        script_path=request.script_path,
                        sha256=sha256_hex,
                    )
                if timeout_source_id["id"] is not None:
                    GLib.source_remove(timeout_source_id["id"])
                    timeout_source_id["id"] = None
                return False

            win.connect("close-request", on_close_request)

            # Optional auto-deny timer
            if request.timeout_seconds is not None:
                remaining = {"sec": request.timeout_seconds}
                hint_label.set_label(
                    f"Auto-denying in {remaining['sec']}s  ·  Esc to deny"
                )

                def on_tick() -> bool:
                    remaining["sec"] -= 1
                    if remaining["sec"] <= 0:
                        timeout_source_id["id"] = None
                        finish(
                            ReviewResult.deny(
                                reason="timeout",
                                feedback=current_feedback(),
                                script_path=request.script_path,
                                sha256=sha256_hex,
                            )
                        )
                        return False
                    hint_label.set_label(
                        f"Auto-denying in {remaining['sec']}s  ·  Esc to deny"
                    )
                    return True

                timeout_source_id["id"] = GLib.timeout_add_seconds(1, on_tick)

            win._using_layer_shell = using_layer_shell
            win.present()

        def _load_css(self) -> None:
            css_path = Path(__file__).with_name("style.css")
            if not css_path.exists():
                return
            provider = Gtk.CssProvider()
            provider.load_from_path(str(css_path))
            display = Gdk.Display.get_default()
            if display is not None:
                Gtk.StyleContext.add_provider_for_display(
                    display,
                    provider,
                    Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
                )

    app = ScriptReviewApp()
    app.run([])

    return result_holder["result"] or ReviewResult.deny(
        reason="window_closed",
        script_path=request.script_path,
        sha256=sha256_hex,
    )
