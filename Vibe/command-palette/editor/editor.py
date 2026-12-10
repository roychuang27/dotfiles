#!/usr/bin/env python3
"""Plain GTK4 + Libadwaita GUI editor for command-palette layout & group folding."""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import tomllib
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, Gtk, Pango  # noqa: E402

CONFIG_DIR = Path.home() / ".config" / "command-palette"
LAYOUT_PATH = CONFIG_DIR / "layout.json"
COMMANDS_TOML_PATH = CONFIG_DIR / "commands.toml"
PALETTE_BIN = Path.home() / "Vibe" / "bin" / "command-palette"

_SHELL_META_RE = re.compile(r"[|;&><$`~*?\[\]{}()\n]")


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")
    return slug or "command"


def load_user_commands_toml() -> list[dict]:
    if not COMMANDS_TOML_PATH.exists():
        return []
    try:
        data = tomllib.loads(COMMANDS_TOML_PATH.read_text(encoding="utf-8"))
        cmds = data.get("command", [])
        return [dict(c) for c in cmds if isinstance(c, dict)]
    except Exception:
        return []


def save_user_commands_toml(commands: list[dict]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    blocks: list[str] = []
    for c in commands:
        lines = ["[[command]]"]
        lines.append(f"id = {json.dumps(str(c.get('id', 'custom.cmd')))}")
        lines.append(f"category = {json.dumps(str(c.get('category', 'Custom')))}")
        lines.append(f"title = {json.dumps(str(c.get('title', 'Unnamed Command')))}")
        lines.append(f"icon = {json.dumps(str(c.get('icon', 'utilities-terminal')))}")
        cmd_val = c.get("cmd", "")
        if isinstance(cmd_val, list):
            lines.append(f"cmd = {json.dumps([str(x) for x in cmd_val])}")
        else:
            lines.append(f"cmd = {json.dumps(str(cmd_val))}")
        lines.append(f"terminal = {'true' if c.get('terminal', False) else 'false'}")
        group = str(c.get("group", "top") or "top")
        if group != "top":
            lines.append(f"group = {json.dumps(group)}")
        blocks.append("\n".join(lines))
    content = ("\n\n".join(blocks) + "\n") if blocks else ""
    COMMANDS_TOML_PATH.write_text(content, encoding="utf-8")


def parse_cmd_input(raw: str) -> str | list[str]:
    text = raw.strip()
    if not text:
        return ""
    if _SHELL_META_RE.search(text):
        return text
    try:
        parts = shlex.split(text)
        return parts if parts else text
    except ValueError:
        return text


def format_cmd_input(cmd: str | list[str]) -> str:
    if isinstance(cmd, list):
        return shlex.join(str(x) for x in cmd)
    return str(cmd)


def load_catalog() -> dict:
    proc = subprocess.run(
        [str(PALETTE_BIN), "--dump-catalog"],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


class GroupDialog(Adw.Window):
    """Simple dialog to add or remove custom sub-palette groups."""

    def __init__(self, parent: PaletteEditorWindow):
        super().__init__(transient_for=parent, modal=True, title="Manage Groups")
        self.parent_win = parent
        self.set_default_size(440, 380)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.set_content(box)

        header = Adw.HeaderBar()
        box.append(header)

        content = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=12,
            margin_top=16,
            margin_bottom=16,
            margin_start=16,
            margin_end=16,
        )
        box.append(content)

        # Add new group form
        form_label = Gtk.Label(label="Create New Sub-Palette Group", xalign=0)
        form_label.add_css_class("heading")
        content.append(form_label)

        grid = Gtk.Grid(row_spacing=8, column_spacing=10)
        content.append(grid)

        self.id_entry = Gtk.Entry(placeholder_text="e.g. media-ipc")
        self.title_entry = Gtk.Entry(placeholder_text="e.g. Media Controls")
        self.cat_entry = Gtk.Entry(placeholder_text="e.g. Media")
        self.icon_entry = Gtk.Entry(text="preferences-system")

        for i, (lbl, widget) in enumerate(
            [
                ("Group ID", self.id_entry),
                ("Title", self.title_entry),
                ("Category", self.cat_entry),
                ("Icon", self.icon_entry),
            ]
        ):
            label = Gtk.Label(label=lbl, xalign=0)
            widget.set_hexpand(True)
            grid.attach(label, 0, i, 1, 1)
            grid.attach(widget, 1, i, 1, 1)

        add_btn = Gtk.Button(label="Add Group")
        add_btn.add_css_class("suggested-action")
        add_btn.connect("clicked", self._on_add)
        content.append(add_btn)

        # Existing custom groups list
        custom_label = Gtk.Label(label="Custom Groups", xalign=0, margin_top=8)
        custom_label.add_css_class("heading")
        content.append(custom_label)

        self.custom_list = Gtk.ListBox()
        self.custom_list.add_css_class("boxed-list")
        self.custom_list.set_selection_mode(Gtk.SelectionMode.NONE)
        content.append(self.custom_list)
        self._refresh_custom_list()

    def _refresh_custom_list(self) -> None:
        while child := self.custom_list.get_first_child():
            self.custom_list.remove(child)

        default_ids = set(self.parent_win.default_groups.keys())
        custom_ids = [gid for gid in self.parent_win.groups if gid not in default_ids]

        if not custom_ids:
            row = Adw.ActionRow(title="No custom groups yet")
            row.set_sensitive(False)
            self.custom_list.append(row)
            return

        for gid in custom_ids:
            meta = self.parent_win.groups[gid]
            row = Adw.ActionRow(
                title=meta.get("title", gid),
                subtitle=f"{gid} · {meta.get('category', 'Group')}",
            )
            del_btn = Gtk.Button(icon_name="user-trash-symbolic")
            del_btn.add_css_class("flat")
            del_btn.set_valign(Gtk.Align.CENTER)
            del_btn.connect("clicked", self._on_delete, gid)
            row.add_suffix(del_btn)
            self.custom_list.append(row)

    def _on_add(self, _btn: Gtk.Button) -> None:
        gid = self.id_entry.get_text().strip().lower().replace(" ", "-")
        title = self.title_entry.get_text().strip()
        cat = self.cat_entry.get_text().strip() or "Group"
        icon = self.icon_entry.get_text().strip() or "preferences-system"

        if not gid or gid in ("top", "hidden") or gid in self.parent_win.groups:
            self.parent_win.show_toast("Invalid or duplicate Group ID")
            return
        if not title:
            title = gid

        self.parent_win.groups[gid] = {
            "title": title,
            "category": cat,
            "icon": icon,
        }
        self.parent_win.mark_dirty()
        self.parent_win.rebuild_controls()
        self.parent_win.show_toast(f"Added group '{title}'")
        self.id_entry.set_text("")
        self.title_entry.set_text("")
        self.cat_entry.set_text("")
        self._refresh_custom_list()

    def _on_delete(self, _btn: Gtk.Button, gid: str) -> None:
        self.parent_win.groups.pop(gid, None)
        for item in self.parent_win.items:
            if self.parent_win.effective_group(item) == gid:
                self.parent_win.set_placement(item, "top")
        self.parent_win.mark_dirty()
        self.parent_win.rebuild_controls()
        self.parent_win.show_toast(f"Removed group '{gid}' (items moved to Top-level)")
        self._refresh_custom_list()


class CustomCommandDialog(Adw.Window):
    """Dialog to create or edit a custom command instance in commands.toml."""

    def __init__(self, parent: PaletteEditorWindow, existing: dict | None = None):
        is_edit = existing is not None
        super().__init__(
            transient_for=parent,
            modal=True,
            title="Edit Custom Instance" if is_edit else "Add Custom Instance",
        )
        self.parent_win = parent
        self.existing_id = existing.get("id") if existing else None
        self._id_manually_edited = is_edit
        self.set_default_size(500, 420)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.set_content(box)

        header = Adw.HeaderBar()
        box.append(header)

        content = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=12,
            margin_top=16,
            margin_bottom=16,
            margin_start=16,
            margin_end=16,
        )
        box.append(content)

        grid = Gtk.Grid(row_spacing=10, column_spacing=12)
        content.append(grid)

        self.title_entry = Gtk.Entry(
            text=str(existing.get("title", "")) if existing else "",
            placeholder_text="e.g. Open Notes",
            hexpand=True,
        )
        self.title_entry.connect("changed", self._on_title_changed)

        self.cat_entry = Gtk.Entry(
            text=str(existing.get("category", "Custom")) if existing else "Custom",
            placeholder_text="e.g. Custom",
            hexpand=True,
        )

        self.cmd_entry = Gtk.Entry(
            text=format_cmd_input(existing.get("cmd", "")) if existing else "",
            placeholder_text="e.g. kitty --single-instance nvim ~/Notes",
            hexpand=True,
        )

        icon_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, hexpand=True)
        init_icon = str(existing.get("icon", "utilities-terminal")) if existing else "utilities-terminal"
        self.icon_preview = Gtk.Image.new_from_icon_name(init_icon)
        self.icon_preview.set_pixel_size(22)
        self.icon_entry = Gtk.Entry(text=init_icon, placeholder_text="utilities-terminal", hexpand=True)
        self.icon_entry.connect(
            "changed",
            lambda e: self.icon_preview.set_from_icon_name(e.get_text().strip() or "utilities-terminal"),
        )
        icon_box.append(self.icon_preview)
        icon_box.append(self.icon_entry)

        self.place_keys, place_labels = parent._placement_options()
        self.group_dropdown = Gtk.DropDown.new_from_strings(place_labels)
        init_group = (
            parent.effective_group({"id": existing["id"], "default_group": existing.get("group", "top")})
            if existing
            else "top"
        )
        self.group_dropdown.set_selected(
            self.place_keys.index(init_group) if init_group in self.place_keys else 0
        )

        term_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.term_switch = Gtk.Switch(
            active=bool(existing.get("terminal", False)) if existing else False,
            halign=Gtk.Align.START,
            valign=Gtk.Align.CENTER,
        )
        term_box.append(self.term_switch)

        self.id_entry = Gtk.Entry(
            text=str(existing.get("id", "")) if existing else "",
            placeholder_text="auto-generated (e.g. custom.open_notes)",
            hexpand=True,
        )
        self.id_entry.connect("changed", self._on_id_edited)

        rows = [
            ("Title", self.title_entry),
            ("Category", self.cat_entry),
            ("Command", self.cmd_entry),
            ("Icon", icon_box),
            ("Placement", self.group_dropdown),
            ("Run in terminal", term_box),
            ("ID", self.id_entry),
        ]
        for i, (lbl, widget) in enumerate(rows):
            label = Gtk.Label(label=lbl, xalign=0)
            grid.attach(label, 0, i, 1, 1)
            grid.attach(widget, 1, i, 1, 1)

        btn_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=8,
            halign=Gtk.Align.END,
            margin_top=8,
        )
        cancel_btn = Gtk.Button(label="Cancel")
        cancel_btn.connect("clicked", lambda _b: self.close())
        save_btn = Gtk.Button(label="Save" if is_edit else "Add Instance")
        save_btn.add_css_class("suggested-action")
        save_btn.connect("clicked", self._on_submit)
        btn_box.append(cancel_btn)
        btn_box.append(save_btn)
        content.append(btn_box)

    def _on_title_changed(self, entry: Gtk.Entry) -> None:
        if not self._id_manually_edited:
            title = entry.get_text().strip()
            self._setting_auto_id = True
            self.id_entry.set_text(f"custom.{slugify(title)}" if title else "")
            self._setting_auto_id = False

    def _on_id_edited(self, _entry: Gtk.Entry) -> None:
        if not getattr(self, "_setting_auto_id", False):
            self._id_manually_edited = True

    def _on_submit(self, _btn: Gtk.Button) -> None:
        title = self.title_entry.get_text().strip()
        raw_cmd = self.cmd_entry.get_text().strip()
        if not title or not raw_cmd:
            self.parent_win.show_toast("Title and Command are required")
            return

        cid = self.id_entry.get_text().strip() or f"custom.{slugify(title)}"
        category = self.cat_entry.get_text().strip() or "Custom"
        icon = self.icon_entry.get_text().strip() or "utilities-terminal"
        terminal = self.term_switch.get_active()
        sel_idx = self.group_dropdown.get_selected()
        group = self.place_keys[sel_idx] if sel_idx < len(self.place_keys) else "top"

        commands = load_user_commands_toml()
        existing_ids = {c.get("id") for c in commands if c.get("id") != self.existing_id}
        builtin_ids = {it["id"] for it in self.parent_win.items if it.get("source") != "user"}
        if cid in existing_ids or cid in builtin_ids:
            self.parent_win.show_toast(f"ID '{cid}' already exists")
            return

        entry = {
            "id": cid,
            "category": category,
            "title": title,
            "icon": icon,
            "cmd": parse_cmd_input(raw_cmd),
            "terminal": terminal,
            "group": group,
        }

        if self.existing_id is not None:
            replaced = False
            for idx, c in enumerate(commands):
                if c.get("id") == self.existing_id:
                    commands[idx] = entry
                    replaced = True
                    break
            if not replaced:
                commands.append(entry)
            if self.existing_id != cid:
                self.parent_win.placements.pop(self.existing_id, None)
        else:
            commands.append(entry)

        # Keep layout.json override clean since default_group is now `group` in commands.toml
        self.parent_win.placements.pop(cid, None)
        save_user_commands_toml(commands)
        self.parent_win.reload_items()
        self.parent_win.show_toast(
            f"Updated '{title}'" if self.existing_id is not None else f"Added '{title}'"
        )
        self.close()


class PaletteEditorWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title="Command Palette Editor")
        self.set_default_size(940, 680)

        data = load_catalog()
        self.default_groups: dict[str, dict] = data.get("default_groups", {})
        self.groups: dict[str, dict] = dict(data.get("groups", {}))
        self.placements: dict[str, str] = dict(data.get("placements", {}))
        self.items: list[dict] = data.get("items", [])
        self.dirty = False
        self._rebuilding = False

        # Keyboard shortcuts
        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_ctrl)

        self.toast_overlay = Adw.ToastOverlay()
        self.set_content(self.toast_overlay)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.toast_overlay.set_child(root)

        # Header bar
        header = Adw.HeaderBar()
        root.append(header)

        add_btn = Gtk.Button(label="+ Custom")
        add_btn.set_tooltip_text("Add a new custom command instance (Ctrl+N)")
        add_btn.connect("clicked", lambda _b: CustomCommandDialog(self).present())
        header.pack_start(add_btn)

        groups_btn = Gtk.Button(label="Groups")
        groups_btn.set_tooltip_text("Create or remove custom sub-palette groups")
        groups_btn.connect("clicked", lambda _b: GroupDialog(self).present())
        header.pack_start(groups_btn)

        reset_btn = Gtk.Button(label="Reset")
        reset_btn.set_tooltip_text("Reset all item placements to defaults")
        reset_btn.connect("clicked", self._on_reset)
        header.pack_end(reset_btn)

        self.save_btn = Gtk.Button(label="Save")
        self.save_btn.add_css_class("suggested-action")
        self.save_btn.connect("clicked", self._on_save)
        header.pack_end(self.save_btn)

        # Toolbar: search + filter dropdown
        toolbar = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=10,
            margin_top=10,
            margin_bottom=10,
            margin_start=14,
            margin_end=14,
        )
        root.append(toolbar)

        self.search_entry = Gtk.SearchEntry(placeholder_text="Search title, category, id, or command…")
        self.search_entry.set_hexpand(True)
        self.search_entry.connect("search-changed", lambda _e: self._populate_list())
        toolbar.append(self.search_entry)

        self.filter_keys: list[str] = []
        self.filter_dropdown = Gtk.DropDown()
        self.filter_dropdown.connect("notify::selected", self._on_filter_changed)
        toolbar.append(self.filter_dropdown)

        # Main scrollable list
        scrolled = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
        root.append(scrolled)

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.add_css_class("boxed-list")
        self.listbox.set_margin_start(14)
        self.listbox.set_margin_end(14)
        self.listbox.set_margin_bottom(10)
        scrolled.set_child(self.listbox)

        # Bottom summary bar
        self.status_label = Gtk.Label(
            xalign=0,
            margin_top=6,
            margin_bottom=8,
            margin_start=16,
            margin_end=16,
        )
        self.status_label.add_css_class("dim-label")
        self.status_label.add_css_class("caption")
        root.append(self.status_label)

        self.rebuild_controls()

    def show_toast(self, msg: str) -> None:
        self.toast_overlay.add_toast(Adw.Toast(title=msg, timeout=2))

    def mark_dirty(self, dirty: bool = True) -> None:
        self.dirty = dirty
        self.save_btn.set_label("Save *" if dirty else "Save")

    def effective_group(self, item: dict) -> str:
        return self.placements.get(item["id"], item.get("default_group", "top"))

    def set_placement(self, item: dict, group_id: str) -> None:
        default_g = item.get("default_group", "top")
        if group_id == default_g:
            self.placements.pop(item["id"], None)
        else:
            self.placements[item["id"]] = group_id

    def _placement_options(self) -> tuple[list[str], list[str]]:
        keys = ["top"]
        labels = ["Top-level"]
        for gid, meta in self.groups.items():
            keys.append(gid)
            labels.append(f"Fold → {meta.get('title', gid)}")
        keys.append("hidden")
        labels.append("Hidden")
        return keys, labels

    def rebuild_controls(self) -> None:
        self._rebuilding = True
        prev_key = (
            self.filter_keys[self.filter_dropdown.get_selected()]
            if self.filter_keys and self.filter_dropdown.get_selected() < len(self.filter_keys)
            else "commands"
        )

        self.filter_keys = ["commands", "custom", "desktop", "all", "group:top"]
        filter_labels = [
            "Commands (Built-in & Custom)",
            "Custom Instances",
            "Desktop Apps",
            "All Items",
            "Top-level",
        ]
        for gid, meta in self.groups.items():
            self.filter_keys.append(f"group:{gid}")
            filter_labels.append(f"Folded: {meta.get('title', gid)}")
        self.filter_keys.append("group:hidden")
        filter_labels.append("Hidden")

        self.filter_dropdown.set_model(Gtk.StringList.new(filter_labels))
        idx = self.filter_keys.index(prev_key) if prev_key in self.filter_keys else 0
        self.filter_dropdown.set_selected(idx)
        self._rebuilding = False

        self._populate_list()

    def _on_filter_changed(self, _dd: Gtk.DropDown, _pspec) -> None:
        if not self._rebuilding:
            self._populate_list()

    def _update_status(self) -> None:
        counts: dict[str, int] = {"top": 0, "hidden": 0}
        for gid in self.groups:
            counts[gid] = 0
        for item in self.items:
            if item.get("source") == "desktop":
                continue
            g = self.effective_group(item)
            counts[g] = counts.get(g, 0) + 1

        parts = [f"Top-level commands: {counts.get('top', 0)}"]
        for gid, meta in self.groups.items():
            parts.append(f"{meta.get('title', gid)}: {counts.get(gid, 0)}")
        parts.append(f"Hidden: {counts.get('hidden', 0)}")
        self.status_label.set_text("   ·   ".join(parts))

    def _populate_list(self) -> None:
        while child := self.listbox.get_first_child():
            self.listbox.remove(child)

        query = self.search_entry.get_text().strip().lower()
        sel_idx = self.filter_dropdown.get_selected()
        fkey = self.filter_keys[sel_idx] if sel_idx < len(self.filter_keys) else "commands"

        place_keys, place_labels = self._placement_options()

        shown = 0
        for item in self.items:
            src = item.get("source", "builtin")
            eff = self.effective_group(item)

            if fkey == "commands" and src == "desktop":
                continue
            elif fkey == "custom" and src != "user":
                continue
            elif fkey == "desktop" and src != "desktop":
                continue
            elif fkey.startswith("group:"):
                target_g = fkey.split(":", 1)[1]
                if eff != target_g:
                    continue

            if query:
                haystack = f"{item['title']} {item['category']} {item['id']} {item.get('cmd_preview', '')}".lower()
                if query not in haystack:
                    continue

            row = Gtk.ListBoxRow()
            hbox = Gtk.Box(
                orientation=Gtk.Orientation.HORIZONTAL,
                spacing=12,
                margin_top=8,
                margin_bottom=8,
                margin_start=12,
                margin_end=12,
            )
            row.set_child(hbox)

            img = Gtk.Image.new_from_icon_name(item.get("icon") or "utilities-terminal")
            img.set_pixel_size(24)
            hbox.append(img)

            vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
            hbox.append(vbox)

            title_lbl = Gtk.Label(label=item["title"], xalign=0)
            title_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            vbox.append(title_lbl)

            preview = item.get("cmd_preview", "")
            sub_text = f"{item['category']}  ·  {item['id']}"
            if preview:
                sub_text += f"  ·  {preview}"
            sub_lbl = Gtk.Label(label=sub_text, xalign=0)
            sub_lbl.add_css_class("dim-label")
            sub_lbl.add_css_class("caption")
            sub_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            vbox.append(sub_lbl)

            if src == "user":
                edit_btn = Gtk.Button(icon_name="document-edit-symbolic")
                edit_btn.add_css_class("flat")
                edit_btn.set_valign(Gtk.Align.CENTER)
                edit_btn.set_tooltip_text("Edit custom instance")
                edit_btn.connect("clicked", self._on_edit_custom, item["id"])
                hbox.append(edit_btn)

                del_btn = Gtk.Button(icon_name="user-trash-symbolic")
                del_btn.add_css_class("flat")
                del_btn.set_valign(Gtk.Align.CENTER)
                del_btn.set_tooltip_text("Delete custom instance")
                del_btn.connect("clicked", self._on_delete_custom, item["id"], item["title"])
                hbox.append(del_btn)

            dd = Gtk.DropDown.new_from_strings(place_labels)
            dd.set_valign(Gtk.Align.CENTER)
            cur_idx = place_keys.index(eff) if eff in place_keys else 0
            dd.set_selected(cur_idx)
            dd.connect("notify::selected", self._on_item_placement_changed, item, place_keys)
            hbox.append(dd)

            self.listbox.append(row)
            shown += 1

        if shown == 0:
            empty = Adw.ActionRow(title="No matching items")
            empty.set_sensitive(False)
            self.listbox.append(empty)

        self._update_status()

    def _on_item_placement_changed(
        self, dd: Gtk.DropDown, _pspec, item: dict, place_keys: list[str]
    ) -> None:
        idx = dd.get_selected()
        if idx >= len(place_keys):
            return
        new_group = place_keys[idx]
        if new_group == self.effective_group(item):
            return
        self.set_placement(item, new_group)
        self.mark_dirty()
        self._update_status()

    def _on_reset(self, _btn: Gtk.Button) -> None:
        self.placements.clear()
        self.groups = dict(self.default_groups)
        self.mark_dirty()
        self.rebuild_controls()
        self.show_toast("Reset to defaults (click Save to apply)")

    def _on_save(self, _btn: Gtk.Button | None = None) -> None:
        custom_groups = {
            gid: meta
            for gid, meta in self.groups.items()
            if gid not in self.default_groups or meta != self.default_groups[gid]
        }
        payload = {
            "groups": custom_groups,
            "placements": dict(sorted(self.placements.items())),
        }
        LAYOUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        LAYOUT_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        self.mark_dirty(False)
        self.show_toast(f"Saved to {LAYOUT_PATH}")

    def reload_items(self) -> None:
        data = load_catalog()
        self.items = data.get("items", [])
        self._populate_list()

    def _on_edit_custom(self, _btn: Gtk.Button, cid: str) -> None:
        commands = load_user_commands_toml()
        match = next((c for c in commands if c.get("id") == cid), None)
        if match is None:
            self.show_toast(f"Custom instance '{cid}' not found in commands.toml")
            return
        CustomCommandDialog(self, existing=match).present()

    def _on_delete_custom(self, _btn: Gtk.Button, cid: str, title: str) -> None:
        commands = [c for c in load_user_commands_toml() if c.get("id") != cid]
        save_user_commands_toml(commands)
        if cid in self.placements:
            self.placements.pop(cid, None)
            self.mark_dirty()
        self.reload_items()
        self.show_toast(f"Deleted '{title}'")

    def _on_key_pressed(self, _ctrl, keyval: int, _keycode: int, state: Gdk.ModifierType) -> bool:
        ctrl_pressed = bool(state & Gdk.ModifierType.CONTROL_MASK)
        if ctrl_pressed and keyval == Gdk.KEY_n:
            CustomCommandDialog(self).present()
            return True
        if ctrl_pressed and keyval == Gdk.KEY_s:
            self._on_save()
            return True
        if ctrl_pressed and keyval == Gdk.KEY_f:
            self.search_entry.grab_focus()
            return True
        if keyval == Gdk.KEY_Escape:
            if self.search_entry.get_text():
                self.search_entry.set_text("")
                return True
            self.close()
            return True
        return False


class PaletteEditorApp(Adw.Application):
    def __init__(self):
        super().__init__(
            application_id="dev.roychuang.CommandPaletteEditor",
            flags=Gio.ApplicationFlags.FLAGS_NONE,
        )

    def do_activate(self):
        win = self.props.active_window
        if not win:
            win = PaletteEditorWindow(self)
        win.present()


def main() -> int:
    app = PaletteEditorApp()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
