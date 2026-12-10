# System-Wide Command Palette

A fast, modular, MRU-sorted system-wide command palette and desktop app launcher for MangoWM + Noctalia, bound to `Super+R` (unified apps + commands) and `Super+Shift+P` (commands only).

## Structure

```
command-palette/
├── command-palette.nu      # CLI entrypoint (wrapped at ~/Vibe/bin/command-palette)
├── README.md
├── editor/
│   └── editor.py           # Plain GTK4 + Libadwaita GUI layout & group editor
└── lib/
    ├── ui.nu               # Picker backends (fuzzel w/ lock-retry, noctalia dmenu, fzf)
    ├── history.nu          # MRU history (~/.cache/command-palette/history.json)
    ├── layout.nu           # User layout & group overrides (~/.config/command-palette/layout.json)
    ├── catalog.nu          # Single source of truth for all built-in commands & IPCs
    ├── desktop_apps.nu     # Cached XDG .desktop application loader
    ├── registry.nu         # Catalog + .desktop apps + commands.toml + dynamic groups + MRU
    └── actions/
        ├── mod.nu          # Built-in action dispatcher
        ├── cf.nu           # Config file picker (watching_files.txt)
        ├── group.nu        # Generic sub-palette group picker (noctalia-ipc, mangowm-ipc, custom)
        ├── noctalia_ipc.nu # Noctalia IPC alias (delegates to group.nu)
        ├── run_exec.nu     # Separate $PATH executable runner (cached + MRU)
        ├── tmux_cleanup.nu # Kill idle detached tmux sessions
        ├── wlscale.nu      # Wayland display scale control (wlr-randr)
        └── warp_geo.nu     # Cloudflare WARP vs Google GeoIP notification probe
```

## Usage

```nu
command-palette                     # Open unified launcher (.desktop apps + commands)
command-palette --commands-only     # Open commands only (exclude .desktop apps)
command-palette --ui noctalia       # Open with noctalia dmenu
command-palette --ui fzf            # Open in terminal with fzf
command-palette --list              # Print all available commands and apps
command-palette --run touchpad      # Execute first matching command
command-palette --action editor     # Open the GTK4 layout & group folding GUI editor
command-palette --action cf         # Run a native built-in action directly
command-palette --action noctalia-ipc
command-palette --action mangowm-ipc
command-palette --action run-exec
command-palette --action "wlscale +0.25"
command-palette --action tmux-cleanup
command-palette --action warp-geo
```

## Custom Commands

Create `~/.config/command-palette/commands.toml`:

```toml
[[command]]
id = "custom.notes"
category = "Custom"
title = "Open Notes"
icon = "accessories-text-editor"
cmd = ["kitty", "--single-instance", "nvim", "/home/roychuang/Notes"]
terminal = false
```
