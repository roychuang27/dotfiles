# UI picker backends: fuzzel (with lock-file retry), noctalia dmenu, and fzf.

export def run-fuzzel-raw [entries: string, extra_args: list<string>]: nothing -> record {
    mut attempt = 0
    while $attempt < 20 {
        let res = ($entries | ^fuzzel --dmenu ...$extra_args | complete)
        if $res.exit_code == 0 {
            return $res
        }
        if ($res.stderr | str contains "failed to acquire lock") {
            sleep 50ms
            $attempt = $attempt + 1
            continue
        }
        return $res
    }
    { exit_code: 1, stdout: "", stderr: "fuzzel lock timeout" }
}

export def pick-line [
    entries: string
    ui: string = "fuzzel"
    --prompt: string = "❯ "
    --placeholder: string = ""
    --lines: int = 12
    --width: int = 100
]: nothing -> string {
    if $ui == "noctalia" {
        let res = ($entries | ^noctalia dmenu --prompt $prompt | complete)
        if $res.exit_code == 0 { $res.stdout | str trim } else { "" }
    } else if $ui == "fzf" {
        let res = ($entries | ^fzf $"--prompt=($prompt)" --reverse --scrollbar="┃" | complete)
        if $res.exit_code == 0 { $res.stdout | str trim } else { "" }
    } else {
        mut args = [
            "-l", ($lines | into string),
            "--anchor=top",
            $"--width=($width)",
            "--counter",
            "--prompt", $prompt
        ]
        if ($placeholder | is-not-empty) {
            $args = ($args | append ["--placeholder", $placeholder])
        }
        let res = (run-fuzzel-raw $entries $args)
        if $res.exit_code == 0 { $res.stdout | str trim } else { "" }
    }
}

export def pick-command [
    commands: table
    ui: string
    --prompt: string = "❯ "
    --placeholder: string = "Command Palette..."
]: nothing -> any {
    if $ui == "noctalia" {
        let entries = ($commands | get label | str join "\n")
        let res = ($entries | ^noctalia dmenu --prompt $prompt | complete)
        if $res.exit_code != 0 {
            return null
        }
        let chosen = ($res.stdout | str trim)
        if ($chosen | is-empty) {
            return null
        }
        let matches = ($commands | where label == $chosen)
        if ($matches | is-empty) { null } else { $matches | first }
    } else if $ui == "fzf" {
        let entries = ($commands | enumerate | each {|r| $"($r.index)\t($r.item.label)" } | str join "\n")
        let res = ($entries | ^fzf --with-nth=2.. --delimiter="\t" $"--prompt=($prompt)" --reverse --scrollbar="┃" | complete)
        if $res.exit_code != 0 {
            return null
        }
        let idx = ($res.stdout | str trim | split row "\t" | first | into int)
        $commands | get $idx
    } else {
        let entries = ($commands | each {|item|
            $"($item.label)\u{0}icon\u{1f}($item.icon)"
        } | str join "\n")
        let res = (run-fuzzel-raw $entries ["--index", "--counter", "--prompt", $prompt, "--placeholder", $placeholder, "--lines", "16"])
        if $res.exit_code != 0 {
            if ($res.stderr | str trim | is-not-empty) {
                print -e $res.stderr
            }
            return null
        }
        let raw_idx = ($res.stdout | str trim)
        if ($raw_idx | is-empty) {
            return null
        }
        $commands | get ($raw_idx | into int)
    }
}
