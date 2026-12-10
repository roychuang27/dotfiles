#!/usr/bin/python3
"""Standalone QR code GUI popup utility.

Renders a scannable QR code for any URL or text payload in a normal floating
GTK4 + Libadwaita window, falling back to Tkinter if GTK4 is unavailable.
"""

import argparse
import base64
import io
import shutil
import subprocess
import sys


def generate_qr_png(data: str, module_size: int = 10, margin: int = 2) -> bytes:
    """Generate a crisp PNG QR code for `data`."""
    if shutil.which("qrencode"):
        proc = subprocess.run(
            [
                "qrencode",
                "-t",
                "PNG",
                "-s",
                str(module_size),
                "-m",
                str(margin),
                "-l",
                "M",
                "-o",
                "-",
                "--",
                data,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
        return proc.stdout

    try:
        import qrcode  # type: ignore

        qr = qrcode.QRCode(
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=module_size,
            border=margin,
        )
        qr.add_data(data)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except ImportError:
        pass

    try:
        import segno  # type: ignore

        buf = io.BytesIO()
        segno.make(data, error="m").save(buf, kind="png", scale=module_size, border=margin)
        return buf.getvalue()
    except ImportError:
        pass

    raise RuntimeError(
        "No QR code generator found. Install `qrencode` (e.g. pacman -S qrencode) "
        "or Python `qrcode` / `segno`."
    )


def copy_text_to_clipboard(text: str) -> bool:
    """Copy text to the Wayland/X11 clipboard."""
    try:
        if shutil.which("wl-copy"):
            subprocess.run(["wl-copy"], input=text.encode("utf-8"), check=True, timeout=5)
            return True
        if shutil.which("xclip"):
            subprocess.run(
                ["xclip", "-selection", "clipboard", "-i"],
                input=text.encode("utf-8"),
                check=True,
                timeout=5,
            )
            return True
    except Exception:
        return False
    return False


def _is_url(text: str) -> bool:
    return text.startswith(("http://", "https://"))


def _run_gtk4(data: str, png_bytes: bytes, title: str, subtitle: str) -> bool:
    """Show the QR popup in a normal non-resizable (floating) GTK4 window."""
    try:
        import gi

        gi.require_version("Gtk", "4.0")
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk, GLib, Gtk, Pango
    except Exception:
        return False

    # Suppress noisy GTK4 portal probe warnings (e.g. missing org.freedesktop.portal.Inhibit)
    # while still allowing critical/error messages through.
    def _glib_log_writer(level, fields, user_data=None):
        if level == GLib.LogLevelFlags.LEVEL_WARNING:
            return GLib.LogWriterOutput.HANDLED
        return GLib.log_writer_default(level, fields, user_data)

    try:
        GLib.log_set_writer_func(_glib_log_writer)
    except Exception:
        pass

    try:
        gi.require_version("Adw", "1")
        from gi.repository import Adw
    except Exception:
        Adw = None

    css = b"""
    window.qr-popup-window {
        background-color: #161922;
        color: #eceff4;
    }
    .qr-content {
        padding: 12px 22px 20px 22px;
    }
    .qr-subtitle {
        font-size: 12px;
        color: #9aa5b8;
    }
    .qr-frame {
        background-color: #ffffff;
        border-radius: 12px;
        padding: 12px;
    }
    .qr-data {
        font-family: monospace;
        font-size: 13px;
        color: #c7d4ea;
        background-color: rgba(255, 255, 255, 0.06);
        border-radius: 8px;
        padding: 7px 12px;
    }
    .qr-btn {
        border-radius: 8px;
        padding: 6px 14px;
        font-weight: 600;
    }
    .qr-btn-primary {
        background-color: #3b82f6;
        color: #ffffff;
    }
    .qr-btn-primary:hover {
        background-color: #2563eb;
    }
    .qr-btn-secondary {
        background-color: rgba(255, 255, 255, 0.09);
        color: #e5e9f0;
    }
    .qr-btn-secondary:hover {
        background-color: rgba(255, 255, 255, 0.16);
    }
    """

    copy_label = "Copy URL" if _is_url(data) else "Copy Text"
    app_cls = Adw.Application if Adw is not None else Gtk.Application
    app = app_cls(application_id=None)

    def on_activate(application):
        if Adw is not None:
            style_mgr = Adw.StyleManager.get_default()
            style_mgr.set_color_scheme(Adw.ColorScheme.PREFER_DARK)

        provider = Gtk.CssProvider()
        provider.load_from_data(css)
        display = Gdk.Display.get_default()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )

        if Adw is not None:
            win = Adw.ApplicationWindow(application=application)
        else:
            win = Gtk.ApplicationWindow(application=application)

        win.set_title(title)
        win.set_resizable(False)
        win.set_decorated(True)
        win.add_css_class("qr-popup-window")

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        body.add_css_class("qr-content")
        body.set_halign(Gtk.Align.CENTER)
        body.set_valign(Gtk.Align.CENTER)

        if subtitle:
            sub_lbl = Gtk.Label(label=subtitle)
            sub_lbl.add_css_class("qr-subtitle")
            body.append(sub_lbl)

        # QR image inside white rounded frame
        texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(png_bytes))
        picture = Gtk.Picture.new_for_paintable(texture)
        picture.set_size_request(260, 260)
        picture.set_can_shrink(True)
        picture.set_content_fit(Gtk.ContentFit.CONTAIN)

        qr_frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        qr_frame.add_css_class("qr-frame")
        qr_frame.set_halign(Gtk.Align.CENTER)
        qr_frame.append(picture)
        body.append(qr_frame)

        # Payload label (selectable)
        data_lbl = Gtk.Label(label=data)
        data_lbl.set_selectable(True)
        data_lbl.set_can_focus(False)
        data_lbl.set_wrap(True)
        data_lbl.set_wrap_mode(Pango.WrapMode.CHAR)
        data_lbl.set_max_width_chars(44)
        data_lbl.add_css_class("qr-data")
        data_lbl.set_halign(Gtk.Align.CENTER)
        body.append(data_lbl)

        # Action buttons
        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        btn_row.set_halign(Gtk.Align.CENTER)
        btn_row.set_margin_top(2)

        copy_btn = Gtk.Button(label=copy_label)
        copy_btn.add_css_class("qr-btn")
        copy_btn.add_css_class("qr-btn-primary")

        def on_copy(_btn):
            ok = copy_text_to_clipboard(data)
            if not ok and display is not None:
                try:
                    display.get_clipboard().set(data)
                    ok = True
                except Exception:
                    ok = False
            copy_btn.set_label("Copied!" if ok else "Copy Failed")
            GLib.timeout_add(1600, lambda: (copy_btn.set_label(copy_label), False)[1])

        copy_btn.connect("clicked", on_copy)
        btn_row.append(copy_btn)

        close_btn = Gtk.Button(label="Close")
        close_btn.add_css_class("qr-btn")
        close_btn.add_css_class("qr-btn-secondary")
        close_btn.connect("clicked", lambda _b: win.close())
        btn_row.append(close_btn)

        body.append(btn_row)

        # Escape / q closes the popup
        key_ctrl = Gtk.EventControllerKey()

        def on_key_pressed(_ctrl, keyval, _keycode, _state):
            if keyval in (Gdk.KEY_Escape, Gdk.KEY_q, Gdk.KEY_Q):
                win.close()
                return True
            return False

        key_ctrl.connect("key-pressed", on_key_pressed)
        win.add_controller(key_ctrl)

        if Adw is not None:
            toolbar_view = Adw.ToolbarView()
            header = Adw.HeaderBar()
            header.set_show_end_title_buttons(True)
            header.set_show_start_title_buttons(False)
            toolbar_view.add_top_bar(header)
            toolbar_view.set_content(body)
            win.set_content(toolbar_view)
        else:
            win.set_child(body)

        win.present()

    app.connect("activate", on_activate)
    app.run([])
    return True


def _run_tkinter(data: str, png_bytes: bytes, title: str, subtitle: str) -> bool:
    """Fallback Tkinter popup if GTK4 is unavailable."""
    try:
        import tkinter as tk
    except Exception:
        return False

    copy_label = "Copy URL" if _is_url(data) else "Copy Text"

    root = tk.Tk()
    root.title(title)
    root.resizable(False, False)
    root.configure(bg="#161922", padx=20, pady=18)

    tk.Label(
        root,
        text=title,
        bg="#161922",
        fg="#f4f6fb",
        font=("Sans", 13, "bold"),
    ).pack()
    if subtitle:
        tk.Label(
            root,
            text=subtitle,
            bg="#161922",
            fg="#9aa5b8",
            font=("Sans", 9),
        ).pack(pady=(2, 12))

    b64_data = base64.b64encode(png_bytes).decode("ascii")
    photo = tk.PhotoImage(data=b64_data)

    qr_frame = tk.Frame(root, bg="#ffffff", padx=10, pady=10)
    qr_frame.pack()
    img_lbl = tk.Label(qr_frame, image=photo, bg="#ffffff")
    img_lbl.image = photo  # keep reference
    img_lbl.pack()

    tk.Label(
        root,
        text=data,
        bg="#232836",
        fg="#c7d4ea",
        font=("Monospace", 10),
        wraplength=320,
        padx=10,
        pady=6,
    ).pack(pady=(12, 12))

    btn_row = tk.Frame(root, bg="#161922")
    btn_row.pack()

    copy_btn = tk.Button(
        btn_row,
        text=copy_label,
        bg="#3b82f6",
        fg="#ffffff",
        activebackground="#2563eb",
        activeforeground="#ffffff",
        relief="flat",
        padx=14,
        pady=6,
    )

    def on_copy():
        ok = copy_text_to_clipboard(data)
        if not ok:
            root.clipboard_clear()
            root.clipboard_append(data)
            ok = True
        copy_btn.config(text="Copied!" if ok else "Copy Failed")
        root.after(1600, lambda: copy_btn.config(text=copy_label))

    copy_btn.config(command=on_copy)
    copy_btn.pack(side="left", padx=(0, 8))

    tk.Button(
        btn_row,
        text="Close",
        bg="#2c3242",
        fg="#e5e9f0",
        activebackground="#3a4257",
        activeforeground="#ffffff",
        relief="flat",
        padx=14,
        pady=6,
        command=root.destroy,
    ).pack(side="left")

    root.bind("<Escape>", lambda _e: root.destroy())
    root.bind("q", lambda _e: root.destroy())
    root.mainloop()
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Show a QR code GUI popup for a URL or text")
    parser.add_argument("data", help="URL or text to encode in the QR code (use '-' for stdin)")
    parser.add_argument("--title", default="QR Code", help="Popup window title (default: QR Code)")
    parser.add_argument(
        "--subtitle",
        default=None,
        help="Optional subtitle text (default: derived from title; pass '' to hide)",
    )
    args = parser.parse_args()

    data = sys.stdin.read().strip() if args.data == "-" else args.data
    if not data:
        print("QR popup error: empty input", file=sys.stderr)
        return 1

    if args.subtitle is None:
        subtitle = (
            f"Scan with your phone to open {args.title}"
            if args.title != "QR Code"
            else "Scan with your phone"
        )
    else:
        subtitle = args.subtitle

    try:
        png_bytes = generate_qr_png(data)
    except Exception as exc:
        print(f"QR popup error: {exc}", file=sys.stderr)
        return 1

    if _run_gtk4(data, png_bytes, args.title, subtitle):
        return 0
    if _run_tkinter(data, png_bytes, args.title, subtitle):
        return 0

    print("QR popup error: neither GTK4 nor Tkinter is available", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
