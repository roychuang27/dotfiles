#!/usr/bin/env nu

# Antigravity CLI (`agy`) custom status line widget for AI remaining quota.
#
# Reads the Antigravity CLI JSON state payload from stdin and renders a
# color-coded quota indicator for all active quota buckets.
#
# Configuration via environment variables:
#   AGY_QUOTA_BAR_WIDTH   - Progress bar width in cells (default: 8, 0 hides bar)
#   AGY_QUOTA_SHOW_RESET  - Show reset countdown (default: "true")
#   AGY_QUOTA_SHOW_MODEL  - Prepend active model name (default: "false")
#   AGY_QUOTA_ICON        - Leading icon/label (default: "⚡")

def format-duration [seconds: int]: nothing -> string {
    if $seconds <= 0 {
        return ""
    }
    let days = ($seconds // 86400)
    let hours = (($seconds mod 86400) // 3600)
    let mins = (($seconds mod 3600) // 60)

    if $days > 0 {
        if $hours > 0 { $"($days)d($hours)h" } else { $"($days)d" }
    } else if $hours > 0 {
        if $mins > 0 { $"($hours)h($mins)m" } else { $"($hours)h" }
    } else if $mins > 0 {
        $"($mins)m"
    } else {
        "<1m"
    }
}

def format-bucket-name [key: string]: nothing -> string {
    match $key {
        "gemini-5h" => "Gemini 5h"
        "gemini-weekly" => "Gemini 7d"
        "3p-5h" => "3P 5h"
        "3p-weekly" => "3P 7d"
        _ => $key
    }
}

def bucket-order [key: string]: nothing -> int {
    match $key {
        "gemini-5h" => 10
        "gemini-weekly" => 20
        "3p-5h" => 30
        "3p-weekly" => 40
        _ => 100
    }
}

def make-bar [fraction: float, width: int]: nothing -> string {
    if $width <= 0 {
        return ""
    }
    let clamped = if $fraction < 0.0 {
        0.0
    } else if $fraction > 1.0 {
        1.0
    } else {
        $fraction
    }
    let filled = (($clamped * $width) | math round | into int)
    let empty = ($width - $filled)
    let filled_str = if $filled > 0 { "" | fill -c "█" -w $filled } else { "" }
    let empty_str = if $empty > 0 { "" | fill -c "░" -w $empty } else { "" }
    $"($filled_str)(ansi dark_gray)($empty_str)"
}

def color-for-pct [pct: int]: nothing -> string {
    if $pct >= 50 {
        ansi green
    } else if $pct >= 20 {
        ansi yellow
    } else {
        ansi red_bold
    }
}

def format-bucket [key: string, bucket: record, bar_width: int, show_reset: bool]: nothing -> string {
    let label = (format-bucket-name $key)
    let reset_secs = ($bucket.reset_in_seconds? | default 0 | into int)
    let reset_str = if $show_reset and $reset_secs > 0 {
        $" (ansi dark_gray)\((format-duration $reset_secs)\)(ansi reset)"
    } else {
        ""
    }

    let frac = ($bucket.remaining_fraction? | default null)
    if $frac != null {
        let f = ($frac | into float)
        let pct = (($f * 100.0) | math round | into int)
        let pct_clamped = if $pct < 0 { 0 } else if $pct > 100 { 100 } else { $pct }
        let color = (color-for-pct $pct_clamped)
        let warn = if $pct_clamped == 0 { " ⚠" } else { "" }
        let bar = (make-bar $f $bar_width)
        let bar_part = if ($bar | is-not-empty) { $" ($color)($bar)(ansi reset)" } else { "" }
        $"(ansi white)($label)(ansi reset)($bar_part) ($color)($pct_clamped)%($warn)(ansi reset)($reset_str)"
    } else {
        let amt = ($bucket.remaining_amount? | default null)
        if $amt != null {
            let color = if ($amt | into float) <= 0.0 { ansi red_bold } else { ansi cyan }
            $"(ansi white)($label)(ansi reset) ($color)($amt)(ansi reset)($reset_str)"
        } else {
            $"(ansi dark_gray)($label) --(ansi reset)"
        }
    }
}

def main [] {
    let stdin_val = ($in | default null)
    let raw = if $stdin_val != null {
        ($stdin_val | into string | str trim)
    } else {
        (try { open --raw /dev/stdin | into string | str trim } catch { "" })
    }
    let bar_width = (try { $env.AGY_QUOTA_BAR_WIDTH? | default "8" | into int } catch { 8 })
    let show_reset = (($env.AGY_QUOTA_SHOW_RESET? | default "true" | str lowercase) != "false")
    let show_model = (($env.AGY_QUOTA_SHOW_MODEL? | default "false" | str lowercase) == "true")
    let icon = ($env.AGY_QUOTA_ICON? | default "⚡")

    let parsed = if ($raw | is-empty) {
        {}
    } else {
        try { $raw | from json } catch { {} }
    }
    let data = if ($parsed | describe | str starts-with "record") {
        $parsed
    } else {
        {}
    }

    let prefix_parts = if $show_model {
        let model_name = ($data.model?.display_name? | default ($data.model?.id? | default ""))
        if ($model_name | is-not-empty) {
            [$"(ansi cyan_bold)($model_name)(ansi reset)"]
        } else {
            []
        }
    } else {
        []
    }

    let quota = ($data.quota? | default null)
    if $quota == null or ($quota | describe | str starts-with "record") == false {
        let msg = $"(ansi dark_gray)($icon) AI Quota: --(ansi reset)"
        print ($prefix_parts | append $msg | str join $" (ansi dark_gray)│(ansi reset) ")
        return
    }

    let entries = (
        $quota
        | transpose key val
        | where { |row| ($row.val.disabled? | default false) != true }
        | sort-by { |row| [(bucket-order $row.key) $row.key] }
    )

    if ($entries | is-empty) {
        let msg = $"(ansi dark_gray)($icon) AI Quota: n/a(ansi reset)"
        print ($prefix_parts | append $msg | str join $" (ansi dark_gray)│(ansi reset) ")
        return
    }

    let rendered = (
        $entries
        | each { |row| format-bucket $row.key $row.val $bar_width $show_reset }
    )

    let sep = $" (ansi dark_gray)│(ansi reset) "
    let quota_line = $"($icon) ($rendered | str join $sep)"
    print ($prefix_parts | append $quota_line | str join $sep)
}
