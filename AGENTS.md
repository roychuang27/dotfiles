# Agent Guide — Dotfiles Repository

Repo-level entry point for AI agents working in `~/Projects/dotfiles`. Read this before modifying configs or syncing with `$HOME`.

## 1. System & Desktop Stack

- **OS / Compositor**: Arch Linux running `mango` (`mangowm-git`, wlroots Wayland compositor; `eDP-1` 1920x1080 @ `1.5` scale) + `xwayland-satellite :11`.
- **Shell & Theming**: `noctalia` (`polkit_agent = true`, `pure_black_dark = true`, wallpaper-driven Material 3 palette via `m3-rainbow`).
- **IME / Shell / Core Apps**: `fcitx5` (`fcitx5-chewing`, `fcitx5-qt`), `nushell` default shell, `kitty` / `foot`, `helix`, `fuzzel`, `dolphin` / `okular` / `gwenview` / `krita`.

## 2. Sync Mechanism & Safety Rules

- **`watching_files.txt`**: Lists `$HOME`-relative files/directories tracked by the repo (`#` comments are skipped).
- **`pull_from_home.py`** (`$HOME -> repo`): Copies differing files using `shutil.copy2` with **no prompt and no backup**. Always run `python3 pull_from_home.py --dry-run` and check diffs first. It does not remove files from the repo if deleted in `$HOME`.
- **`push_to_home.py`** (`repo -> $HOME`): Deploys watched paths using `shutil.copy2` (preserving executable bits) and prompts `[b]ackup & override, [s]kip` into `.backup/` on conflicts.
- **Never track symlinks or binary DBs in `watching_files.txt`**:
  - `~/.config/gtk-4.0/{assets,gtk.css,gtk-dark.css}` (symlinks to `/usr/share/themes/Celestial-Sea-Dark/gtk-4.0/*`)
  - `~/.config/systemd/user-environment-generators/80-appmenu-gtk-module.sh` (symlink to `/dev/null`)
  - `~/.config/dconf/user` (binary GSettings/dconf database)
  - These are host-level non-file state applied via the one-time setup commands in `docs/gtk-qt-setup.md`.
- **Beware machine-specific drift**: `.config/mango/config.conf` (`disable_trackpad`, `blur`, `monitor_rule`), `.local/state/noctalia/settings.toml` (GUI-managed runtime/layout state), and generated files under `.local/share/applications/` (`mimeinfo.cache`, `intent.cache`) may differ intentionally across hosts.
- **Git policy**: Never run `git commit` or `git push` unless explicitly instructed by the user.

## 3. GTK, Qt, KDE & Environment Invariants

Detailed root-cause history, architecture map, and fresh-machine instructions live in `docs/gtk-qt-setup.md`. Preserve these invariants:

- **Visual baseline**: Qt/KDE widget style `Breeze` and color scheme `BreezeDark` (via native KDE platform theme), GTK theme `Celestial-Sea-Dark` (from `/usr/share/themes`), icons `Papirus-Dark` (Noctalia `papirus-icons`), cursors `Posy_Cursor_Black_125_175` size `24`, UI font `Adwaita Sans 11`, monospace `0xProto Nerd Font Mono 11`, CJK fallback `Noto Sans CJK TC` / `Noto Sans CJK JP`.
- **Session environment (keep mirrored)**:
  - `.config/environment.d/90-gtk-qt.conf` — double-quote values containing `;` (`QT_QPA_PLATFORM="wayland;xcb"`, `QT_IM_MODULES="wayland;fcitx;ibus"`).
  - `.config/mango/config.conf` — uses `env=KEY,VALUE` (`remove_comment` strips `#`, not `;`). `mmsg dispatch reload_config` hot-reloads Mango config, but running processes and `systemd --user` keep startup env until `dbus-update-activation-environment --systemd` or relogin.
- **Qt5 & Qt6 (`plasma-integration` / `plasma5-integration`)**:
  - Keep `QT_QPA_PLATFORMTHEME=kde` mirrored in `.config/environment.d/90-gtk-qt.conf` and `.config/mango/config.conf`.
  - Uses `breeze`, `breeze5`, `plasma-integration`, and `plasma5-integration` so Qt6, Qt5, and KDE apps read `~/.config/kdeglobals` directly (`widgetStyle=Breeze`, `ColorScheme=BreezeDark`, `Icons/Theme=Papirus-Dark`, and user fonts).
  - `.config/qt5ct/*`, `.config/qt6ct/*`, and `.config/noctalia/templates*` remain tracked as dormant fallback configs (inactive while `QT_QPA_PLATFORMTHEME=kde` is active).
- **Noctalia + KDE (`kdeglobals`)**:
  - Keep `builtin_ids = [ "mango" ]`, `community_ids = [ "papirus-icons" ]`, and `polkit_agent = true` in `.local/state/noctalia/settings.toml`. **Do not** re-enable built-in `"kcolorscheme"` (it overwrites `kdeglobals` with `noctalia` colors and risks duplicate `[General]` sections) or built-in `"qt"`.
  - Keep a single `[General]` section in `~/.config/kdeglobals` (`ColorScheme=BreezeDark` + fonts), `[KDE] widgetStyle=Breeze`, `[Icons] Theme=Papirus-Dark`, and official BreezeDark `[Colors:*]` / `[ColorEffects:*]` / `[WM]` sections (applied via `plasma-apply-colorscheme BreezeDark`). Do not remove `[Icons] Theme=Papirus-Dark` (otherwise `KIconTheme::initTheme()` falls back to `breeze`), and avoid per-app `[UiSettings] ColorScheme=...` overrides in KDE app `*rc` files (e.g. `okularrc`) so apps inherit the system default.
  - Apply Noctalia template changes via `noctalia config validate && noctalia msg config-reload && noctalia msg templates-apply`.
- **GTK2 / GTK3 / GTK4 & `appmenu-gtk-module`**:
  - Keep `gtk-application-prefer-dark-theme=1`, `gtk-xft-rgba=none` (GTK3/GTK2/`xsettingsd`), and `"flatpak-install-current-gtk-theme": false` in `.config/nwg-look/config` so `nwg-look` does not recreate stale shadow copies in `~/.themes/Celestial-Sea-Dark` (if present, remove `~/.themes/Celestial-Sea-Dark`).
  - Keep `80-appmenu-gtk-module.sh` masked to `/dev/null` and `UBUNTU_MENUPROXY=0` (`cargo-tauri` pulls in `appmenu-gtk-module`). Note: `systemctl --user unset-environment` cannot remove generator-set variables in a live session; run `systemctl --user set-environment GTK_MODULES=` if `GTK_MODULES` is still present.
  - Note: under `libadwaita`, `Adw.init()` sets `GtkSettings` `gtk-theme-name` to `'Adwaita-empty'` while honoring `~/.config/gtk-4.0/gtk.css` and `org.gnome.desktop.interface color-scheme`; plain GTK4 apps use `'Celestial-Sea-Dark'`.
- **Fcitx5 Input Method**:
  - `QT_IM_MODULE=fcitx` (Qt5), `QT_IM_MODULES="wayland;fcitx;ibus"` (Qt 6.7+ native `zwp_text_input_manager_v3` with `fcitx` fallback), `XMODIFIERS=@im=fcitx` (XWayland XIM). Do not set `GTK_IM_MODULE=fcitx` unless `fcitx5-gtk` is installed.
- **Portals, Fontconfig & Cursors**:
  - `.config/xdg-desktop-portal/portals.conf`: `default=gtk`, `ScreenCast=wlr`, `Screenshot=wlr`, `Inhibit=none`, paired with `XDG_CURRENT_DESKTOP=mango:wlroots`. This also keeps `xdg-desktop-portal-kde` (pulled in by `plasma-integration`) from overriding GTK/wlroots portals.
  - `.config/fontconfig/fonts.conf`: grayscale AA (`rgba=none`, `lcdnone`), `hintslight`, `autohint=false`, no hardcoded `dpi` (aligned with 96 DPI * 1.5x scaling).
  - `Posy_Cursor_Black_125_175` only ships `[32, 48, 64, 96, 128]` bitmaps; size `24` aligns compositor, XCursor, and GTK/Qt cleanly (`18` and `27` diverge across 1x/1.5x).

## 4. Quick Verification Commands

```sh
# 1. Noctalia config, Polkit agent & KDE Breeze Dark settings
noctalia config validate
noctalia msg config-get shell.polkit_agent
kreadconfig6 --file kdeglobals --group General --key ColorScheme
kreadconfig6 --file kdeglobals --group KDE --key widgetStyle
kreadconfig6 --file kdeglobals --group Icons --key Theme
kreadconfig6 --file kdeglobals --group Colors:Window --key BackgroundNormal

# 2. Qt6 + KDE icon theme + Fcitx5 IM probing
QT_QPA_PLATFORMTHEME=kde QT_QPA_PLATFORM=offscreen qtdiag6 | grep -A 35 '^Theme:'
QT_QPA_PLATFORMTHEME=kde QT_LOGGING_RULES="kf.iconthemes=true;qt.gui.icon.loader=true" QT_QPA_PLATFORM=offscreen okular --version
QT_IM_MODULE=fcitx QT_IM_MODULES="wayland;fcitx;ibus" fcitx5-qt5-immodule-probing
QT_IM_MODULE=fcitx QT_IM_MODULES="wayland;fcitx;ibus" fcitx5-qt6-immodule-probing

# 3. Fontconfig, systemd env, and portals
fc-match -f 'sans: %{family} hint=%{hinting} style=%{hintstyle} rgba=%{rgba} auto=%{autohint} dpi=%{dpi}\n' sans-serif
fc-match -f 'mono: %{family} hint=%{hinting} style=%{hintstyle} rgba=%{rgba} auto=%{autohint} dpi=%{dpi}\n' monospace
/usr/lib/systemd/user-environment-generators/30-systemd-environment-d-generator
systemctl --user show-environment | grep -E 'QT_|XMODIFIERS|XCURSOR|UBUNTU_MENUPROXY|GTK_MODULES|XDG_CURRENT_DESKTOP'
journalctl --user -u xdg-desktop-portal --since "5 min ago" --no-pager

# 4. Sync dry-run check
python3 ~/Projects/dotfiles/pull_from_home.py --dry-run
```
