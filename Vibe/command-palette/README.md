# System-Wide Command Palette

A fast, modular, MRU-sorted system-wide command palette for MangoWM + Noctalia, bound to `Super+Shift+P`.

## Structure

```
command-palette/
├── command-palette.nu      # CLI entrypoint (symlinked at ~/Vibe/bin/command-palette)
├── README.md
└── lib/
    ├── ui.nu               # Picker backends (fuzzel w/ lock-retry, noctalia dmenu, fzf)
    ├── history.nu          # MRU history (~/.cache/command-palette/history.json)
    ├── registry.nu         # Built-in catalog + custom commands.toml loader + MRU sorting
    └── actions/
        ├── mod.nu          # Built-in action dispatcher
        ├── cf.nu           # Config file picker (watching_files.txt)
        ├── tmux_cleanup.nu # Kill idle detached tmux sessions
        ├── wlscale.nu      # Wayland display scale control (wlr-randr)
        └── warp_geo.nu     # Cloudflare WARP vs Google GeoIP notification probe
```

## Usage

```nu
command-palette                     # Open with fuzzel (default)
command-palette --ui noctalia       # Open with noctalia dmenu
command-palette --ui fzf            # Open in terminal with fzf
command-palette --list              # Print all available commands
command-palette --run touchpad      # Execute first matching command
command-palette --action cf         # Run a native built-in action directly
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
