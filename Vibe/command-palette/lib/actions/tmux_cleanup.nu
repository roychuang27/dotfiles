# Kill idle detached tmux sessions (migrated from ~/.local/bin/tmux-cleanup).

export def invoke []: nothing -> nothing {
    let list_res = (^tmux list-sessions -F '#{session_name} #{session_attached}' | complete)
    if $list_res.exit_code != 0 {
        ^notify-send -a tmux-cleanup "tmux-cleanup" "No tmux server running" o+e>| ignore
        return
    }

    let idle_shells = ["bash", "zsh", "fish", "nu", "sh"]
    mut killed = []

    for line in ($list_res.stdout | lines | where {|l| $l | is-not-empty }) {
        let parts = ($line | split row " ")
        if ($parts | length) < 2 {
            continue
        }
        let session = ($parts | first)
        let attached = ($parts | get 1 | into int)
        if $attached != 0 {
            continue
        }

        let panes_res = (^tmux list-panes -s -t $session -F '#{pane_current_command}' | complete)
        if $panes_res.exit_code != 0 {
            continue
        }
        let cmds = ($panes_res.stdout | lines | where {|c| $c | is-not-empty })
        let is_idle = ($cmds | all {|c| $c in $idle_shells })
        if $is_idle {
            ^tmux kill-session -t $session o+e>| ignore
            $killed = ($killed | append $session)
        }
    }

    let msg = if ($killed | is-empty) {
        "No idle detached tmux sessions found"
    } else {
        $"Killed (($killed | length)) idle session\(s\): (($killed | str join ', '))"
    }
    ^notify-send -a tmux-cleanup "tmux-cleanup" $msg o+e>| ignore
}
