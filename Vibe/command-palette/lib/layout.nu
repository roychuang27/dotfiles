# User layout overrides (~/.config/command-palette/layout.json):
# controls which items appear at top-level, folded into sub-palette groups, or hidden.

const LAYOUT_FILE = "~/.config/command-palette/layout.json"

export def default-groups []: nothing -> record {
    {
        "noctalia-ipc": {
            title: "Noctalia IPCs"
            category: "Noctalia"
            icon: "preferences-system"
        }
        "mangowm-ipc": {
            title: "MangoWM IPCs"
            category: "MangoWM"
            icon: "preferences-system-windows"
        }
    }
}

export def load []: nothing -> record {
    let defaults = (default-groups)
    let path = ($LAYOUT_FILE | path expand)
    if not ($path | path exists) {
        return { groups: $defaults, placements: {} }
    }
    let raw = try { open $path } catch { {} }
    let user_groups = ($raw | get -o groups | default {})
    let placements = ($raw | get -o placements | default {})
    let merged_groups = ($defaults | merge $user_groups)
    { groups: $merged_groups, placements: $placements }
}

export def effective-group [item: record, placements: record]: nothing -> string {
    let override = ($placements | get -o $item.id)
    if ($override != null) and (($override | into string | is-not-empty)) {
        $override | into string
    } else {
        $item | get -o default_group | default "top"
    }
}
