# noctalia-curtain

A native C++20 Wayland display curtain (`zwlr_layer_shell_v1`) that combines **Noctalia 5.6.0** lock screen widgets (media controls, weather, session actions, live palette & wallpaper sync) with **Silent SDDM** aesthetics, smooth whole-screen brightness breathing, and idle/sleep inhibition — without password authentication.

---

## Features

- **Multi-Monitor Layer-Shell Overlay**: Spans every connected output (`LAYER_OVERLAY`, `exclusive_zone = -1`) with full fractional scaling (`wp_fractional_scale_v1` + `wp_viewport`) and cursor shape (`wp_cursor_shape_v1`) support.
- **Noctalia-First Live Palette & Wallpaper Sync**: Reads `~/.local/state/noctalia/settings.toml` for theme mode, `pure_black_dark`, per-monitor wallpapers, blur/tint settings, and session actions, and tracks Noctalia's active color palette (wallpaper `m3-rainbow` live template, community palettes, or custom palettes) with KDE/Qt fallback.
- **High-Precision Pre-Baked Background**: Linear-light floating-point 4-pass Gaussian blur (Kovesi) + tint + top-left scrim + triangular-PDF Interleaved Gradient Noise dithering, baked once at full physical resolution (`CAIRO_OPERATOR_SOURCE` 1:1 blit per frame).
- **Native VSync Smooth Animation**: Driven by Wayland `wl_surface_frame` callbacks and triple-buffered SHM (`buffers[3]`) so animations lock to your monitor's native refresh rate.
- **Whole-Screen Brightness Breathing**: Subtle full-screen breathing dimming pass with easily tunable constants (`kBreathCycleSec` and `kBreathMinBrightness` in `src/renderer.cpp`).
- **Top-Left Clock & Date**: Clean `Red Hat Display` clock and date display (togglable via `--clock` / `--no-clock`).
- **Bottom-Right Frosted Widget Card** (2-column split: ~62% left for Media + Play Bar, ~38% right for Weather + buttons):
  - **Media & Play Bar**: Connects to Noctalia's `dev.noctalia.Mpris` D-Bus service (with `libplayerctl` fallback), asynchronously fetches/caches remote album art via `libcurl`, and renders album art, track metadata, full-width progress bar with timestamps, and playback controls.
  - **Weather**: Reads Noctalia's cached Open-Meteo weather & compact multi-day forecast (`~/.cache/noctalia/weather.json`).
  - **Unlock & Session Actions**: Primary Unlock button alongside compact icon session buttons mirroring enabled actions from Noctalia (filtering out `lock`), with hover labels.
- **Idle & Sleep Inhibition**: Combines Wayland `zwp_idle_inhibit_manager_v1` with `systemd-logind` D-Bus `Inhibit("idle:sleep", ..., "block")` while the curtain is active.

---

## Requirements

- **Compiler & Build**: `g++` (C++20), `gcc`, `pkg-config`, `wayland-scanner`, `wayland-protocols`, `nu` (Nushell)
- **Libraries**:
  - `wayland-client`, `xkbcommon`
  - `cairo`, `pangocairo`, `gdk-pixbuf-2.0`, `fontconfig`
  - `gio-2.0`, `libcurl`, `playerctl`
  - `toml++` (header-only)
- **Fonts**: `Red Hat Display` (clock/date), Noctalia's Tabler icon font (`/usr/share/noctalia/assets/fonts/`), and your configured Noctalia/system UI font.

---

## Build & Install

Run the Nushell build script:

```nu
nu /home/roychuang/Vibe/noctalia-curtain/build.nu
```

This generates Wayland protocol headers/sources into `build/`, compiles `build/noctalia-curtain` (`-std=c++20 -O2`), and symlinks it to `~/Vibe/bin/noctalia-curtain` (which is on `PATH`).

---

## Usage

```nu
noctalia-curtain [options]
```

### CLI Options

| Flag | Description |
| --- | --- |
| `--toggle` | If already running, smoothly dismiss the active instance instead of opening a new one |
| `--clock` | Show the top-left clock and date *(default: on)* |
| `--no-clock` | Hide the top-left clock and date |
| `--no-inhibit` | Do not inhibit system idle/sleep while active |
| `--strict-keys` | Only dismiss on `Space`, `Enter`, or `Escape` (ignore arbitrary keys) |
| `--blur <0.0-1.0>` | Override background blur intensity (default from Noctalia) |
| `--tint <0.0-1.0>` | Override background tint intensity (default from Noctalia) |
| `--hint <text>` | Show optional custom prompt text at the bottom-left *(hidden by default)* |
| `-h`, `--help` | Show CLI usage |

### MangoWM Keybind

In `~/.config/mango/config.conf`, `Super+u` is bound to launch/toggle `~/Vibe/bin/noctalia-curtain`.

---

## Palette Resolution Order

`src/config.cpp` loads colors in the following priority order (Noctalia first, KDE/Qt fallback):

1. `~/.cache/noctalia/curtain-colors.json` *(optional user template JSON cache)*
2. Active `[theme]` source from `~/.local/state/noctalia/settings.toml`:
   - `source = "community"` → `~/.local/state/noctalia/community-palettes/<name>.json`
   - `source = "custom"` → `~/.config/noctalia/palettes/<name>.json`
3. Noctalia's live template-generated scheme: `~/.config/qt6ct/colors/noctalia.conf` (then `qt5ct/colors/noctalia.conf`) — automatically updated by Noctalia when using `source = "wallpaper"` (`m3-rainbow`) or switching dark/light mode
4. Newest custom palette JSON in `~/.config/noctalia/palettes/*.json`
5. Fallback to KDE/Qt (`QT_QPA_PLATFORMTHEME` → `kdeglobals` → `qt6ct` → `qt5ct`)

---

## Project Structure

```text
noctalia-curtain/
├── build.nu                  # Nushell build & install script
├── protocols/                # Local Wayland XML protocol (wlr-layer-shell-unstable-v1)
├── build/                    # Generated Wayland protocol C/H files, objects, and binary
└── src/
    ├── main.cpp              # Wayland layer-shell event loop, VSync frame pacing, triple SHM buffers, input, CLI
    ├── renderer.hpp / .cpp   # Pre-baked wallpaper, clock/date, 2-column frosted card, brightness breathing
    ├── blur.hpp / .cpp       # Linear-light float 4-pass Kovesi Gaussian blur, tint, scrim, TPDF dithering
    ├── config.hpp / .cpp     # Noctalia settings.toml, palette resolution, weather cache, session actions
    ├── media.hpp / .cpp      # dev.noctalia.Mpris D-Bus client, libplayerctl fallback, async libcurl art cache
    ├── inhibitor.hpp / .cpp  # systemd-logind D-Bus Inhibit("idle:sleep", ..., "block") RAII wrapper
    └── json.hpp              # Lightweight header-only JSON parser
```
