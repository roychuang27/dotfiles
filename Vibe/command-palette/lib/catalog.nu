# Single source of truth for all built-in commands and IPCs.
# Each entry defines a `default_group`: "top", "noctalia-ipc", "mangowm-ipc", or "hidden".

def self-bin []: nothing -> string {
    "~/Vibe/bin/command-palette" | path expand
}

export def builtin-catalog []: nothing -> list<record> {
    let me = (self-bin)
    [
        # ── Window & MangoWM ─────────────────────────────────────────────────
        { id: "wm.floating", category: "Window", title: "Toggle Floating", icon: "window-new", cmd: ["mmsg", "dispatch", "togglefloating"], terminal: false, default_group: "top" }
        { id: "wm.fullscreen", category: "Window", title: "Toggle Fullscreen", icon: "view-fullscreen", cmd: ["mmsg", "dispatch", "togglefullscreen"], terminal: false, default_group: "top" }
        { id: "wm.fakefullscreen", category: "Window", title: "Toggle Fake Fullscreen", icon: "view-fullscreen", cmd: ["mmsg", "dispatch", "togglefakefullscreen"], terminal: false, default_group: "mangowm-ipc" }
        { id: "wm.maximize", category: "Window", title: "Toggle Maximize Screen", icon: "view-fullscreen", cmd: ["mmsg", "dispatch", "togglemaximizescreen"], terminal: false, default_group: "top" }
        { id: "wm.overlay", category: "Window", title: "Toggle Overlay", icon: "window-duplicate", cmd: ["mmsg", "dispatch", "toggleoverlay"], terminal: false, default_group: "mangowm-ipc" }
        { id: "wm.global", category: "Window", title: "Toggle Global (Sticky)", icon: "window-pin", cmd: ["mmsg", "dispatch", "toggleglobal"], terminal: false, default_group: "mangowm-ipc" }
        { id: "wm.overview", category: "Window", title: "Toggle Workspace Overview", icon: "view-grid-symbolic", cmd: ["mmsg", "dispatch", "toggleworkspaceoverview"], terminal: false, default_group: "top" }
        { id: "wm.switcher", category: "Window", title: "Open Window Switcher", icon: "preferences-system-windows", cmd: ["noctalia", "msg", "window-switcher"], terminal: false, default_group: "top" }
        { id: "wm.scratchpad", category: "Window", title: "Toggle Scratchpad", icon: "window-minimize", cmd: ["mmsg", "dispatch", "toggle_scratchpad"], terminal: false, default_group: "mangowm-ipc" }
        { id: "wm.restore_min", category: "Window", title: "Restore Minimized Window", icon: "window-restore", cmd: ["mmsg", "dispatch", "restore_minimized,0"], terminal: false, default_group: "mangowm-ipc" }
        { id: "wm.layout", category: "Window", title: "Switch Layout", icon: "view-dual-symbolic", cmd: ["mmsg", "dispatch", "switch_layout"], terminal: false, default_group: "mangowm-ipc" }
        { id: "wm.dwindle_split", category: "Window", title: "Toggle Dwindle Split", icon: "view-dual-symbolic", cmd: ["mmsg", "dispatch", "dwindle_toggle_current_split"], terminal: false, default_group: "mangowm-ipc" }
        { id: "wm.reload", category: "MangoWM", title: "Reload MangoWM Config", icon: "view-refresh", cmd: ["mmsg", "dispatch", "reload_config"], terminal: false, default_group: "mangowm-ipc" }

        # ── Display ──────────────────────────────────────────────────────────
        { id: "display.scale_pick", category: "Display", title: "Set Display Scale (Picker)", icon: "video-display", action: "wlscale", cmd: [$me, "--action", "wlscale"], terminal: false, default_group: "top" }
        { id: "display.scale_up", category: "Display", title: "Scale Display Up (+0.25)", icon: "zoom-in", action: "wlscale +0.25", cmd: [$me, "--action", "wlscale +0.25"], terminal: false, default_group: "top" }
        { id: "display.scale_down", category: "Display", title: "Scale Display Down (-0.25)", icon: "zoom-out", action: "wlscale -0.25", cmd: [$me, "--action", "wlscale -0.25"], terminal: false, default_group: "top" }

        # ── Config & Developer Tools ─────────────────────────────────────────
        { id: "cfg.edit", category: "Config", title: "Edit Config File (cf)", icon: "accessories-text-editor", action: "cf", cmd: [$me, "--action", "cf"], terminal: false, default_group: "top" }
        { id: "cfg.repro_doc", category: "Config", title: "View Reproduction & Docs (Zettlr)", icon: "zettlr", cmd: [$me, "--action", "repro-docs"], terminal: false, default_group: "top" }
        { id: "cfg.dotfiles_status", category: "Config", title: "Dotfiles Status (Dry Run)", icon: "folder-sync", cmd: [$me, "--action", "dotfiles-status"], terminal: false, default_group: "top" }
        { id: "cfg.sync_dotfiles", category: "Config", title: "Sync Dotfiles (Pull from Home)", icon: "folder-sync", cmd: [$me, "--action", "sync-dotfiles"], terminal: false, default_group: "top" }
        { id: "tool.tmux_cleanup", category: "Tools", title: "Clean Up Idle Tmux Sessions (tmux-cleanup)", icon: "utilities-terminal", cmd: [$me, "--action", "tmux-cleanup"], terminal: false, default_group: "top" }

        # ── Input & Hardware ─────────────────────────────────────────────────
        { id: "input.touchpad", category: "Input", title: "Toggle Touchpad On/Off", icon: "input-touchpad", cmd: ["sh", "-c", "noctalia msg plugin roychuang/touchpad_gesture:status focused toggle || mmsg dispatch toggle_trackpad_enable"], terminal: false, default_group: "top" }
        { id: "input.kbd_backlight", category: "Input", title: "Toggle Keyboard Backlight", icon: "keyboard-brightness", cmd: ["noctalia", "msg", "keyboard-backlight-toggle"], terminal: false, default_group: "top" }
        { id: "power.performance", category: "Power", title: "Power Profile: Performance", icon: "battery-full-charged", cmd: ["noctalia", "msg", "power-set", "performance"], terminal: false, default_group: "top" }
        { id: "power.balanced", category: "Power", title: "Power Profile: Balanced", icon: "battery-good", cmd: ["noctalia", "msg", "power-set", "balanced"], terminal: false, default_group: "top" }
        { id: "power.saver", category: "Power", title: "Power Profile: Power Saver", icon: "battery-low", cmd: ["noctalia", "msg", "power-set", "power-saver"], terminal: false, default_group: "top" }

        # ── Media ────────────────────────────────────────────────────────────
        { id: "media.chooser", category: "Media", title: "Choose Active Media Source", icon: "multimedia-player", cmd: [(("~/Vibe/bin/media-chooser" | path expand))], terminal: false, default_group: "top" }

        # ── Capture & Utilities ──────────────────────────────────────────────
        { id: "cap.region", category: "Capture", title: "Screenshot Region", icon: "applets-screenshooter", cmd: ["noctalia", "msg", "screenshot-region"], terminal: false, default_group: "top" }
        { id: "cap.flameshot", category: "Capture", title: "Flameshot GUI", icon: "flameshot", cmd: ["env", "QT_QPA_PLATFORM=xcb", "QT_ENABLE_HIGHDPI_SCALING=0", "flameshot", "gui"], terminal: false, default_group: "top", replaces_desktop: ["org.flameshot.Flameshot.desktop"] }
        { id: "cap.color", category: "Capture", title: "Pick Screen Color (Hex)", icon: "color-picker", cmd: ["noctalia", "msg", "color-pick"], terminal: false, default_group: "top" }
        { id: "clip.history", category: "Clipboard", title: "Open Clipboard History", icon: "edit-paste", cmd: ["noctalia", "msg", "panel-toggle", "clipboard"], terminal: false, default_group: "top" }
        { id: "tool.qr", category: "Tools", title: "QR Popup", icon: "view-barcode-qr", cmd: [(("~/Vibe/bin/qr_popup" | path expand))], terminal: false, default_group: "top" }
        { id: "tool.clip_drop", category: "Tools", title: "Clip Drop", icon: "edit-paste", cmd: [(("~/Vibe/bin/clip_drop" | path expand))], terminal: false, default_group: "top" }
        { id: "tool.scanner", category: "Tools", title: "Document Scanner", icon: "scanner", cmd: [(("~/Vibe/bin/document_scanner" | path expand))], terminal: false, default_group: "top" }
        { id: "tool.mime", category: "Tools", title: "MIME Manager", icon: "preferences-desktop-filetype-association", cmd: [(("~/Vibe/bin/mime-manager" | path expand))], terminal: false, default_group: "top", replaces_desktop: ["mime-manager.desktop"] }
        { id: "tool.warp_geo", category: "Tools", title: "WARP GeoIP Check (Notify)", icon: "network-vpn", cmd: [$me, "--action", "warp-geo"], terminal: false, default_group: "top" }
        { id: "tool.btop", category: "Tools", title: "System Monitor (btop)", icon: "utilities-system-monitor", cmd: ["mmsg", "dispatch", "toggle_named_scratchpad,foot-btop,none,footclient --app-id=foot-btop -e btop"], terminal: false, default_group: "top", replaces_desktop: ["btop.desktop"] }

        # ── Runners, Noctalia & Notifications ────────────────────────────────
        { id: "run.exec", category: "Run", title: "Run Executable (PATH)", icon: "system-run", action: "run-exec", cmd: [$me, "--action", "run-exec"], terminal: false, default_group: "top" }
        { id: "ui.caffeine", category: "Noctalia", title: "Toggle Caffeine (Keep Awake)", icon: "caffeine", cmd: ["noctalia", "msg", "caffeine-toggle"], terminal: false, default_group: "top" }
        { id: "ui.dnd", category: "Notifications", title: "Toggle Do Not Disturb", icon: "notifications-disabled", cmd: ["noctalia", "msg", "notification-dnd-toggle"], terminal: false, default_group: "top" }
        { id: "ui.notif_clear", category: "Notifications", title: "Clear Active Notifications", icon: "edit-clear", cmd: ["noctalia", "msg", "notification-clear-active"], terminal: false, default_group: "top" }

        # ── Session & Palette ────────────────────────────────────────────────
        { id: "sys.curtain", category: "Session", title: "Display Curtain", icon: "system-lock-screen", cmd: [(("~/Vibe/bin/noctalia-curtain" | path expand))], terminal: false, default_group: "top" }
        { id: "sys.lock", category: "Session", title: "Lock Screen", icon: "system-lock-screen", cmd: ["noctalia", "msg", "session", "lock"], terminal: false, default_group: "top" }
        { id: "sys.suspend", category: "Session", title: "Suspend System", icon: "system-suspend", cmd: ["noctalia", "msg", "session", "suspend"], terminal: false, default_group: "top" }
        { id: "sys.reboot", category: "Session", title: "Reboot System", icon: "system-reboot", cmd: ["noctalia", "msg", "session", "reboot"], terminal: false, default_group: "top" }
        { id: "sys.shutdown", category: "Session", title: "Shutdown System", icon: "system-shutdown", cmd: ["noctalia", "msg", "session", "shutdown"], terminal: false, default_group: "top" }
        { id: "palette.editor", category: "Palette", title: "Configure Palette Layout (GUI Editor)", icon: "preferences-system", cmd: ["python3", (("~/Vibe/command-palette/editor/editor.py" | path expand))], terminal: false, default_group: "top" }
        { id: "palette.edit", category: "Palette", title: "Edit Custom Commands (~/.config/command-palette/commands.toml)", icon: "accessories-text-editor", cmd: ["kitty", "--single-instance", "nu", "-c", "mkdir ~/.config/command-palette; ^($env.EDITOR? | default 'nvim') ~/.config/command-palette/commands.toml"], terminal: false, default_group: "top" }

        # ── Folded Noctalia IPCs (default_group: "noctalia-ipc") ─────────────
        { id: "ui.theme_toggle", category: "Appearance", title: "Toggle Dark / Light Mode (theme-mode-toggle)", icon: "weather-clear-night", cmd: ["noctalia", "msg", "theme-mode-toggle"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.nightlight", category: "Appearance", title: "Toggle Night Light (nightlight-toggle)", icon: "redshift-status-on", cmd: ["noctalia", "msg", "nightlight-toggle"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.nightlight_force", category: "Appearance", title: "Toggle Forced Night Light (nightlight-force-toggle)", icon: "redshift-status-on", cmd: ["noctalia", "msg", "nightlight-force-toggle"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.nightlight_temp_clear", category: "Appearance", title: "Reset Night Light Temperature (nightlight-temperature-clear)", icon: "redshift-status-on", cmd: ["noctalia", "msg", "nightlight-temperature-clear"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.wall_next", category: "Wallpaper", title: "Next Wallpaper (wallpaper-next)", icon: "preferences-desktop-wallpaper", cmd: ["noctalia", "msg", "wallpaper-next"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.wall_prev", category: "Wallpaper", title: "Previous Wallpaper (wallpaper-previous)", icon: "preferences-desktop-wallpaper", cmd: ["noctalia", "msg", "wallpaper-previous"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.wall_rand", category: "Wallpaper", title: "Random Wallpaper (wallpaper-random)", icon: "preferences-desktop-wallpaper", cmd: ["noctalia", "msg", "wallpaper-random"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.bar_toggle", category: "Noctalia", title: "Toggle Status Bar (bar-toggle)", icon: "preferences-desktop", cmd: ["noctalia", "msg", "bar-toggle"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.bar_hide", category: "Noctalia", title: "Hide Status Bar (bar-hide)", icon: "preferences-desktop", cmd: ["noctalia", "msg", "bar-hide"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.bar_show", category: "Noctalia", title: "Show Status Bar (bar-show)", icon: "preferences-desktop", cmd: ["noctalia", "msg", "bar-show"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.bar_reserve", category: "Noctalia", title: "Toggle Bar Reserve Space (bar-reserve-toggle)", icon: "preferences-desktop", cmd: ["noctalia", "msg", "bar-reserve-toggle"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.dock_toggle", category: "Noctalia", title: "Toggle Dock (dock-toggle)", icon: "preferences-desktop", cmd: ["noctalia", "msg", "dock-toggle"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.dock_hide", category: "Noctalia", title: "Hide Dock (dock-hide)", icon: "preferences-desktop", cmd: ["noctalia", "msg", "dock-hide"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.dock_show", category: "Noctalia", title: "Show Dock (dock-show)", icon: "preferences-desktop", cmd: ["noctalia", "msg", "dock-show"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.dock_reload", category: "Noctalia", title: "Reload Dock Config (dock-reload)", icon: "view-refresh", cmd: ["noctalia", "msg", "dock-reload"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.desktop_widgets_toggle", category: "Noctalia", title: "Toggle Desktop Widgets (desktop-widgets-toggle)", icon: "preferences-desktop", cmd: ["noctalia", "msg", "desktop-widgets-toggle"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.desktop_widgets_edit", category: "Noctalia", title: "Toggle Desktop Widgets Editor (desktop-widgets-toggle-edit)", icon: "preferences-desktop", cmd: ["noctalia", "msg", "desktop-widgets-toggle-edit"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.lockscreen_widgets_edit", category: "Noctalia", title: "Toggle Lockscreen Widgets Editor (lockscreen-widgets-toggle-edit)", icon: "system-lock-screen", cmd: ["noctalia", "msg", "lockscreen-widgets-toggle-edit"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.emoji", category: "Noctalia", title: "Emoji Picker (panel-toggle launcher /emo)", icon: "face-smile", cmd: ["noctalia", "msg", "panel-toggle", "launcher", "/emo"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.control_center", category: "Noctalia", title: "Toggle Control Center (panel-toggle control-center)", icon: "preferences-system", cmd: ["noctalia", "msg", "panel-toggle", "control-center"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.panel_close", category: "Noctalia", title: "Close Active Panel (panel-close)", icon: "window-close", cmd: ["noctalia", "msg", "panel-close"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.settings", category: "Noctalia", title: "Open Noctalia Settings (settings-open)", icon: "preferences-system", cmd: ["noctalia", "msg", "settings-open"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.settings_toggle", category: "Noctalia", title: "Toggle Noctalia Settings (settings-toggle)", icon: "preferences-system", cmd: ["noctalia", "msg", "settings-toggle"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.reload", category: "Noctalia", title: "Reload Noctalia Config (config-reload)", icon: "view-refresh", cmd: ["noctalia", "msg", "config-reload"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.templates", category: "Noctalia", title: "Apply Theme Templates (templates-apply)", icon: "preferences-desktop-theme", cmd: ["noctalia", "msg", "templates-apply"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.greeter_sync", category: "Noctalia", title: "Sync Noctalia Greeter (greeter-sync)", icon: "system-users", cmd: ["noctalia", "msg", "greeter-sync"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.osd_toggle", category: "Noctalia", title: "Toggle OSD Popups (osd-toggle)", icon: "preferences-desktop", cmd: ["noctalia", "msg", "osd-toggle"], terminal: false, default_group: "noctalia-ipc" }
        { id: "cap.fullscreen", category: "Capture", title: "Screenshot Fullscreen (screenshot-fullscreen)", icon: "applets-screenshooter", cmd: ["noctalia", "msg", "screenshot-fullscreen"], terminal: false, default_group: "noctalia-ipc" }
        { id: "cap.window", category: "Capture", title: "Screenshot Focused Window (screenshot-window)", icon: "applets-screenshooter", cmd: ["noctalia", "msg", "screenshot-window"], terminal: false, default_group: "noctalia-ipc" }
        { id: "cap.annotate", category: "Capture", title: "Screenshot & Annotate (screenshot-annotate)", icon: "accessories-text-editor", cmd: ["noctalia", "msg", "screenshot-annotate"], terminal: false, default_group: "noctalia-ipc" }
        { id: "cap.draw", category: "Capture", title: "Screen Annotator / Live Draw (annotate)", icon: "draw-freehand", cmd: ["noctalia", "msg", "annotate"], terminal: false, default_group: "noctalia-ipc" }
        { id: "clip.clear", category: "Clipboard", title: "Clear Clipboard History (clipboard-clear)", icon: "edit-clear", cmd: ["noctalia", "msg", "clipboard-clear"], terminal: false, default_group: "noctalia-ipc" }
        { id: "media.toggle", category: "Media", title: "Play / Pause Media (media toggle)", icon: "media-playback-start", cmd: ["noctalia", "msg", "media", "toggle"], terminal: false, default_group: "noctalia-ipc" }
        { id: "media.next", category: "Media", title: "Next Track (media next)", icon: "media-skip-forward", cmd: ["noctalia", "msg", "media", "next"], terminal: false, default_group: "noctalia-ipc" }
        { id: "media.prev", category: "Media", title: "Previous Track (media previous)", icon: "media-skip-backward", cmd: ["noctalia", "msg", "media", "previous"], terminal: false, default_group: "noctalia-ipc" }
        { id: "audio.mute", category: "Audio", title: "Toggle Speaker Mute (volume-mute)", icon: "audio-volume-muted", cmd: ["noctalia", "msg", "volume-mute"], terminal: false, default_group: "noctalia-ipc" }
        { id: "audio.mic_mute", category: "Audio", title: "Toggle Microphone Mute (mic-mute)", icon: "microphone-sensitivity-muted", cmd: ["noctalia", "msg", "mic-mute"], terminal: false, default_group: "noctalia-ipc" }
        { id: "audio.panel", category: "Audio", title: "Open Audio Control Panel (panel-toggle control-center audio)", icon: "audio-speakers", cmd: ["noctalia", "msg", "panel-toggle", "control-center", "audio"], terminal: false, default_group: "noctalia-ipc" }
        { id: "net.wifi", category: "Network", title: "Toggle Wi-Fi (wifi-toggle)", icon: "network-wireless", cmd: ["noctalia", "msg", "wifi-toggle"], terminal: false, default_group: "noctalia-ipc" }
        { id: "net.bt", category: "Network", title: "Toggle Bluetooth (bluetooth-toggle)", icon: "bluetooth", cmd: ["noctalia", "msg", "bluetooth-toggle"], terminal: false, default_group: "noctalia-ipc" }
        { id: "net.toggle", category: "Network", title: "Toggle Active Network (network-toggle)", icon: "network-wired", cmd: ["noctalia", "msg", "network-toggle"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.notif_clear_hist", category: "Notifications", title: "Clear Notification History (notification-clear-history)", icon: "edit-clear", cmd: ["noctalia", "msg", "notification-clear-history"], terminal: false, default_group: "noctalia-ipc" }
        { id: "ui.notif_invoke_latest", category: "Notifications", title: "Invoke Latest Notification (notification-invoke-latest)", icon: "preferences-desktop-notification", cmd: ["noctalia", "msg", "notification-invoke-latest"], terminal: false, default_group: "noctalia-ipc" }
        { id: "input.kbd_layout", category: "Input", title: "Cycle Keyboard Layout (keyboard-layout-cycle)", icon: "input-keyboard", cmd: ["noctalia", "msg", "keyboard-layout-cycle"], terminal: false, default_group: "noctalia-ipc" }
        { id: "power.cycle", category: "Power", title: "Cycle Power Profile (power-cycle)", icon: "battery-good", cmd: ["noctalia", "msg", "power-cycle"], terminal: false, default_group: "noctalia-ipc" }
        { id: "wm.dpms_off", category: "Display", title: "Turn Monitors Off (dpms-off)", icon: "video-display", cmd: ["noctalia", "msg", "dpms-off"], terminal: false, default_group: "noctalia-ipc" }
        { id: "wm.dpms_on", category: "Display", title: "Turn Monitors On (dpms-on)", icon: "video-display", cmd: ["noctalia", "msg", "dpms-on"], terminal: false, default_group: "noctalia-ipc" }
        { id: "sys.session_menu", category: "Session", title: "Open Session Menu (panel-toggle session)", icon: "system-shutdown", cmd: ["noctalia", "msg", "panel-toggle", "session"], terminal: false, default_group: "noctalia-ipc" }
    ]
}
