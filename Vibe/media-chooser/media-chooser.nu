#!/usr/bin/env nu
# media-chooser — Choose the active media source and sync focus to both
# playerctl (via playerctld D-Bus) and Noctalia Shell (dev.noctalia.Mpris).

const NOCTALIA_DEST = "dev.noctalia.Mpris"
const NOCTALIA_PATH = "/dev/noctalia/Mpris"
const NOCTALIA_IFACE = "dev.noctalia.Mpris"

const PLAYERCTLD_DEST = "org.mpris.MediaPlayer2.playerctld"
const PLAYERCTLD_PATH = "/org/mpris/MediaPlayer2"
const PLAYERCTLD_IFACE = "com.github.altdesktop.playerctld"

const MPRIS_PREFIX = "org.mpris.MediaPlayer2."

def short-bus-name [bus_name: string]: nothing -> string {
    $bus_name | str replace $MPRIS_PREFIX ""
}

def truncate-text [text: string, max_len: int = 64]: nothing -> string {
    let clean = ($text | str replace -a "\n" " " | str replace -a "\r" "" | str trim)
    let chars = ($clean | split chars)
    if ($chars | length) > $max_len {
        ($chars | first ($max_len - 1) | str join "") + "…"
    } else {
        $clean
    }
}

def guess-icon [desktop_entry: string, bus_name: string]: nothing -> string {
    if ($desktop_entry | is-not-empty) {
        return $desktop_entry
    }
    let short = (short-bus-name $bus_name | str lowercase)
    let base = ($short | split row "." | first)
    match $base {
        "brave" => "brave"
        "chromium" => "chromium"
        "chrome" | "google-chrome" => "google-chrome"
        "firefox" => "firefox"
        "spotify" => "spotify"
        "mpv" => "mpv"
        "vlc" => "vlc"
        "ytm_rs" => "ytm-rs"
        "rhythmbox" => "rhythmbox"
        "strawberry" => "strawberry"
        "elisa" => "elisa"
        "amberol" => "io.bassi.Amberol"
        _ => "audio-x-generic"
    }
}

def busctl-json [...args: string]: nothing -> any {
    let res = (^busctl --user --json=short ...$args | complete)
    if $res.exit_code != 0 {
        return null
    }
    try {
        $res.stdout | from json
    } catch {
        null
    }
}

def get-noctalia-state []: nothing -> record {
    let players_raw = (busctl-json call $NOCTALIA_DEST $NOCTALIA_PATH $NOCTALIA_IFACE GetPlayers)
    let active_raw = (busctl-json call $NOCTALIA_DEST $NOCTALIA_PATH $NOCTALIA_IFACE GetActivePlayer)
    let prefs_raw = (busctl-json call $NOCTALIA_DEST $NOCTALIA_PATH $NOCTALIA_IFACE GetPlayerPreferences)

    let available = ($players_raw != null)
    let players = if $available {
        ($players_raw.data?.0? | default [] | each {|p|
            let artists_list = ($p.artists?.data? | default [])
            {
                bus_name: ($p.bus_name?.data? | default "")
                identity: ($p.identity?.data? | default "")
                desktop_entry: ($p.desktop_entry?.data? | default "")
                status: ($p.playback_status?.data? | default "Stopped")
                title: ($p.title?.data? | default "")
                artist: ($artists_list | str join ", ")
                album: ($p.album?.data? | default "")
            }
        } | where {|p| ($p.bus_name | is-not-empty) and ($p.bus_name != $PLAYERCTLD_DEST) })
    } else {
        []
    }

    let active_bus = if ($active_raw != null) and ($active_raw.data?.0? == true) {
        $active_raw.data?.1?.bus_name?.data? | default ""
    } else {
        ""
    }

    let pinned = if ($prefs_raw != null) and ($prefs_raw.data?.0? == true) {
        $prefs_raw.data?.1? | default ""
    } else {
        ""
    }

    {
        available: $available
        players: $players
        active_bus: $active_bus
        pinned_bus: $pinned
    }
}

def get-playerctld-names []: nothing -> list<string> {
    # Reading PlayerNames via busctl auto-activates playerctld over D-Bus if needed.
    let raw = (busctl-json get-property $PLAYERCTLD_DEST $PLAYERCTLD_PATH $PLAYERCTLD_IFACE PlayerNames)
    if $raw == null {
        return []
    }
    ($raw.data? | default [] | where {|n| $n != $PLAYERCTLD_DEST })
}

def fallback-player-info [bus_name: string]: nothing -> record {
    let short = (short-bus-name $bus_name)
    let meta = (^playerctl -p $short metadata --format '{{status}}\t{{title}}\t{{artist}}\t{{album}}' | complete)
    if $meta.exit_code == 0 {
        let parts = ($meta.stdout | str trim | split row "\t")
        {
            bus_name: $bus_name
            identity: ($short | split row "." | first)
            desktop_entry: ""
            status: ($parts.0? | default "Stopped")
            title: ($parts.1? | default "")
            artist: ($parts.2? | default "")
            album: ($parts.3? | default "")
        }
    } else {
        {
            bus_name: $bus_name
            identity: ($short | split row "." | first)
            desktop_entry: ""
            status: "Stopped"
            title: ""
            artist: ""
            album: ""
        }
    }
}

def collect-players []: nothing -> record {
    let noctalia = (get-noctalia-state)
    let pctl_names = (get-playerctld-names)
    let pctl_active = ($pctl_names | get -o 0 | default "")

    let known_buses = ($noctalia.players | get bus_name)
    let extra_players = ($pctl_names
        | where {|b| $b not-in $known_buses }
        | each {|b| fallback-player-info $b })

    let noctalia_effective_active = if $noctalia.active_bus == $PLAYERCTLD_DEST {
        $pctl_active
    } else {
        $noctalia.active_bus
    }

    let merged = ($noctalia.players | append $extra_players | each {|p|
        let is_noctalia = ($p.bus_name == $noctalia_effective_active)
        let is_pctl = ($p.bus_name == $pctl_active)
        let is_pinned = (($noctalia.pinned_bus | is-not-empty) and ($p.bus_name == $noctalia.pinned_bus))
        let display_name = if ($p.identity | is-not-empty) {
            $p.identity
        } else {
            short-bus-name $p.bus_name
        }
        $p | merge {
            display_name: $display_name
            short_name: (short-bus-name $p.bus_name)
            icon: (guess-icon $p.desktop_entry $p.bus_name)
            active_noctalia: $is_noctalia
            active_playerctl: $is_pctl
            pinned_noctalia: $is_pinned
        }
    })

    {
        players: $merged
        noctalia_available: $noctalia.available
        noctalia_active: $noctalia_effective_active
        noctalia_pinned: $noctalia.pinned_bus
        playerctl_active: $pctl_active
    }
}

def status-glyph [status: string]: nothing -> string {
    match $status {
        "Playing" => "▶"
        "Paused" => "⏸"
        _ => "⏹"
    }
}

def focus-glyph [p: record]: nothing -> string {
    if $p.active_noctalia and $p.active_playerctl {
        "★"
    } else if $p.active_noctalia {
        "◆"
    } else if $p.active_playerctl {
        "◇"
    } else {
        " "
    }
}

def format-menu-label [p: record]: nothing -> string {
    let s = (status-glyph $p.status)
    let f = (focus-glyph $p)
    let track = if ($p.title | is-not-empty) and ($p.artist | is-not-empty) {
        truncate-text $"($p.title) — ($p.artist)" 68
    } else if ($p.title | is-not-empty) {
        truncate-text $p.title 68
    } else {
        "Idle"
    }

    mut tags = []
    if $p.pinned_noctalia {
        $tags = ($tags | append "pinned")
    }
    if $p.active_noctalia and (not $p.active_playerctl) {
        $tags = ($tags | append "noctalia")
    } else if $p.active_playerctl and (not $p.active_noctalia) {
        $tags = ($tags | append "playerctl")
    }

    let suffix = if ($tags | is-not-empty) {
        $" [($tags | str join ', ')]"
    } else {
        ""
    }

    $"($s) ($f) ($p.display_name) │ ($track)($suffix)"
}

def apply-noctalia-focus [bus_name: string]: nothing -> bool {
    let res = (^busctl --user call $NOCTALIA_DEST $NOCTALIA_PATH $NOCTALIA_IFACE SetActivePlayerPreference s $bus_name | complete)
    $res.exit_code == 0
}

def clear-noctalia-focus []: nothing -> bool {
    let res = (^busctl --user call $NOCTALIA_DEST $NOCTALIA_PATH $NOCTALIA_IFACE ClearActivePlayerPreference | complete)
    $res.exit_code == 0
}

def apply-playerctl-focus [bus_name: string]: nothing -> bool {
    let names = (get-playerctld-names)
    let count = ($names | length)
    if $count == 0 {
        return false
    }

    let matches = ($names | enumerate | where item == $bus_name)
    if ($matches | is-empty) {
        return false
    }
    let idx = ($matches | first | get index)
    if $idx == 0 {
        return true
    }

    # Rotate in the shortest direction so playerctld puts bus_name at index 0.
    if $idx <= ($count // 2) {
        for _ in 1..$idx {
            ^busctl --user call $PLAYERCTLD_DEST $PLAYERCTLD_PATH $PLAYERCTLD_IFACE Shift | complete | ignore
        }
    } else {
        let steps = ($count - $idx)
        for _ in 1..$steps {
            ^busctl --user call $PLAYERCTLD_DEST $PLAYERCTLD_PATH $PLAYERCTLD_IFACE Unshift | complete | ignore
        }
    }

    # Verify top entry in case player list shifted concurrently; bounded retry.
    mut current = (get-playerctld-names)
    mut tries = 0
    while (($current | get -o 0 | default "") != $bus_name) and ($tries < $count) {
        ^busctl --user call $PLAYERCTLD_DEST $PLAYERCTLD_PATH $PLAYERCTLD_IFACE Shift | complete | ignore
        $current = (get-playerctld-names)
        $tries += 1
    }

    (($current | get -o 0 | default "") == $bus_name)
}

def show-osd [text: string, no_osd: bool] {
    if $no_osd {
        return
    }
    if (which noctalia | is-not-empty) {
        ^noctalia msg osd-show music $text | complete | ignore
    }
}

def apply-both [p: record, no_osd: bool] {
    let ok_noctalia = (apply-noctalia-focus $p.bus_name)
    let ok_pctl = (apply-playerctl-focus $p.bus_name)

    let label = if ($p.title | is-not-empty) {
        $"($p.display_name): (truncate-text $p.title 42)"
    } else {
        $p.display_name
    }
    show-osd $label $no_osd

    if (not $ok_noctalia) and (not $ok_pctl) {
        error make { msg: $"Failed to apply focus to both Noctalia and playerctl for ($p.bus_name)" }
    }
    if not $ok_noctalia {
        print -e $"warning: failed to update Noctalia focus for ($p.bus_name)"
    }
    if not $ok_pctl {
        print -e $"warning: failed to update playerctl focus for ($p.bus_name)"
    }
}

def resolve-ui [ui: string]: nothing -> string {
    if $ui != "auto" {
        return $ui
    }
    if (which fuzzel | is-not-empty) {
        "fuzzel"
    } else if (which noctalia | is-not-empty) {
        "noctalia"
    } else if (which fzf | is-not-empty) {
        "fzf"
    } else {
        error make { msg: "No supported picker found (install fuzzel, noctalia, or fzf)" }
    }
}

def run-fuzzel-dmenu [input: string, selected_label: string]: nothing -> record {
    mut args = ["--dmenu", "--index", "--minimal-lines", "--prompt", "Media ❯ "]
    if ($selected_label | is-not-empty) {
        $args = ($args | append ["--select", $selected_label])
    }
    mut last = { stdout: "", stderr: "", exit_code: 1 }
    for _ in 1..20 {
        let res = ($input | ^fuzzel ...$args | complete)
        $last = $res
        if $res.exit_code == 0 {
            return $res
        }
        if ($res.stderr | str contains "failed to acquire lock") {
            sleep 50ms
            continue
        }
        return $res
    }
    $last
}

def pick-entry [entries: list<record>, active_idx: int, ui: string]: nothing -> int {
    let picker = (resolve-ui $ui)

    match $picker {
        "fuzzel" => {
            let input = (($entries | each {|e|
                $"($e.label)(char nul)icon\u{1f}($e.icon)"
            } | str join "\n") + "\n")
            let selected_label = ($entries | get -o $active_idx | get -o label | default "")
            let res = (run-fuzzel-dmenu $input $selected_label)
            if $res.exit_code != 0 {
                if ($res.stderr | str trim | is-not-empty) {
                    print -e ($res.stderr | str trim)
                }
                return (-1)
            }
            let raw = ($res.stdout | str trim)
            if ($raw | is-empty) { -1 } else { $raw | into int }
        }
        "noctalia" => {
            let input = ($entries | get label | str join "\n")
            let res = ($input | ^noctalia dmenu -p "Media Source" | complete)
            if $res.exit_code != 0 {
                return (-1)
            }
            let chosen = ($res.stdout | str trim)
            if ($chosen | is-empty) {
                return (-1)
            }
            let matched = ($entries | enumerate | where {|x| $x.item.label == $chosen })
            if ($matched | is-empty) { -1 } else { $matched | first | get index }
        }
        "fzf" => {
            let input = ($entries | enumerate | each {|x| $"($x.index)\t($x.item.label)" } | str join "\n")
            let res = ($input | ^fzf --with-nth=2.. --delimiter="\t" --prompt="Media ❯ " --height=40% --reverse | complete)
            if $res.exit_code != 0 {
                return (-1)
            }
            let raw = ($res.stdout | str trim)
            if ($raw | is-empty) { -1 } else { $raw | split row "\t" | first | into int }
        }
        _ => {
            error make { msg: $"Unsupported --ui value: ($picker) (expected auto, fuzzel, noctalia, or fzf)" }
        }
    }
}

# Choose the active media source and apply focus to both playerctl and Noctalia Shell.
def main [
    --ui: string = "auto"   # Picker UI: auto, fuzzel, noctalia, or fzf
    --list (-l)             # Print discovered media players and current focus state
    --set (-s): string = "" # Directly focus a player matching bus_name, short name, or identity
    --next (-n)             # Cycle focus to the next media player (syncs both)
    --prev (-p)             # Cycle focus to the previous media player (syncs both)
    --auto (-a)             # Clear Noctalia's pinned player preference and sync playerctl to active
    --no-osd                # Suppress Noctalia OSD toast after switching
] {
    let state = (collect-players)
    let players = $state.players

    if $list {
        if ($players | is-empty) {
            print "No active MPRIS media players."
            return
        }
        return ($players | select display_name short_name status active_noctalia active_playerctl pinned_noctalia title artist)
    }

    if $auto {
        clear-noctalia-focus | ignore
        let refreshed = (collect-players)
        if ($refreshed.noctalia_active | is-not-empty) {
            apply-playerctl-focus $refreshed.noctalia_active | ignore
        }
        show-osd "Media: Auto" $no_osd
        return
    }

    if ($players | is-empty) {
        show-osd "No media players" $no_osd
        print -e "No active MPRIS media players."
        return
    }

    if ($set | is-not-empty) {
        let q = ($set | str lowercase)
        let exact = ($players | where {|p|
            ($p.bus_name | str lowercase) == $q or ($p.short_name | str lowercase) == $q or ($p.display_name | str lowercase) == $q
        })
        let found = if ($exact | is-not-empty) {
            $exact | first
        } else {
            let partial = ($players | where {|p|
                ($p.bus_name | str lowercase | str contains $q) or ($p.display_name | str lowercase | str contains $q)
            })
            if ($partial | is-empty) {
                error make { msg: $"No media player matching '($set)'" }
            }
            $partial | first
        }
        apply-both $found $no_osd
        return
    }

    if $next or $prev {
        let count = ($players | length)
        let cur_idx = ($players | enumerate | where {|x| $x.item.active_noctalia } | get -o 0.index | default 0)
        let delta = if $next { 1 } else { $count - 1 }
        let target_idx = (($cur_idx + $delta) mod $count)
        let target = ($players | get $target_idx)
        apply-both $target $no_osd
        return
    }

    # Interactive picker mode
    mut entries = ($players | each {|p|
        {
            kind: "player"
            label: (format-menu-label $p)
            icon: $p.icon
            player: $p
        }
    })

    if ($state.noctalia_pinned | is-not-empty) {
        $entries = ($entries | append {
            kind: "auto"
            label: "↺   Auto (unpin Noctalia focus)"
            icon: "view-refresh"
            player: null
        })
    }

    let active_idx = ($players | enumerate | where {|x| $x.item.active_noctalia } | get -o 0.index | default 0)
    let picked_idx = (pick-entry $entries $active_idx $ui)
    if $picked_idx < 0 or $picked_idx >= ($entries | length) {
        return
    }

    let picked = ($entries | get $picked_idx)
    if $picked.kind == "auto" {
        clear-noctalia-focus | ignore
        let refreshed = (collect-players)
        if ($refreshed.noctalia_active | is-not-empty) {
            apply-playerctl-focus $refreshed.noctalia_active | ignore
        }
        show-osd "Media: Auto" $no_osd
    } else {
        apply-both $picked.player $no_osd
    }
}
