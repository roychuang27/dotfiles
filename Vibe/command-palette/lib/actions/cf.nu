# Config file picker (migrated from ~/.local/bin/cf).

use ../ui.nu

const WATCHING_FILES = "Projects/dotfiles/watching_files.txt"

export def invoke [ui_backend: string = "fuzzel"]: nothing -> nothing {
    let home = ($env.HOME)
    let list_abs = ($home | path join $WATCHING_FILES)
    if not ($list_abs | path exists) {
        ^notify-send -u critical "Config Picker" $"Missing ($list_abs)" o+e>| ignore
        return
    }

    let entries = (
        open --raw $list_abs
        | lines
        | each {|l| $l | str trim }
        | where {|l| ($l | is-not-empty) and not ($l | str starts-with "#") }
    )

    mut files = [$WATCHING_FILES]
    for entry in $entries {
        let abs = ($home | path join $entry)
        if ($abs | path type) == "dir" {
            let found = (
                ^find $abs -type f
                | complete
                | get stdout
                | lines
                | where {|p| $p | is-not-empty }
                | each {|p| $p | str replace $"($home)/" "" }
            )
            $files = ($files | append $found)
        } else if ($abs | path type) == "file" {
            $files = ($files | append $entry)
        }
    }

    let joined = ($files | uniq | str join "\n")
    let selected = (ui pick-line $joined $ui_backend --prompt "config: " --lines 12 --width 100)

    if ($selected | is-not-empty) {
        let editor = ($env.EDITOR? | default "nvim")
        ^setsid -f footclient -e $editor ($home | path join $selected) o+e>| ignore
    }
}
