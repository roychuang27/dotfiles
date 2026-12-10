# Open reproducing_my_machine.md and all markdown files in ~/Projects/dotfiles/docs/ in Zettlr.

export def invoke []: nothing -> nothing {
    let repro = ("~/Projects/dotfiles/reproducing_my_machine.md" | path expand)
    let docs_dir = ("~/Projects/dotfiles/docs" | path expand)

    mut files = []
    if ($repro | path exists) {
        $files = ($files | append $repro)
    }

    if ($docs_dir | path exists) {
        let doc_files = (
            ^find $docs_dir -maxdepth 2 -type f -name "*.md"
            | complete
            | get stdout
            | lines
            | where {|p| $p | is-not-empty }
            | sort
        )
        $files = ($files | append $doc_files)
    }

    if ($files | is-empty) {
        ^notify-send -u critical -a zettlr "View Repro & Docs" "No markdown docs found in ~/Projects/dotfiles" o+e>| ignore
        return
    }

    ^setsid -f zettlr ...$files o+e>| ignore
}
