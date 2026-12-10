# Built-in native action dispatcher.

use cf.nu
use tmux_cleanup.nu
use wlscale.nu
use warp_geo.nu
use sync_dotfiles.nu
use repro_docs.nu
use group.nu
use noctalia_ipc.nu
use run_exec.nu

export def dispatch [action: string, ui_backend: string = "fuzzel"]: nothing -> nothing {
    let parts = ($action | str trim | split row -r '\s+')
    let name = ($parts | first)
    let rest = ($parts | skip 1 | str join " ")
    match $name {
        "cf" => { cf invoke $ui_backend }
        "tmux-cleanup" => { tmux_cleanup invoke }
        "wlscale" => { wlscale invoke $rest $ui_backend }
        "warp-geo" => { warp_geo invoke }
        "sync-dotfiles" => { sync_dotfiles invoke false }
        "dotfiles-status" => { sync_dotfiles invoke true }
        "repro-docs" => { repro_docs invoke }
        "group" => { group invoke $rest $ui_backend }
        "noctalia-ipc" | "noctalia-ipcs" => { noctalia_ipc invoke $ui_backend }
        "mangowm-ipc" | "mangowm-ipcs" => { group invoke "mangowm-ipc" $ui_backend }
        "run-exec" | "run" | "exec" => { run_exec invoke $ui_backend }
        "editor" => { ^setsid -f python3 ("~/Vibe/command-palette/editor/editor.py" | path expand) o+e>| ignore }
        _ => { error make { msg: $"Unknown built-in action '($action)'" } }
    }
}
