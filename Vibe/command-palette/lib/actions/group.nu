# Generic sub-palette group picker (handles noctalia-ipc, mangowm-ipc, and any custom group).

use ../ui.nu
use ../history.nu
use ../layout.nu
use ../registry.nu

export def invoke [group_id: string, ui_backend: string = "fuzzel"]: nothing -> nothing {
    let cfg = (layout load)
    let group_meta = ($cfg.groups | get -o $group_id | default { title: $group_id, category: "Group", icon: "preferences-system" })
    let items = (registry group-commands $group_id)

    if ($items | is-empty) {
        ^notify-send -a command-palette $"($group_meta.title)" "No items assigned to this group." o+e>| ignore
        return
    }

    let prompt = $"($group_meta.title | str lowercase) ❯ "
    let placeholder = $"($group_meta.title)..."
    let selected = (ui pick-command $items $ui_backend --prompt $prompt --placeholder $placeholder)
    if $selected == null {
        return
    }

    history record-use $selected.id
    let argv = $selected.cmd
    if ($argv | is-empty) {
        return
    }
    if ($selected.terminal? | default false) {
        let cmd_str = ($argv | str join " ")
        ^setsid -f kitty --single-instance nu -c $"($cmd_str); print ''; input 'Press Enter to close...'" o+e>| ignore
    } else {
        let prog = ($argv | first)
        let args = ($argv | skip 1)
        ^setsid -f $prog ...$args o+e>| ignore
    }
}
