# Command catalog: built-in system actions + user-defined commands + MRU sorting.

use history.nu

const USER_COMMANDS_FILE = "~/.config/command-palette/commands.toml"

def self-bin []: nothing -> string {
    "~/Vibe/bin/command-palette" | path expand
}

export def builtin-commands []: nothing -> table {
    let me = (self-bin)
    [
        # ── Window & MangoWM ─────────────────────────────────────────────────
        { id: "wm.floating", category: "Window", title: "Toggle Floating", icon: "window-new", cmd: ["mmsg", "dispatch", "togglefloating"], terminal: false }
        { id: "wm.fullscreen", category: "Window", title: "Toggle Fullscreen", icon: "view-fullscreen", cmd: ["mmsg", "dispatch", "togglefullscreen"], terminal: false }
        { id: "wm.fakefullscreen", category: "Window", title: "Toggle Fake Fullscreen", icon: "view-fullscreen", cmd: ["mmsg", "dispatch", "togglefakefullscreen"], terminal: false }
        { id: "wm.maximize", category: "Window", title: "Toggle Maximize Screen", icon: "view-fullscreen", cmd: ["mmsg", "dispatch", "togglemaximizescreen"], terminal: false }
        { id: "wm.overlay", category: "Window", title: "Toggle Overlay", icon: "window-duplicate", cmd: ["mmsg", "dispatch", "toggleoverlay"], terminal: false }
        { id: "wm.global", category: "Window", title: "Toggle Global (Sticky)", icon: "window-pin", cmd: ["mmsg", "dispatch", "toggleglobal"], terminal: false }
        { id: "wm.overview", category: "Window", title: "Toggle Workspace Overview", icon: "view-grid-symbolic", cmd: ["mmsg", "dispatch", "toggleworkspaceoverview"], terminal: false }
        { id: "wm.switcher", category: "Window", title: "Open Window Switcher", icon: "preferences-system-windows", cmd: ["noctalia", "msg", "window-switcher"], terminal: false }
        { id: "wm.scratchpad", category: "Window", title: "Toggle Scratchpad", icon: "window-minimize", cmd: ["mmsg", "dispatch", "toggle_scratchpad"], terminal: false }
        { id: "wm.restore_min", category: "Window", title: "Restore Minimized Window", icon: "window-restore", cmd: ["mmsg", "dispatch", "restore_minimized,0"], terminal: false }
        { id: "wm.layout", category: "Window", title: "Switch Layout", icon: "view-dual-symbolic", cmd: ["mmsg", "dispatch", "switch_layout"], terminal: false }
        { id: "wm.dwindle_split", category: "Window", title: "Toggle Dwindle Split", icon: "view-dual-symbolic", cmd: ["mmsg", "dispatch", "dwindle_toggle_current_split"], terminal: false }
        { id: "display.scale_pick", category: "Display", title: "Set Display Scale (Picker)", icon: "video-display", cmd: [$me, "--action", "wlscale"], terminal: false }
        { id: "display.scale_up", category: "Display", title: "Scale Display Up (+0.25)", icon: "zoom-in", cmd: [$me, "--action", "wlscale +0.25"], terminal: false }
        { id: "display.scale_down", category: "Display", title: "Scale Display Down (-0.25)", icon: "zoom-out", cmd: [$me, "--action", "wlscale -0.25"], terminal: false }
        { id: "wm.dpms_off", category: "Display", title: "Turn Monitors Off (DPMS)", icon: "video-display", cmd: ["noctalia", "msg", "dpms-off"], terminal: false }
        { id: "wm.reload", category: "MangoWM", title: "Reload MangoWM Config", icon: "view-refresh", cmd: ["mmsg", "dispatch", "reload_config"], terminal: false }

        # ── Config & Developer Tools ─────────────────────────────────────────
        { id: "cfg.edit", category: "Config", title: "Edit Config File (cf)", icon: "accessories-text-editor", cmd: [$me, "--action", "cf"], terminal: false }
        { id: "cfg.repro_doc", category: "Config", title: "View Reproduction & Docs (Zettlr)", icon: "zettlr", cmd: [$me, "--action", "repro-docs"], terminal: false }
        { id: "cfg.dotfiles_status", category: "Config", title: "Dotfiles Status (Dry Run)", icon: "folder-sync", cmd: [$me, "--action", "dotfiles-status"], terminal: false }
        { id: "cfg.sync_dotfiles", category: "Config", title: "Sync Dotfiles (Pull from Home)", icon: "folder-sync", cmd: [$me, "--action", "sync-dotfiles"], terminal: false }
        { id: "tool.tmux_cleanup", category: "Tools", title: "Clean Up Idle Tmux Sessions (tmux-cleanup)", icon: "utilities-terminal", cmd: [$me, "--action", "tmux-cleanup"], terminal: false }

        # ── Input & Hardware ─────────────────────────────────────────────────
        { id: "input.touchpad", category: "Input", title: "Toggle Touchpad On/Off", icon: "input-touchpad", cmd: ["sh", "-c", "noctalia msg plugin roychuang/touchpad_gesture:status focused toggle || mmsg dispatch toggle_trackpad_enable"], terminal: false }
        { id: "input.kbd_layout", category: "Input", title: "Cycle Keyboard Layout", icon: "input-keyboard", cmd: ["noctalia", "msg", "keyboard-layout-cycle"], terminal: false }
        { id: "input.kbd_backlight", category: "Input", title: "Toggle Keyboard Backlight", icon: "keyboard-brightness", cmd: ["noctalia", "msg", "keyboard-backlight-toggle"], terminal: false }
        { id: "power.cycle", category: "Power", title: "Cycle Power Profile", icon: "battery-good", cmd: ["noctalia", "msg", "power-cycle"], terminal: false }
        { id: "power.performance", category: "Power", title: "Power Profile: Performance", icon: "battery-full-charged", cmd: ["noctalia", "msg", "power-set", "performance"], terminal: false }
        { id: "power.balanced", category: "Power", title: "Power Profile: Balanced", icon: "battery-good", cmd: ["noctalia", "msg", "power-set", "balanced"], terminal: false }
        { id: "power.saver", category: "Power", title: "Power Profile: Power Saver", icon: "battery-low", cmd: ["noctalia", "msg", "power-set", "power-saver"], terminal: false }

        # ── Audio & Media ────────────────────────────────────────────────────
        { id: "media.chooser", category: "Media", title: "Choose Active Media Source", icon: "multimedia-player", cmd: [(("~/Vibe/bin/media-chooser" | path expand))], terminal: false }
        { id: "media.toggle", category: "Media", title: "Play / Pause Media", icon: "media-playback-start", cmd: ["noctalia", "msg", "media", "toggle"], terminal: false }
        { id: "media.next", category: "Media", title: "Next Track", icon: "media-skip-forward", cmd: ["noctalia", "msg", "media", "next"], terminal: false }
        { id: "media.prev", category: "Media", title: "Previous Track", icon: "media-skip-backward", cmd: ["noctalia", "msg", "media", "previous"], terminal: false }
        { id: "audio.mute", category: "Audio", title: "Toggle Speaker Mute", icon: "audio-volume-muted", cmd: ["noctalia", "msg", "volume-mute"], terminal: false }
        { id: "audio.mic_mute", category: "Audio", title: "Toggle Microphone Mute", icon: "microphone-sensitivity-muted", cmd: ["noctalia", "msg", "mic-mute"], terminal: false }
        { id: "audio.panel", category: "Audio", title: "Open Audio Control Panel", icon: "audio-speakers", cmd: ["noctalia", "msg", "panel-toggle", "control-center", "audio"], terminal: false }

        # ── Capture & Utilities ──────────────────────────────────────────────
        { id: "cap.region", category: "Capture", title: "Screenshot Region", icon: "applets-screenshooter", cmd: ["noctalia", "msg", "screenshot-region"], terminal: false }
        { id: "cap.fullscreen", category: "Capture", title: "Screenshot Fullscreen", icon: "applets-screenshooter", cmd: ["noctalia", "msg", "screenshot-fullscreen"], terminal: false }
        { id: "cap.window", category: "Capture", title: "Screenshot Focused Window", icon: "applets-screenshooter", cmd: ["noctalia", "msg", "screenshot-window"], terminal: false }
        { id: "cap.annotate", category: "Capture", title: "Screenshot & Annotate", icon: "accessories-text-editor", cmd: ["noctalia", "msg", "screenshot-annotate"], terminal: false }
        { id: "cap.draw", category: "Capture", title: "Screen Annotator (Live Draw)", icon: "draw-freehand", cmd: ["noctalia", "msg", "annotate"], terminal: false }
        { id: "cap.flameshot", category: "Capture", title: "Flameshot GUI", icon: "flameshot", cmd: ["env", "QT_QPA_PLATFORM=xcb", "QT_ENABLE_HIGHDPI_SCALING=0", "flameshot", "gui"], terminal: false }
        { id: "cap.color", category: "Capture", title: "Pick Screen Color (Hex)", icon: "color-picker", cmd: ["noctalia", "msg", "color-pick"], terminal: false }
        { id: "clip.history", category: "Clipboard", title: "Open Clipboard History", icon: "edit-paste", cmd: ["noctalia", "msg", "panel-toggle", "clipboard"], terminal: false }
        { id: "clip.clear", category: "Clipboard", title: "Clear Clipboard History", icon: "edit-clear", cmd: ["noctalia", "msg", "clipboard-clear"], terminal: false }
        { id: "tool.qr", category: "Tools", title: "QR Popup", icon: "view-barcode-qr", cmd: [(("~/Vibe/bin/qr_popup" | path expand))], terminal: false }
        { id: "tool.clip_drop", category: "Tools", title: "Clip Drop", icon: "edit-paste", cmd: [(("~/Vibe/bin/clip_drop" | path expand))], terminal: false }
        { id: "tool.scanner", category: "Tools", title: "Document Scanner", icon: "scanner", cmd: [(("~/Vibe/bin/document_scanner" | path expand))], terminal: false }
        { id: "tool.mime", category: "Tools", title: "MIME Manager", icon: "preferences-desktop-filetype-association", cmd: [(("~/Vibe/bin/mime-manager" | path expand))], terminal: false }
        { id: "tool.warp_geo", category: "Tools", title: "WARP GeoIP Check (Notify)", icon: "network-vpn", cmd: [$me, "--action", "warp-geo"], terminal: false }
        { id: "tool.btop", category: "Tools", title: "System Monitor (btop)", icon: "utilities-system-monitor", cmd: ["mmsg", "dispatch", "toggle_named_scratchpad,foot-btop,none,footclient --app-id=foot-btop -e btop"], terminal: false }

        # ── Noctalia & Appearance ────────────────────────────────────────────
        { id: "ui.theme_toggle", category: "Appearance", title: "Toggle Dark / Light Mode", icon: "weather-clear-night", cmd: ["noctalia", "msg", "theme-mode-toggle"], terminal: false }
        { id: "ui.nightlight", category: "Appearance", title: "Toggle Night Light", icon: "redshift-status-on", cmd: ["noctalia", "msg", "nightlight-toggle"], terminal: false }
        { id: "ui.nightlight_force", category: "Appearance", title: "Toggle Forced Night Light", icon: "redshift-status-on", cmd: ["noctalia", "msg", "nightlight-force-toggle"], terminal: false }
        { id: "ui.wall_next", category: "Wallpaper", title: "Next Wallpaper", icon: "preferences-desktop-wallpaper", cmd: ["noctalia", "msg", "wallpaper-next"], terminal: false }
        { id: "ui.wall_prev", category: "Wallpaper", title: "Previous Wallpaper", icon: "preferences-desktop-wallpaper", cmd: ["noctalia", "msg", "wallpaper-previous"], terminal: false }
        { id: "ui.wall_rand", category: "Wallpaper", title: "Random Wallpaper", icon: "preferences-desktop-wallpaper", cmd: ["noctalia", "msg", "wallpaper-random"], terminal: false }
        { id: "ui.bar_toggle", category: "Noctalia", title: "Toggle Status Bar", icon: "preferences-desktop", cmd: ["noctalia", "msg", "bar-toggle"], terminal: false }
        { id: "ui.dock_toggle", category: "Noctalia", title: "Toggle Dock", icon: "preferences-desktop", cmd: ["noctalia", "msg", "dock-toggle"], terminal: false }
        { id: "ui.caffeine", category: "Noctalia", title: "Toggle Caffeine (Keep Awake)", icon: "caffeine", cmd: ["noctalia", "msg", "caffeine-toggle"], terminal: false }
        { id: "ui.dnd", category: "Notifications", title: "Toggle Do Not Disturb", icon: "notifications-disabled", cmd: ["noctalia", "msg", "notification-dnd-toggle"], terminal: false }
        { id: "ui.notif_clear", category: "Notifications", title: "Clear Active Notifications", icon: "edit-clear", cmd: ["noctalia", "msg", "notification-clear-active"], terminal: false }
        { id: "ui.emoji", category: "Noctalia", title: "Emoji Picker", icon: "face-smile", cmd: ["noctalia", "msg", "panel-toggle", "launcher", "/emo"], terminal: false }
        { id: "ui.control_center", category: "Noctalia", title: "Toggle Control Center", icon: "preferences-system", cmd: ["noctalia", "msg", "panel-toggle", "control-center"], terminal: false }
        { id: "ui.settings", category: "Noctalia", title: "Open Noctalia Settings", icon: "preferences-system", cmd: ["noctalia", "msg", "settings-open"], terminal: false }
        { id: "ui.reload", category: "Noctalia", title: "Reload Noctalia Config", icon: "view-refresh", cmd: ["noctalia", "msg", "config-reload"], terminal: false }
        { id: "ui.templates", category: "Noctalia", title: "Apply Theme Templates", icon: "preferences-desktop-theme", cmd: ["noctalia", "msg", "templates-apply"], terminal: false }

        # ── Network & Connectivity ───────────────────────────────────────────
        { id: "net.wifi", category: "Network", title: "Toggle Wi-Fi", icon: "network-wireless", cmd: ["noctalia", "msg", "wifi-toggle"], terminal: false }
        { id: "net.bt", category: "Network", title: "Toggle Bluetooth", icon: "bluetooth", cmd: ["noctalia", "msg", "bluetooth-toggle"], terminal: false }
        { id: "net.toggle", category: "Network", title: "Toggle Active Network", icon: "network-wired", cmd: ["noctalia", "msg", "network-toggle"], terminal: false }

        # ── Session & Palette ────────────────────────────────────────────────
        { id: "sys.curtain", category: "Session", title: "Display Curtain", icon: "system-lock-screen", cmd: [(("~/Vibe/bin/noctalia-curtain" | path expand))], terminal: false }
        { id: "sys.session_menu", category: "Session", title: "Open Session Menu", icon: "system-shutdown", cmd: ["noctalia", "msg", "panel-toggle", "session"], terminal: false }
        { id: "sys.lock", category: "Session", title: "Lock Screen", icon: "system-lock-screen", cmd: ["noctalia", "msg", "session", "lock"], terminal: false }
        { id: "sys.suspend", category: "Session", title: "Suspend System", icon: "system-suspend", cmd: ["noctalia", "msg", "session", "suspend"], terminal: false }
        { id: "sys.reboot", category: "Session", title: "Reboot System", icon: "system-reboot", cmd: ["noctalia", "msg", "session", "reboot"], terminal: false }
        { id: "sys.shutdown", category: "Session", title: "Shutdown System", icon: "system-shutdown", cmd: ["noctalia", "msg", "session", "shutdown"], terminal: false }
        { id: "palette.edit", category: "Palette", title: "Edit Custom Commands (~/.config/command-palette/commands.toml)", icon: "accessories-text-editor", cmd: ["kitty", "--single-instance", "nu", "-c", "mkdir ~/.config/command-palette; ^($env.EDITOR? | default 'nvim') ~/.config/command-palette/commands.toml"], terminal: false }
    ]
}

export def load-user-commands []: nothing -> table {
    let path = ($USER_COMMANDS_FILE | path expand)
    if not ($path | path exists) {
        return []
    }
    try {
        let parsed = (open $path)
        let cmds = ($parsed | get -o command | default [])
        $cmds | enumerate | each {|row|
            let item = $row.item
            let raw_cmd = ($item | get -o cmd | default "")
            let cmd_list = if ($raw_cmd | describe | str starts-with "list") {
                $raw_cmd
            } else {
                ["sh", "-c", ($raw_cmd | into string)]
            }
            {
                id: ($item | get -o id | default $"user.($row.index)")
                category: ($item | get -o category | default "Custom")
                title: ($item | get -o title | default "Unnamed Command")
                icon: ($item | get -o icon | default "utilities-terminal")
                cmd: $cmd_list
                terminal: ($item | get -o terminal | default false)
            }
        }
    } catch {
        []
    }
}

export def all-commands []: nothing -> table {
    let hist = (history load)
    let combined = ((builtin-commands) | append (load-user-commands))
    $combined
    | enumerate
    | each {|row|
        let item = $row.item
        let last_used = ($hist | get -o $item.id | default 0)
        $item
        | insert last_used $last_used
        | insert _order $row.index
        | insert label $"($item.category)  ›  ($item.title)"
    }
    | sort-by {|r| [(-1 * $r.last_used), $r._order] }
    | reject _order
}
