#!/usr/bin/env nu
# command-palette — System-wide Command Palette for MangoWM + Noctalia.

use lib/ui.nu
use lib/history.nu
use lib/registry.nu
use lib/actions

def execute-command [item: record]: nothing -> nothing {
    history record-use $item.id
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
    --list                   # List all available commands and exit
    --run: string = ""       # Run the first command matching this substring
    --action: string = ""    # Run a built-in native action (cf, tmux-cleanup, wlscale [arg], warp-geo)
] {
    if ($action | is-not-empty) {
        actions dispatch $action $ui
        return
    }

    let commands = (registry all-commands)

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
        execute-command ($matches | first)
        return
    }

    let selected = (ui pick-command $commands $ui)
    if $selected != null {
        execute-command $selected
    }
}
