# Command catalog: built-in system actions + desktop apps + user-defined commands + layout groups + MRU sorting.

use history.nu
use desktop_apps.nu
use catalog.nu
use layout.nu

const USER_COMMANDS_FILE = "~/.config/command-palette/commands.toml"

def self-bin []: nothing -> string {
    "~/Vibe/bin/command-palette" | path expand
}

export def load-user-commands []: nothing -> list<record> {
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
                default_group: ($item | get -o group | default "top")
                source: "user"
            }
        }
    } catch {
        []
    }
}

const GENERIC_LAUNCHERS = [
    "sh", "bash", "nu", "env", "python", "python3",
    "kitty", "foot", "footclient", "mmsg", "noctalia",
    "command-palette", "gio", "setsid"
]

def cmd-exec-bin [cmd: list<string>]: nothing -> string {
    for tok in $cmd {
        let clean = ($tok | str trim)
        if ($clean | is-empty) or $clean == "env" or ($clean | str contains "=") {
            continue
        }
        return ($clean | path basename | str lowercase)
    }
    ""
}

def dedupe-desktop-apps [apps: list<record>, curated: list<record>]: nothing -> list<record> {
    let replaced_ids = (
        $curated
        | each {|c| $c | get -o replaces_desktop | default [] }
        | flatten
        | each {|id|
            let s = ($id | str lowercase)
            if ($s | str starts-with "app.") { $s } else { $"app.($s)" }
        }
        | uniq
    )
    let curated_titles = (
        $curated
        | each {|c| $c.title | str trim | str lowercase }
        | uniq
    )
    let curated_bins = (
        $curated
        | each {|c| cmd-exec-bin ($c | get -o cmd | default []) }
        | where {|b| ($b | is-not-empty) and ($b not-in $GENERIC_LAUNCHERS) }
        | uniq
    )

    $apps | where {|app|
        let app_id = ($app.id | str lowercase)
        let app_title = ($app.title | str trim | str lowercase)
        let app_bin = ($app | get -o exec_bin | default "" | str lowercase)
        let bin_dup = (($app_bin | is-not-empty) and ($app_bin not-in $GENERIC_LAUNCHERS) and ($app_bin in $curated_bins))
        (not ($app_id in $replaced_ids)) and (not ($app_title in $curated_titles)) and (not $bin_dup)
    }
}

def all-raw-items [--include-desktop]: nothing -> list<record> {
    let builtins = (catalog builtin-catalog | each {|r| $r | insert source "builtin" })
    let users = (load-user-commands)
    mut items = ($builtins | append $users)
    if $include_desktop {
        let apps = (
            desktop_apps load-desktop-apps
            | dedupe-desktop-apps $in $items
            | each {|r| $r | insert default_group "top" | insert source "desktop" }
        )
        $items = ($items | append $apps)
    }
    $items
}

def sort-with-mru [items: list<record>, hist: record]: nothing -> table {
    $items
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

export def group-commands [group_id: string]: nothing -> table {
    let cfg = (layout load)
    let hist = (history load)
    let items = (
        all-raw-items --include-desktop
        | where {|item| (layout effective-group $item $cfg.placements) == $group_id }
    )
    sort-with-mru $items $hist
}

export def all-commands [--commands-only]: nothing -> table {
    let cfg = (layout load)
    let hist = (history load)
    let me = (self-bin)

    let all_items = if $commands_only {
        all-raw-items
    } else {
        all-raw-items --include-desktop
    }

    # Partition into top-level items vs non-empty sub-palette groups
    mut top_items = []
    mut group_counts = {}

    for item in $all_items {
        let g = (layout effective-group $item $cfg.placements)
        if $g == "top" {
            $top_items = ($top_items | append $item)
        } else if $g != "hidden" {
            let prev = ($group_counts | get -o $g | default 0)
            $group_counts = ($group_counts | upsert $g ($prev + 1))
        }
    }

    # Generate a top-level entry for every non-empty group
    mut group_entries = []
    for entry in ($cfg.groups | transpose id meta) {
        let gid = $entry.id
        let count = ($group_counts | get -o $gid | default 0)
        if $count > 0 {
            let meta = $entry.meta
            let item_id = if $gid == "noctalia-ipc" { "noctalia.ipcs" } else { $"group.($gid)" }
            $group_entries = ($group_entries | append {
                id: $item_id
                category: ($meta | get -o category | default "Group")
                title: ($meta | get -o title | default $gid)
                icon: ($meta | get -o icon | default "preferences-system")
                action: $"group ($gid)"
                cmd: [$me, "--action", $"group ($gid)"]
                terminal: false
                default_group: "top"
                source: "group"
            })
        }
    }

    sort-with-mru ($top_items | append $group_entries) $hist
}

export def dump-catalog []: nothing -> record {
    let cfg = (layout load)
    let raw = (all-raw-items --include-desktop)
    let items = ($raw | each {|item|
        let eff = (layout effective-group $item $cfg.placements)
        {
            id: $item.id
            category: $item.category
            title: $item.title
            icon: $item.icon
            source: $item.source
            default_group: ($item | get -o default_group | default "top")
            effective_group: $eff
            cmd_preview: ($item.cmd | str join " ")
        }
    })
    {
        groups: $cfg.groups
        default_groups: (layout default-groups)
        placements: $cfg.placements
        items: $items
    }
}
