# MRU history storage for command-palette.

const HISTORY_FILE = "~/.cache/command-palette/history.json"

export def load []: nothing -> record {
    let path = ($HISTORY_FILE | path expand)
    if not ($path | path exists) {
        return {}
    }
    try {
        open $path
    } catch {
        {}
    }
}

export def record-use [id: string]: nothing -> nothing {
    let path = ($HISTORY_FILE | path expand)
    mkdir ($path | path dirname)
    let hist = (load)
    let ts = (date now | format date "%s" | into int)
    let updated = ($hist | upsert $id $ts)
    $updated | to json | save -f $path
}
