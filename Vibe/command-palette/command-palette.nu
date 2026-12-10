#!/usr/bin/env nu
# command-palette — System-wide Command Palette for MangoWM + Noctalia.

use lib/ui.nu
use lib/history.nu
use lib/registry.nu
use lib/actions

def execute-command [item: record, ui_backend: string = "fuzzel"]: nothing -> nothing {
    history record-use $item.id
    if ($item.action? | default "" | is-not-empty) {
        actions dispatch $item.action $ui_backend
        return
    }
    let argv = $item.cmd
    if ($argv | is-empty) {
        return
    }
    if ($item.terminal? | default false) {
        let cmd_str = ($argv | str join " ")
        ^setsid -f kitty --single-instance nu -c $"($cmd_str); print ''; input 'Press Enter to close...'" o+e>| ignore
    } else {
        let prog = ($argv | first)
        let args = ($argv | skip 1)
        ^setsid -f $prog ...$args o+e>| ignore
    }
}

def main [
    --ui: string = "fuzzel"  # UI backend: fuzzel, noctalia, or fzf
    --commands-only          # Show only curated/custom commands (exclude .desktop apps)
    --list                   # List all available commands and exit
    --dump-catalog           # Print full catalog + layout as JSON (used by GUI editor)
    --run: string = ""       # Run the first command matching this substring
    --action: string = ""    # Run a built-in native action (cf, group <id>, noctalia-ipc, mangowm-ipc, run-exec, editor, ...)
] {
    if $dump_catalog {
        registry dump-catalog | to json | print
        return
    }

    if ($action | is-not-empty) {
        actions dispatch $action $ui
        return
    }

    let commands = if $commands_only {
        registry all-commands --commands-only
    } else {
        registry all-commands
    }

    if $list {
        $commands | select id category title | print
        return
    }

    if ($run | is-not-empty) {
        let q = ($run | str lowercase)
        let matches = ($commands | where {|c| ($c.label | str lowercase | str contains $q) or ($c.id | str lowercase | str contains $q) })
        if ($matches | is-empty) {
            error make { msg: $"No command matching '($run)'" }
        }
        execute-command ($matches | first) $ui
        return
    }

    let selected = (ui pick-command $commands $ui)
    if $selected != null {
        execute-command $selected $ui
    }
}
