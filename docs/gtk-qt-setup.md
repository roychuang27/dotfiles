# GTK, Qt, KDE, and Session Setup Guide

Technical reference covering every toolkit integration point, the root causes of past issues, fresh-machine setup steps, and full verification procedures.

## 1. Architecture Map

| Subsystem / Consumer | Tracked Config File(s) | Runtime / Non-File State (Noctalia / `gsettings` / `systemd`) |
|---|---|---|
| **Session Environment (systemd)** | `.config/environment.d/90-gtk-qt.conf` | Read at login by `30-systemd-environment-d-generator`; `80-appmenu-gtk-module.sh` masked to `/dev/null` and live vars pushed via `dbus-update-activation-environment --systemd` when changed |
| **Mango Compositor** | `.config/mango/config.conf` | Sets `cursor_size=24`, `cursor_theme`, `env=...`, `QT_QPA_PLATFORMTHEME=kde`, and `XDG_CURRENT_DESKTOP=mango:wlroots`; hot-reload with `mmsg dispatch reload_config` |
| **XDG Desktop Portals** | `.config/xdg-desktop-portal/portals.conf` | `xdg-desktop-portal.service` (`gtk` default, `wlr` ScreenCast/Screenshot, `Inhibit=none`), preventing `xdg-desktop-portal-kde` from overriding GTK/wlroots portals |
| **GTK 2** | `.gtkrc-2.0` | Plain RC file (`Celestial-Sea-Dark`, `Papirus-Dark`, `Adwaita Sans 11`, `Posy_Cursor_Black_125_175` @ `24`, `rgba="none"`) |
| **GTK 3** | `.config/gtk-3.0/settings.ini` | Uses `/usr/share/themes/Celestial-Sea-Dark` (ensure no stale `~/.themes/Celestial-Sea-Dark` copy shadows it); `gsettings` (`dconf`) persisted with `prefer-dark` |
| **GTK 4 / libadwaita** | `.config/gtk-4.0/settings.ini` | Symlinks `~/.config/gtk-4.0/{assets,gtk.css,gtk-dark.css}` -> `/usr/share/themes/Celestial-Sea-Dark/gtk-4.0/*` and `dconf` `color-scheme='prefer-dark'` |
| **XWayland / X11 GTK** | `.config/xsettingsd/xsettingsd.conf` | Provides XSETTINGS (`Net/ThemeName`, `Net/IconThemeName`, `Gtk/FontName`, `Gtk/CursorThemeSize`, `Xft/*`) when `xsettingsd` is installed/running |
| **`nwg-look`** | `.config/nwg-look/config` | `"flatpak-install-current-gtk-theme": false` prevents creating stale `~/.themes` copies |
| **Flatpak** | `.local/share/flatpak/overrides/global` | Exposes `xdg-config/gtk-3.0:ro`, `xdg-config/gtk-4.0:ro`, `xdg-data/icons:ro`, `~/.themes:ro` + `GTK_THEME` / `ICON_THEME` |
| **Qt 6 (`plasma-integration`)** | `.config/kdeglobals`, `.config/environment.d/90-gtk-qt.conf` | Uses `QT_QPA_PLATFORMTHEME=kde` with `breeze` + `plasma-integration`, reading `BreezeDark`, `widgetStyle=Breeze`, `Icons/Theme=Papirus-Dark`, and fonts directly from `kdeglobals` |
| **Qt 5 (`plasma5-integration`)** | `.config/kdeglobals`, `.config/environment.d/90-gtk-qt.conf` | Uses `QT_QPA_PLATFORMTHEME=kde` with `breeze5` + `plasma5-integration`, reading `BreezeDark` and `Breeze` style from `kdeglobals` |
| **KDE Frameworks & Polkit** | `.config/kdeglobals`, `.local/state/noctalia/settings.toml` | Official `BreezeDark` applied to `kdeglobals` (`plasma-apply-colorscheme BreezeDark`); Noctalia keeps `builtin_ids = [ "mango" ]` and enables `shell.polkit_agent = true` for `pkexec` prompts |
| **Dormant `qt6ct`/`qt5ct` Fallbacks** | `.config/qt6ct/*`, `.config/qt5ct/*`, `.config/noctalia/templates*` | Kept as fallback Material 3 (`qt_fixed`) templates if ever switching back to `QT_QPA_PLATFORMTHEME=qt5ct`; inactive under `QT_QPA_PLATFORMTHEME=kde` |
| **Fontconfig** | `.config/fontconfig/fonts.conf` | Grayscale AA (`rgba=none`, `lcdnone`), `hintslight`, `autohint=false`, `0xProto` features (`calt on`, `ss01 off`), aliases (`0xProto Nerd Font Mono`, `Noto Sans CJK TC`/`JP`, `Noto Serif CJK TC`) |
| **Cursor Fallback** | `.local/share/icons/default/index.theme` | Sets `Inherits=Posy_Cursor_Black_125_175` for XCursor/toolkits falling back to `default` |

---

## 2. Root Causes & Traps to Avoid

1. **XDG Desktop Portal `UseIn` fallback, `Inhibit` spam, and `xdg-desktop-portal-kde`**
   - `xdg-desktop-portal-gtk` does not implement `ScreenCast` or `Screenshot`, and its `Inhibit` backend fails under wlroots (`A backend call failed: Inhibiting other than idle not supported`).
   - Meanwhile, setting `XDG_CURRENT_DESKTOP=wlroots` in Mango bypassed `/usr/share/xdg-desktop-portal/mango-portals.conf`, and installing `plasma-integration` pulls in `xdg-desktop-portal-kde`.
   - Fix: Set `default=gtk`, `ScreenCast=wlr`, `Screenshot=wlr`, `Inhibit=none` in `portals.conf`, and keep `XDG_CURRENT_DESKTOP=mango:wlroots` + `XDG_SESSION_DESKTOP=mango` in Mango.

2. **`appmenu-gtk-module` generator pollution**
   - `cargo-tauri` pulls in `appmenu-gtk-module`, whose `/usr/lib/systemd/user-environment-generators/80-appmenu-gtk-module.sh` injects `GTK_MODULES=appmenu-gtk-module` and `UBUNTU_MENUPROXY=1` into `systemd --user`.
   - Fix: Mask `~/.config/systemd/user-environment-generators/80-appmenu-gtk-module.sh -> /dev/null` and set `UBUNTU_MENUPROXY=0`. Because `systemctl --user unset-environment` cannot remove variables set by an environment generator in an already-running session, also run `systemctl --user set-environment GTK_MODULES=` if `GTK_MODULES` is still present in a live session.

3. **Native `QT_QPA_PLATFORMTHEME=kde` vs dormant `qt5ct`/`qt6ct` fallbacks**
   - Qt5, Qt6, and KDE Frameworks apps now share native Breeze Dark styling via `QT_QPA_PLATFORMTHEME=kde`, `breeze`, `breeze5`, `plasma-integration`, and `plasma5-integration`.
   - Both `90-gtk-qt.conf` and `mango/config.conf` must mirror `QT_QPA_PLATFORMTHEME=kde` (and live D-Bus/`systemd --user` env updated via `dbus-update-activation-environment --systemd` if changed in a running session).
   - If ever testing `qt5ct`/`qt6ct` again as a fallback: Qt5 cannot load `qt6ct` (so `qt5ct` is used for both), keep `stylesheets=@Invalid()` (stock `/usr/share/qt6ct/qss/` breaks dark scrollbars/palettes), keep `$HOME/...` in `color_scheme_path`, and never copy Qt6 16-field `QFont` strings (weight `400`) into `qt5ct.conf` (10-field weight `50`).

4. **Noctalia `kcolorscheme` conflicts & built-in Polkit agent**
   - Enabling Noctalia's built-in `"kcolorscheme"` template writes `~/.local/share/color-schemes/noctalia.colors` and overwrites `~/.config/kdeglobals` with `ColorScheme=noctalia` — and if `[General]` already existed in `kdeglobals`, it creates a duplicate `[General]` group that breaks Noctalia's own post-action (`duplicate or empty group at kdeglobals`).
   - Fix: Keep `builtin_ids = [ "mango" ]` (do **not** enable `"kcolorscheme"` or `"qt"`) and keep a single `[General]` section in `~/.config/kdeglobals`.
   - Noctalia's built-in Polkit agent (`[shell] polkit_agent = true`) provides the GUI authentication prompt for `pkexec` without needing `polkit-kde-agent`. (Note: hot-reloading Noctalia via `noctalia msg config-reload` can trip a D-Bus `secret service` burst if KWallet/Secret Service is active; launching `noctalia` fresh applies config changes cleanly.)

5. **KDE Frameworks `BreezeDark` & icons**
   - Apply the official Breeze Dark palette via `plasma-apply-colorscheme BreezeDark` and keep `[KDE] widgetStyle=Breeze`, `[General] ColorScheme=BreezeDark`, and `[Icons] Theme=Papirus-Dark` in `~/.config/kdeglobals`.
   - Without `[Icons] Theme=Papirus-Dark`, `KIconTheme::initTheme()` falls back to `breeze` icons instead of `Papirus-Dark`.
   - Avoid per-app `[UiSettings] ColorScheme=...` overrides in KDE app `*rc` files (such as `okularrc`) so all KDE apps inherit `kdeglobals` uniformly.

6. **Stale `~/.themes` shadow copy & GTK dark preference**
   - `nwg-look` previously had `"flatpak-install-current-gtk-theme": true`, which created an outdated copy at `~/.themes/Celestial-Sea-Dark` shadowing `/usr/share/themes/Celestial-Sea-Dark`. Keep `"flatpak-install-current-gtk-theme": false` and remove `~/.themes/Celestial-Sea-Dark` if it reappears.
   - Keep `gtk-application-prefer-dark-theme=1` in both GTK3 and GTK4 `settings.ini` alongside `dconf` `color-scheme='prefer-dark'`.
   - Under `libadwaita`, `Adw.init()` internally overrides `GtkSettings` `gtk-theme-name` to `'Adwaita-empty'` (while reading `~/.config/gtk-4.0/gtk.css` and `color-scheme`), whereas plain GTK4 apps use `'Celestial-Sea-Dark'`.

7. **Fontconfig contradictions & cursor size snapping**
   - `fonts.conf` previously combined `hinting=true`, `autohint=true`, `hintstyle=hintnone`, and `dpi=102`, contradicting Wayland/GTK/Qt 96 DPI * 1.5x fractional scaling and GTK's `hintslight` / `grayscale` (`rgba=none`) settings.
   - `Posy_Cursor_Black_125_175` ships bitmap sizes `[32, 48, 64, 96, 128]`. Previously `XCURSOR_SIZE=18` conflicted with `cursor_size=27` across Mango/GTK/dconf. Unifying on `24` picks `32px` at 1.5x and `48px` at 2x cleanly across compositor, GTK, Qt, and XWayland.

8. **Fcitx5 IM across Qt5, Qt6, GTK, and XWayland**
   - On Wayland (`zwp_text_input_manager_v3`), Qt 6.7+ uses `QT_IM_MODULES="wayland;fcitx;ibus"` (selecting `QtWaylandClient::QWaylandInputContext`), while Qt5 uses `QT_IM_MODULE=fcitx` (`fcitx::QFcitxPlatformInputContext`) and XWayland uses `XMODIFIERS=@im=fcitx`.
   - `fcitx5-gtk` is not installed; GTK3/GTK4 native Wayland uses `im-wayland.so`, so `GTK_IM_MODULE` is intentionally left unset unless `fcitx5-gtk` is installed for XWayland GTK apps.

---

## 3. Reproducing on Another Computer (Arch Linux)

1. **Install required and optional packages**:
   ```sh
   # Core GTK / Qt / KDE Breeze / Portal / Fonts / IME / Icons
   sudo pacman -S gtk3 gtk4 breeze breeze5 plasma-integration plasma5-integration \
     papirus-icon-theme breeze-icons \
     xdg-desktop-portal xdg-desktop-portal-gtk xdg-desktop-portal-wlr \
     fcitx5 fcitx5-qt fcitx5-chewing adwaita-fonts ttf-0xproto-nerd noto-fonts-cjk

   # Optional packages (GTK X11/IME + dormant qt5ct/qt6ct fallback)
   sudo pacman -S fcitx5-gtk xsettingsd qt6ct qt5ct

   # AUR packages
   paru -S celestial-gtk-theme posy-improved-cursors mangowm-git noctalia
   ```

2. **Clone and deploy dotfiles**:
   ```sh
   git clone <your-dotfiles-repo> ~/Projects/dotfiles
   cd ~/Projects/dotfiles
   python3 push_to_home.py
   ```
   *(If pulling updates back from `$HOME` later, always preview with `python3 pull_from_home.py --dry-run` first.)*

3. **Apply host-level non-file state once**:
   ```sh
   # GTK / GNOME gsettings (dconf)
   gsettings set org.gnome.desktop.interface color-scheme 'prefer-dark'
   gsettings set org.gnome.desktop.interface gtk-theme 'Celestial-Sea-Dark'
   gsettings set org.gnome.desktop.interface icon-theme 'Papirus-Dark'
   gsettings set org.gnome.desktop.interface font-name 'Adwaita Sans 11'
   gsettings set org.gnome.desktop.interface monospace-font-name '0xProto Nerd Font Mono 11'
   gsettings set org.gnome.desktop.interface cursor-theme 'Posy_Cursor_Black_125_175'
   gsettings set org.gnome.desktop.interface cursor-size 24
   gsettings set org.gnome.desktop.interface font-antialiasing 'grayscale'
   gsettings set org.gnome.desktop.interface font-hinting 'slight'
   gsettings set org.gnome.desktop.interface font-rgba-order 'rgb'

   # GTK4 theme symlinks + remove any stale ~/.themes shadow copy
   mkdir -p ~/.config/gtk-4.0
   for item in assets gtk.css gtk-dark.css; do
     ln -sfn "/usr/share/themes/Celestial-Sea-Dark/gtk-4.0/$item" "$HOME/.config/gtk-4.0/$item"
   done
   rm -rf ~/.themes/Celestial-Sea-Dark

   # Mask appmenu-gtk-module user-environment-generator
   mkdir -p ~/.config/systemd/user-environment-generators
   ln -sfn /dev/null ~/.config/systemd/user-environment-generators/80-appmenu-gtk-module.sh

   # Ensure Breeze Dark + Breeze widget style + Papirus-Dark icons in kdeglobals
   plasma-apply-colorscheme BreezeDark
   kwriteconfig6 --file kdeglobals --group KDE --key widgetStyle Breeze
   kwriteconfig6 --file kdeglobals --group Icons --key Theme Papirus-Dark
   kwriteconfig6 --file kdeglobals --group General --key ColorScheme BreezeDark

   # Push updated env to live D-Bus & systemd --user if already inside a graphical session
   dbus-update-activation-environment --systemd \
     QT_QPA_PLATFORM="wayland;xcb" QT_QPA_PLATFORMTHEME=kde \
     QT_IM_MODULE=fcitx QT_IM_MODULES="wayland;fcitx;ibus" \
     XMODIFIERS="@im=fcitx" XCURSOR_THEME=Posy_Cursor_Black_125_175 \
     XCURSOR_SIZE=24 UBUNTU_MENUPROXY=0
   ```

4. **Log into Mango + Noctalia** (or relogin after initial setup so all processes inherit `environment.d` and Mango's `env=` block), and verify `settings.toml` keeps `polkit_agent = true` and `builtin_ids = [ "mango" ]`.

---

## 4. Full Verification Checklist

```sh
# Noctalia, Polkit agent & KDE Breeze Dark config
noctalia config validate
noctalia msg config-get shell.polkit_agent
kreadconfig6 --file kdeglobals --group General --key ColorScheme
kreadconfig6 --file kdeglobals --group KDE --key widgetStyle
kreadconfig6 --file kdeglobals --group Icons --key Theme
kreadconfig6 --file kdeglobals --group Colors:Window --key BackgroundNormal
kreadconfig6 --file kdeglobals --group Colors:View --key BackgroundNormal
grep -c '^\[General\]' ~/.config/kdeglobals

# Qt6 & KDE icon resolution
QT_QPA_PLATFORMTHEME=kde QT_QPA_PLATFORM=offscreen qtdiag6 | grep -A 38 '^Theme:'
QT_QPA_PLATFORMTHEME=kde QT_LOGGING_RULES="kf.iconthemes=true;qt.gui.icon.loader=true" QT_QPA_PLATFORM=offscreen okular --version

# Qt5 & Qt6 Fcitx5 IM probing
QT_IM_MODULE=fcitx QT_IM_MODULES="wayland;fcitx;ibus" fcitx5-qt5-immodule-probing
QT_IM_MODULE=fcitx QT_IM_MODULES="wayland;fcitx;ibus" fcitx5-qt6-immodule-probing

# GTK3, plain GTK4, and libadwaita
python3 - <<'PY'
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
Gtk.init([])
s = Gtk.Settings.get_default()
for k in ["gtk-theme-name","gtk-application-prefer-dark-theme","gtk-icon-theme-name","gtk-font-name","gtk-cursor-theme-name","gtk-cursor-theme-size","gtk-xft-hintstyle","gtk-xft-rgba","gtk-modules"]:
    print(f"GTK3 {k} = {s.get_property(k)!r}")
PY
python3 - <<'PY'
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk
Gtk.init()
s = Gtk.Settings.get_default()
print("Plain GTK4 theme/dark:", s.get_property("gtk-theme-name"), s.get_property("gtk-application-prefer-dark-theme"))
PY
python3 - <<'PY'
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw
Adw.init()
print("Adw dark:", Adw.StyleManager.get_default().get_dark())
PY

# Fontconfig, systemd generators, environment, portals, gsettings
fc-match -f 'sans: %{family} hint=%{hinting} style=%{hintstyle} rgba=%{rgba} auto=%{autohint} dpi=%{dpi}\n' sans-serif
fc-match -f 'mono: %{family} hint=%{hinting} style=%{hintstyle} rgba=%{rgba} auto=%{autohint} dpi=%{dpi}\n' monospace
/usr/lib/systemd/user-environment-generators/30-systemd-environment-d-generator
ls -la ~/.config/systemd/user-environment-generators/80-appmenu-gtk-module.sh
systemctl --user show-environment | grep -E 'QT_|XMODIFIERS|XCURSOR|UBUNTU_MENUPROXY|GTK_MODULES|XDG_CURRENT_DESKTOP'
systemctl --user is-active xdg-desktop-portal xdg-desktop-portal-gtk xdg-desktop-portal-wlr
journalctl --user -u xdg-desktop-portal --since "5 min ago" --no-pager
gsettings get org.gnome.desktop.interface color-scheme
gsettings get org.gnome.desktop.interface cursor-size

# Dotfiles sync state
python3 ~/Projects/dotfiles/pull_from_home.py --dry-run
```
