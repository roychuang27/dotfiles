# Noctalia IPC sub-palette (delegates to generic group picker).

use group.nu

export def invoke [ui_backend: string = "fuzzel"]: nothing -> nothing {
    group invoke "noctalia-ipc" $ui_backend
}
