# Sync watched config files from $HOME into ~/Projects/dotfiles (or preview with --dry-run).

export def invoke [dry_run: bool = false]: nothing -> nothing {
    let script = ("~/Projects/dotfiles/pull_from_home.py" | path expand)
    let title = if $dry_run { "Dotfiles Status (Dry Run)" } else { "Sync Dotfiles" }
    let sync_tag = if $dry_run { "dotfiles-status" } else { "dotfiles-sync" }

    if not ($script | path exists) {
        ^notify-send -u critical -a dotfiles $title $"Missing ($script)" o+e>| ignore
        return
    }

    let py_args = if $dry_run { ["-B", $script, "--dry-run"] } else { ["-B", $script] }
    let res = (^python3 ...$py_args | complete)
    if $res.exit_code != 0 {
        let err = ($res.stderr | str trim | if ($in | is-empty) { $res.stdout | str trim } else { $in })
        ^notify-send -u critical -a dotfiles -i folder-sync $"--hint=string:x-canonical-private-synchronous:($sync_tag)" $"($title) Failed" $err o+e>| ignore
        return
    }

    let lines = ($res.stdout | lines | each {|l| $l | str trim } | where {|l| $l | is-not-empty })
    let prefix_re = if $dry_run { '^WOULD COPY\s+' } else { '^FILE\s+' }
    let matched = (
        $lines
        | where {|l| $l =~ $prefix_re }
        | each {|l| $l | str replace -r $prefix_re '' | str replace $"($env.HOME)/" "~/" }
    )
    let skipped = (
        $lines
        | where {|l| $l =~ '^SKIP\s+' }
        | each {|l| $l | str replace -r '^SKIP\s+' '' | str replace $"($env.HOME)/" "~/" }
    )

    let count = ($matched | length)
    let skip_count = ($skipped | length)

    let body = if $count == 0 {
        if $skip_count == 0 {
            "All watched dotfiles are up to date."
        } else {
            let skip_list = ($skipped | each {|s| $"• ($s)" } | str join "\n")
            $"All watched dotfiles are up to date.\nSkipped \(($skip_count)\):\n($skip_list)"
        }
    } else {
        let header = if $dry_run { $"($count) file\(s\) pending sync:" } else { $"Synced ($count) file\(s\):" }
        let file_list = ($matched | each {|f| $"• ($f)" } | str join "\n")
        if $skip_count > 0 {
            let skip_list = ($skipped | each {|s| $"• ($s)" } | str join "\n")
            $"($header)\n($file_list)\n\nSkipped \(($skip_count)\):\n($skip_list)"
        } else {
            $"($header)\n($file_list)"
        }
    }

    ^notify-send -t 12000 -a dotfiles -i folder-sync $"--hint=string:x-canonical-private-synchronous:($sync_tag)" $title $body o+e>| ignore
}
