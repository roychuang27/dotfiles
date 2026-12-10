# Wayland output scale control via wlr-randr (migrated from ~/.local/bin/wlscale).

use ../ui.nu

def format-scale [v: float]: nothing -> string {
    let clamped = if $v < 1.0 { 1.0 } else if $v > 2.0 { 2.0 } else { $v }
    let rounded = (($clamped * 100.0 | math round) / 100.0)
    let s = ($rounded | into string)
    if ($s | str contains ".") { $s } else { $"($s).0" }
}

export def invoke [arg: string = "", ui_backend: string = "fuzzel"]: nothing -> nothing {
    let wlr_res = (^wlr-randr | complete)
    if $wlr_res.exit_code != 0 {
        ^notify-send -u critical -a wlscale "wlscale" "wlr-randr failed" o+e>| ignore
        return
    }

    let wlr_lines = ($wlr_res.stdout | lines)
    let output_lines = ($wlr_lines | where {|l| ($l | is-not-empty) and not ($l | str starts-with " ") and not ($l | str starts-with "\t") })
    if ($output_lines | is-empty) {
        ^notify-send -u critical -a wlscale "wlscale" "no wayland output found" o+e>| ignore
        return
    }
    let output = ($output_lines | first | split row " " | first)

    mut in_out = false
    mut current_str = ""
    for l in $wlr_lines {
        if ($l | is-not-empty) and not ($l | str starts-with " ") and not ($l | str starts-with "\t") {
            $in_out = (($l | split row " " | first) == $output)
        } else if $in_out and ($l | str trim | str starts-with "Scale:") {
            $current_str = ($l | str trim | split row -r '\s+' | get 1)
            break
        }
    }

    let selected = if ($arg | is-empty) {
        let presets = "1.0\n1.25\n1.5\n1.75\n2.0"
        ui pick-line $presets $ui_backend --prompt "scale: " --lines 5 --width 50
    } else if ($arg | str starts-with "+") or ($arg | str starts-with "-") {
        if ($current_str | is-empty) {
            ^notify-send -u critical -a wlscale "wlscale" $"could not read current scale for ($output)" o+e>| ignore
            return
        }
        let delta = try { $arg | into float } catch {
            ^notify-send -u critical -a wlscale "wlscale" $"'($arg)' is not a valid scale delta" o+e>| ignore
            return
        }
        let cur = ($current_str | into float)
        let target = (format-scale ($cur + $delta))
        if (($target | into float) == $cur) {
            ^notify-send -a wlscale -h string:x-canonical-private-synchronous:wlscale "wlscale" $"($output) scale already at ($target)" o+e>| ignore
            return
        }
        $target
    } else {
        $arg
    }

    if ($selected | is-empty) {
        return
    }

    let val = try { $selected | into float } catch {
        ^notify-send -u critical -a wlscale "wlscale" $"'($selected)' is not a valid scale (1.0-2.0 float needed)" o+e>| ignore
        return
    }
    if $val < 1.0 or $val > 2.0 {
        ^notify-send -u critical -a wlscale "wlscale" $"'($selected)' is not a valid scale (1.0-2.0 float needed)" o+e>| ignore
        return
    }

    let apply = (^wlr-randr --output $output --scale $selected | complete)
    if $apply.exit_code == 0 {
        ^notify-send -a wlscale -h string:x-canonical-private-synchronous:wlscale "wlscale" $"($output) scale set to ($selected)" o+e>| ignore
    } else {
        ^notify-send -u critical -a wlscale "wlscale" $"failed to set scale ($selected) on ($output)" o+e>| ignore
    }
}
