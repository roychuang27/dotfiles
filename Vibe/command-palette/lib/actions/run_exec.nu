# Separate runner instance for raw $PATH executables (with directory-mtime caching + MRU).

use ../ui.nu
use ../history.nu

const CACHE_FILE = "~/.cache/command-palette/path-execs.json"
const NU_CONFIG_FILES = [
    "~/.config/nushell/env.nu"
    "~/.config/nushell/config.nu"
]

def expand-nu-path [raw: string]: nothing -> string {
    let home = ($env.HOME? | default ("~" | path expand))
    let cleaned = (
        $raw
        | str trim
        | str replace -r '^\$"' ''
        | str replace -r "^[\"']" ''
        | str replace -r "[\"']$" ''
        | str replace -a '($env.HOME)' $home
        | str replace -a '$env.HOME' $home
        | str replace -a '$HOME' $home
    )
    if ($cleaned | is-empty) {
        return ""
    }
    try { $cleaned | path expand } catch { $cleaned }
}

def extract-nushell-paths []: nothing -> list<string> {
    mut paths = []
    for cfg in $NU_CONFIG_FILES {
        let p = ($cfg | path expand)
        if not ($p | path exists) {
            continue
        }
        let content = try { open --raw $p } catch { "" }
        for raw_line in ($content | lines) {
            let line = ($raw_line | str trim)
            if ($line | is-empty) or ($line | str starts-with "#") {
                continue
            }
            # Match: path add [--append|-a] <expr>
            let m = ($line | parse -r '^path\s+add\s+(?:(?:-a|--append)\s+)?(.+?)(?:\s+#.*)?$')
            if ($m | is-not-empty) {
                let candidate = (expand-nu-path ($m | first | get capture0))
                if ($candidate | is-not-empty) {
                    $paths = ($paths | append $candidate)
                }
                continue
            }
            # Match: $env.PATH = (... | prepend/append "...")
            if ($line | str contains "$env.PATH") {
                let matches = ($line | parse -r "(?:prepend|append)\\s+(\\$?\"[^\"]+\"|'[^']+')")
                for hit in $matches {
                    let candidate = (expand-nu-path $hit.capture0)
                    if ($candidate | is-not-empty) {
                        $paths = ($paths | append $candidate)
                    }
                }
            }
        }
    }
    $paths | uniq
}

def path-dirs []: nothing -> list<string> {
    let nu_paths = (extract-nushell-paths)
    let env_paths = ($env.PATH | each {|d| try { $d | path expand } catch { $d } })
    ($nu_paths | append $env_paths | uniq | where {|d| ($d | path type) == "dir" })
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

def list-executables []: nothing -> list<string> {
    let dirs = (path-dirs)
    let mtimes = (dir-mtimes $dirs)
    let cache_path = ($CACHE_FILE | path expand)

    if ($cache_path | path exists) {
        let cached = try { open $cache_path } catch { null }
        if $cached != null and (($cached | get -o mtimes) == $mtimes) {
            return ($cached | get -o execs | default [])
        }
    }

    let found = (
        ^find ...$dirs -maxdepth 1 "(" -type f -o -type l ")" -executable -printf "%f\n"
        | complete
        | get stdout
        | lines
        | where {|x| $x | is-not-empty }
        | uniq
        | sort
    )

    mkdir ($cache_path | path dirname)
    { mtimes: $mtimes, execs: $found } | to json | save -f $cache_path
    $found
}

export def invoke [ui_backend: string = "fuzzel"]: nothing -> nothing {
    let execs = (list-executables)
    let hist = (history load)

    let ordered = (
        $execs
        | each {|name|
            let last_used = ($hist | get -o $"exec.($name)" | default 0)
            { name: $name, last_used: $last_used }
        }
        | sort-by {|r| [(-1 * $r.last_used), $r.name] }
        | get name
    )

    let entries = ($ordered | str join "\n")
    let selected = (ui pick-line $entries $ui_backend --prompt "run ❯ " --placeholder "Run executable (or command + args)..." --lines 16 --width 100)
    if ($selected | is-empty) {
        return
    }

    history record-use $"exec.($selected)"
    let merged_path = (path-dirs | str join ":")
    with-env { PATH: $merged_path } {
        ^setsid -f sh -c $selected o+e>| ignore
    }
}
