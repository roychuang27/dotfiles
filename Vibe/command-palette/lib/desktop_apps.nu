# XDG .desktop application discovery with directory-mtime caching.

const CACHE_FILE = "~/.cache/command-palette/desktop-apps.json"
const CACHE_VERSION = 2

def extract-exec-bin [exec_line: string]: nothing -> string {
    let tokens = ($exec_line | split row -r '\s+' | where {|t| $t | is-not-empty })
    for tok in $tokens {
        let clean = ($tok | str trim -c '"' | str trim -c "'")
        if $clean == "env" or ($clean | str contains "=") {
            continue
        }
        return ($clean | path basename | str lowercase)
    }
    ""
}

def app-dirs []: nothing -> list<string> {
    let xdg_dirs = (
        $env.XDG_DATA_DIRS?
        | default "/usr/local/share:/usr/share"
        | split row ":"
        | where {|d| $d | is-not-empty }
        | each {|d| $d | path join "applications" }
    )
    let candidates = (
        [("~/.local/share/applications" | path expand)]
        | append $xdg_dirs
        | append [("~/.local/share/flatpak/exports/share/applications" | path expand), "/var/lib/flatpak/exports/share/applications"]
        | uniq
    )
    $candidates | where {|d| ($d | path type) == "dir" }
}

def dir-mtimes [dirs: list<string>]: nothing -> record {
    mut mtimes = {}
    for d in $dirs {
        let m = try {
            ls -D $d | first | get modified | format date "%s"
        } catch {
            "0"
        }
        $mtimes = ($mtimes | upsert $d $m)
    }
    $mtimes
}

def parse-desktop-file [file: string, desktop_id: string]: nothing -> any {
    let content = try { open --raw $file } catch { return null }
    mut in_entry = false
    mut entry_type = ""
    mut name = ""
    mut icon = ""
    mut exec_line = ""
    mut no_display = ""
    mut hidden = ""
    mut is_terminal = false

    for raw_line in ($content | lines) {
        let line = ($raw_line | str trim)
        if ($line | is-empty) or ($line | str starts-with "#") {
            continue
        }
        if ($line | str starts-with "[") {
            if $line == "[Desktop Entry]" {
                $in_entry = true
            } else if $in_entry {
                break
            }
            continue
        }
        if not $in_entry {
            continue
        }
        let eq = ($line | str index-of "=")
        if $eq < 0 {
            continue
        }
        let key = ($line | str substring 0..<$eq | str trim)
        let val = ($line | str substring ($eq + 1).. | str trim)
        match $key {
            "Type" => { $entry_type = $val }
            "Name" => { $name = $val }
            "Icon" => { $icon = $val }
            "Exec" => { $exec_line = $val }
            "NoDisplay" => { $no_display = ($val | str lowercase) }
            "Hidden" => { $hidden = ($val | str lowercase) }
            "Terminal" => { $is_terminal = (($val | str lowercase) == "true") }
            _ => {}
        }
    }

    if $entry_type != "Application" or $no_display == "true" or $hidden == "true" {
        return null
    }
    if ($name | is-empty) or ($exec_line | is-empty) {
        return null
    }

    let cmd = if $is_terminal {
        let cleaned = ($exec_line | str replace -a -r '%[fFuUdDnNickvm]' '' | str replace -a '%%' '%' | str trim)
        ["kitty", "--single-instance", "sh", "-c", $cleaned]
    } else {
        ["gio", "launch", $file]
    }

    {
        id: $"app.($desktop_id)"
        category: "App"
        title: $name
        icon: (if ($icon | is-not-empty) { $icon } else { "application-x-executable" })
        cmd: $cmd
        exec_bin: (extract-exec-bin $exec_line)
        terminal: false
    }
}

export def load-desktop-apps []: nothing -> table {
    let dirs = (app-dirs)
    let mtimes = (dir-mtimes $dirs)
    let cache_path = ($CACHE_FILE | path expand)

    if ($cache_path | path exists) {
        let cached = try { open $cache_path } catch { null }
        if $cached != null and (($cached | get -o version) == $CACHE_VERSION) and (($cached | get -o mtimes) == $mtimes) {
            return ($cached | get -o apps | default [])
        }
    }

    mut seen = {}
    mut apps = []

    for d in $dirs {
        let files = try {
            ls $d | where {|f| $f.name | str ends-with ".desktop" } | get name
        } catch {
            []
        }
        for f in $files {
            let desktop_id = ($f | path basename)
            if ($desktop_id in $seen) {
                continue
            }
            $seen = ($seen | upsert $desktop_id true)
            let parsed = (parse-desktop-file $f $desktop_id)
            if $parsed != null {
                $apps = ($apps | append $parsed)
            }
        }
    }

    let sorted = ($apps | sort-by {|a| $a.title | str lowercase })
    mkdir ($cache_path | path dirname)
    { version: $CACHE_VERSION, mtimes: $mtimes, apps: $sorted } | to json | save -f $cache_path
    $sorted
}
