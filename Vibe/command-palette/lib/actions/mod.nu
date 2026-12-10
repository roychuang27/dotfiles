# Built-in native action dispatcher.

use cf.nu
use tmux_cleanup.nu
use wlscale.nu
use warp_geo.nu
use sync_dotfiles.nu
use repro_docs.nu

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
        _ => { error make { msg: $"Unknown built-in action '($action)'" } }
    }
}
