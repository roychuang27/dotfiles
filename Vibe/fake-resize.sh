#!/usr/bin/env bash
# Trigger a fake resize / configure refresh on the currently focused MangoWM client
# without leaving its size or state changed.
#
# Usage:
#   mango-fake-resize.sh [MODE] [DELAY_SEC]
#
# Modes:
#   auto       (default) Try resizewin (+1/-1px); if rejected (e.g. single tiled
#                        or fullscreen client), automatically fall back through:
#                        incgaps (+1/-1) -> toggle_render_border -> togglefakefullscreen
#                        (or togglefullscreen twice if already real fullscreen).
#   resize               Force resizewin,+1,+0 then -1,+0.
#   gaps                 Force incgaps,1 then -1.
#   border               Force toggle_render_border twice.
#   fakefs               Force togglefakefullscreen twice (zero pixel change).
#   fullscreen           Force togglefullscreen twice.
#   zero                 Dispatch resizewin,+0,+0.

set -euo pipefail

mode="${1:-auto}"
delay="${2:-0.01}"

if ! command -v mmsg >/dev/null 2>&1; then
    echo "Error: mmsg not found in PATH" >&2
    exit 1
fi

has_jq=0
if command -v jq >/dev/null 2>&1; then
    has_jq=1
fi

get_client_id() {
    local json="$1"
    if (( has_jq )); then
        printf '%s\n' "$json" | jq -r '.id // empty'
    else
        printf '%s\n' "$json" | sed -n 's/.*"id"[[:space:]]*:[[:space:]]*\([0-9][0-9]*\).*/\1/p' | head -n 1
    fi
}

get_client_size() {
    local json="$1"
    if (( has_jq )); then
        printf '%s\n' "$json" | jq -r '
            [.. | objects | select(has("width") and has("height")) | "\(.width)x\(.height)"] | first // ""
        '
    else
        local w h
        w="$(printf '%s\n' "$json" | sed -n 's/.*"width"[[:space:]]*:[[:space:]]*\([0-9][0-9]*\).*/\1/p' | head -n 1)"
        h="$(printf '%s\n' "$json" | sed -n 's/.*"height"[[:space:]]*:[[:space:]]*\([0-9][0-9]*\).*/\1/p' | head -n 1)"
        printf '%sx%s\n' "$w" "$h"
    fi
}

is_client_fullscreen() {
    local json="$1"
    if (( has_jq )); then
        [[ "$(printf '%s\n' "$json" | jq -r '.is_fullscreen // .isfullscreen // false')" == "true" ]]
    else
        printf '%s\n' "$json" | grep -Eq '"is_?fullscreen"[[:space:]]*:[[:space:]]*true'
    fi
}

client_json="$(mmsg get focusing-client)"
client_id="$(get_client_id "$client_json")"

if [[ -z "${client_id:-}" ]]; then
    echo "Error: no focused client found" >&2
    exit 1
fi

target="client,${client_id}"

do_auto() {
    local before_size after_size
    before_size="$(get_client_size "$client_json")"

    # 1. Real fullscreen: resizewin/gaps/border are all ignored by the compositor.
    if is_client_fullscreen "$client_json"; then
        mmsg dispatch togglefullscreen "$target" >/dev/null
        sleep "$delay"
        mmsg dispatch togglefullscreen "$target" >/dev/null
        return 0
    fi

    # 2. Try 1px resizewin nudge (works for floating & multi-window tiled clients).
    mmsg dispatch resizewin,+1,+0 "$target" >/dev/null
    after_size="$(get_client_size "$(mmsg get client "$client_id")")"
    if [[ -n "$before_size" && "$after_size" != "$before_size" ]]; then
        sleep "$delay"
        mmsg dispatch resizewin,-1,+0 "$target" >/dev/null
        return 0
    fi

    # 3. Single tiled client fallback: nudge gaps by +1/-1px.
    mmsg dispatch incgaps,1 >/dev/null
    after_size="$(get_client_size "$(mmsg get client "$client_id")")"
    if [[ -n "$before_size" && "$after_size" != "$before_size" ]]; then
        sleep "$delay"
        mmsg dispatch incgaps,-1 >/dev/null
        return 0
    fi
    # Restore gap counter if smart_gaps / monocle_no_gap ignored the geometry change.
    mmsg dispatch incgaps,-1 >/dev/null

    # 4. Fallback: toggle border rendering (changes inner size if border_px > 0).
    mmsg dispatch toggle_render_border "$target" >/dev/null
    after_size="$(get_client_size "$(mmsg get client "$client_id")")"
    if [[ -n "$before_size" && "$after_size" != "$before_size" ]]; then
        sleep "$delay"
        mmsg dispatch toggle_render_border "$target" >/dev/null
        return 0
    fi
    # Restore border state if no_border_when_single / border_px=0 ignored it.
    mmsg dispatch toggle_render_border "$target" >/dev/null

    # 5. Last resort: togglefakefullscreen twice (sends configure state events
    #    even when window geometry is completely locked).
    mmsg dispatch togglefakefullscreen "$target" >/dev/null
    sleep "$delay"
    mmsg dispatch togglefakefullscreen "$target" >/dev/null
}

case "$mode" in
    auto)
        do_auto
        ;;
    resize)
        mmsg dispatch resizewin,+1,+0 "$target" >/dev/null
        sleep "$delay"
        mmsg dispatch resizewin,-1,+0 "$target" >/dev/null
        ;;
    gaps)
        mmsg dispatch incgaps,1 >/dev/null
        sleep "$delay"
        mmsg dispatch incgaps,-1 >/dev/null
        ;;
    border)
        mmsg dispatch toggle_render_border "$target" >/dev/null
        sleep "$delay"
        mmsg dispatch toggle_render_border "$target" >/dev/null
        ;;
    fakefs)
        mmsg dispatch togglefakefullscreen "$target" >/dev/null
        sleep "$delay"
        mmsg dispatch togglefakefullscreen "$target" >/dev/null
        ;;
    fullscreen)
        mmsg dispatch togglefullscreen "$target" >/dev/null
        sleep "$delay"
        mmsg dispatch togglefullscreen "$target" >/dev/null
        ;;
    zero)
        mmsg dispatch resizewin,+0,+0 "$target" >/dev/null
        ;;
    *)
        echo "Usage: $0 [auto|resize|gaps|border|fakefs|fullscreen|zero] [delay_sec]" >&2
        exit 2
        ;;
esac
