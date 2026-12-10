# AGENTS.md — Collaborating on `noctalia-curtain`

Instructions and engineering invariants for AI agents working in `/home/roychuang/Vibe/noctalia-curtain`.

---

## 1. Repository & Environment Conventions

- **Workspace location**: This repo lives in `~/Vibe/noctalia-curtain` (the agent working directory). Do **not** move or duplicate it into `~/Projects/` or install binaries into `~/.local/bin/`.
- **Executable symlink**: `build.nu` installs the compiled binary symlink at `~/Vibe/bin/noctalia-curtain` (which is on `PATH`).
- **Build command (Nushell)**:
  ```nu
  nu /home/roychuang/Vibe/noctalia-curtain/build.nu
  ```
  Always rebuild after C++ changes and confirm zero compiler errors (builds with `g++ -std=c++20 -O2 -Wall -Wextra`).
- **Interactive testing**: Do **not** launch `noctalia-curtain` fullscreen from an agent shell tool (it grabs the overlay layer and keyboard focus across outputs). Build cleanly, verify with static checks or non-GUI tests if needed, and ask the user to test interactively via `Super+u` (or `noctalia-curtain --toggle`).
- **MangoWM config**: If you ever edit `~/.config/mango/config.conf`, always validate it with `mango -p`.
- **Shared memory (Hindsight)**: Check Hindsight (`recall` / `reflect`) before making architectural changes or debugging compositor/Noctalia quirks, and `retain` any new non-obvious fixes or user preferences.

---

## 2. Architecture & Module Ownership

Keep changes cleanly scoped to the responsible module:

| File | Responsibility |
| --- | --- |
| `src/main.cpp` | Wayland client lifecycle (`wl_registry`, `zwlr_layer_shell_v1`, `wp_fractional_scale_v1`, `wp_viewport`, `wp_cursor_shape_v1`, `zwp_idle_inhibit_manager_v1`), `wl_surface_frame` VSync scheduling, triple-buffered SHM (`ShmBuffer buffers[3]`), XKB keyboard + pointer hit-testing, single-instance `--toggle` IPC, CLI parsing. |
| `src/renderer.hpp`, `src/renderer.cpp` | Full-res pre-baked wallpaper (`prepareWallpaper`), top-left `Red Hat Display` clock/date, bottom-right 2-column frosted widget card (left ~62%: media + play bar; right ~38%: weather + unlock/session buttons), final whole-screen brightness breathing dimming pass. |
| `src/blur.hpp`, `src/blur.cpp` | High-precision linear-light floating-point 4-pass Gaussian blur (Kovesi) + tint + top-left scrim + TPDF Interleaved Gradient Noise dithering (`processBlurredBackground`). |
| `src/config.hpp`, `src/config.cpp` | Reads `~/.local/state/noctalia/settings.toml`, resolves Noctalia-first color palettes (with KDE/Qt fallback), parses `~/.cache/noctalia/weather.json`, and executes session actions. |
| `src/media.hpp`, `src/media.cpp` | Polls Noctalia's `dev.noctalia.Mpris` D-Bus service with `libplayerctl` fallback; downloads remote `mpris:artUrl` album art asynchronously via `libcurl` without blocking the Wayland event loop. |
| `src/inhibitor.hpp`, `src/inhibitor.cpp` | RAII `systemd-logind` D-Bus `Inhibit("idle:sleep", ..., "block")` fd holder (paired with Wayland `zwp_idle_inhibit_manager_v1` in `main.cpp`). |
| `src/json.hpp` | Self-contained header-only JSON parser used by `config.cpp`. |
| `build.nu` | Nushell build script invoking `wayland-scanner`, `gcc`, `pkg-config`, and `g++`. |

---

## 3. Critical Invariants (Do Not Break)

### Rendering & Frame Pacing
- **Never re-blur or upscale the wallpaper per frame**: `CurtainRenderer::prepareWallpaper(path, physW, physH, cfg)` pre-composites the blurred wallpaper, tint, and top-left scrim once at full physical resolution (`physW x physH`). Per-frame `render()` must blit it with a single 1:1 `CAIRO_OPERATOR_SOURCE` copy.
- **Keep native Wayland VSync + triple buffering**: Redraws in `src/main.cpp` are paced by `wl_surface_frame` callbacks (`frameDone`) using `ShmBuffer buffers[3]` so frames lock to the monitor's native refresh rate without CPU polling stutter or buffer contention.
- **Preserve fractional scaling**: Always keep `wp_fractional_scale_v1` + `wp_viewport` intact so text, icons, and the pre-baked wallpaper remain crisp at HiDPI/fractional scales.
- **Never block the main Wayland loop**: Network I/O (album art downloads) and audio capture must remain off the main thread.

### Visual Design & User Preferences
- **Passwordless curtain**: Do **not** add PAM authentication, password inputs, or lock-screen security prompts. This is intentionally a quick-dismiss display curtain.
- **No default unlock hint**: Keep the bottom-left `"Press any key..."` hint hidden by default; only render it when the user explicitly passes `--hint <text>`.
- **Whole-screen brightness breathing only**: The breathing effect is a single final full-screen black dimming pass in `src/renderer.cpp`, controlled by:
  - `kBreathCycleSec` (currently `12.0` — user-tuned)
  - `kBreathMinBrightness` (currently `0.70` — user-tuned)
  Do **not** reintroduce per-element dynamic breathing halos or overwrite these tuned constants unless the user explicitly asks to adjust them.
- **Noctalia-first palette priority**: In `src/config.cpp`, always keep Noctalia sources ahead of KDE/Qt (`~/.cache/noctalia/curtain-colors.json` → active `[theme].source` community/custom JSON → live `~/.config/qt{6,5}ct/colors/noctalia.conf` template → newest `~/.config/noctalia/palettes/*.json` → KDE/Qt fallback). When reading `noctalia.conf`, preserve luminance-checked `onPrimary` contrast so the Unlock button label stays readable on bright accents.

### Build & Dependencies
- Keep `build.nu` self-contained and written in idiomatic Nushell (`.nu`), not Bash.
- Do not commit or hand-edit generated files in `build/`; regenerate them via `nu build.nu`.
- If adding a new `.cpp` file under `src/`, register it in `cpp_files` inside `build.nu`. If adding a new library, add its `pkg-config` name to `pkg_flags` in `build.nu`.

---

## 4. Parallel Collaboration Tips for Multi-Agent Work

When splitting work across concurrent subagents:
- Assign **disjoint file ownership** (e.g., Agent A owns `src/config.hpp` + `src/config.cpp`, Agent B owns `src/media.hpp` + `src/media.cpp`, Agent C owns `src/renderer.hpp` + `src/renderer.cpp`).
- Only one agent should edit `src/main.cpp` or `build.nu` at a time, and the primary session should run `nu /home/roychuang/Vibe/noctalia-curtain/build.nu` after integrating all changes.
