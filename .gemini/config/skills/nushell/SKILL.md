---
name: nushell
description: >-
  Write idiomatic Nushell (Nu 0.117+) commands, structured data pipelines, and
  scripts, or run commands via the custom `nushell` MCP server (`nushell-mcp`).
  Use whenever generating terminal commands for the user (whose interactive
  shell is Nushell), writing `.nu` scripts, converting Bash one-liners to
  Nushell, or processing structured data (JSON/YAML/TOML/CSV/tables) in Nu.
---

# Nushell (Nu 0.117+) Skill

Nushell treats data flowing through pipelines as **typed structured values** (tables, records, lists, numbers, filesizes, durations, datetimes) rather than untyped text streams.

For detailed recipes, cookbook patterns, and version-specific gotchas, see [references/cookbook.md](./references/cookbook.md).

## Core Mental Model (Bash vs. Nushell)

| Task | Bash | Nushell |
| :--- | :--- | :--- |
| Sequential commands | `cmd1 && cmd2` | `cmd1; cmd2` (Nu stops on error by default) |
| Run even on error | `cmd1; cmd2` | `try { cmd1 }; cmd2` |
| Scoped env var | `FOO=bar cmd` | `with-env { FOO: "bar" } { cmd }` (or `FOO=bar ./bin` for externals) |
| Set env var in scope | `export FOO=bar` | `$env.FOO = "bar"` |
| Read env var / fallback | `${FOO:-default}` | `$env.FOO? \| default "default"` |
| Last exit code | `$?` | `$env.LAST_EXIT_CODE` |
| Command substitution | `$(cmd)` | `(cmd)` |
| String interpolation | `"hi $name"` | `$"hi ($name)"` or `$"path: (pwd)"` |
| Redirect stdout to file | `cmd > out.txt` | `cmd \| save -f out.txt` (or `o> out.txt`) |
| Redirect stderr / both | `2>&1` | `o+e> file` or `o+e>\| cmd` |
| Capture stdout/stderr/exit | — | `^cmd arg \| complete` -> `{ stdout, stderr, exit_code }` |
| Multi-line command | `\` at EOL | Wrap in `( ... )` |
| Force external binary | `command ls` | `^ls` |
| Find files by pattern | `find . -name '*.rs'` | `glob **/*.rs --exclude [**/.git/**]` (`find` filters input, not FS!) |

## Quoting & String Interpolation

- **Single quotes `'...'`**: Literal string, no escape sequences (`'C:\Users\name'`).
- **Double quotes `"..."`**: Supports escape sequences (`"\n"`, `"\t"`), **no** variable interpolation.
- **Interpolated strings `$"..."` / `$'...'`**: Evaluates `($var)` and `(expr)` inside the string (`$"count: ($items | length)"`).
- **Raw strings `r#'...'#`**: Ideal for regexes or strings containing quotes/backslashes (`r#'\d+\.\d+'#`).

## Variables, Mutability & Types

- Immutable by default: `let x = 42`
- Mutable when needed: `mut count = 0; $count += 1` (note: closures cannot capture `mut` variables; prefer pipelines like `reduce` or `each`).
- Optional cell-path access (safe against missing keys): `$rec.key? | default "fallback"`.
- Spread operator for passing list elements as arguments to external commands: `^rg ...$flags $pattern`.

## Structured Data Pipelines

Prefer native Nushell commands over `grep`/`awk`/`sed`/`jq`:

```nu
# Filter, sort, and project table columns
ls -a | where type == file and size > 10kb | sort-by modified -r | select name size modified

# Parse & transform structured files automatically (`open` infers format from extension)
open Cargo.toml | get dependencies | transpose name version

# Convert between formats
open data.json | to yaml | save -f data.yaml
```

Key table/list primitives:
- **Filter**: `where`, `find` (substring/regex search across columns), `compact` (drop nulls)
- **Transform**: `select`, `reject`, `get`, `update`, `upsert`, `insert`, `rename`, `each`, `par-each`, `reduce`, `flatten`, `transpose`
- **Aggregate**: `group-by`, `uniq-by`, `sort-by`, `math sum`, `math avg`, `length`

## Using the `nushell` MCP Server (`nushell-mcp`)

The `nushell` MCP server (`~/.local/share/mcp/nushell-mcp/run_mcp.py`, paired with `~/.gemini/config/hooks.json`) mirrors Antigravity's factory `run_command` + `manage_task` behavior:
- **`run_nu(command, tool_summary, wait_ms_before_async?, bypass_sandbox?, is_daemon?, cwd?, timeout_seconds?)`**:
  - Runs each call in a fresh, stateless `nu -n -c` session (cwd and env vars do not persist).
  - Defaults to `bypass_sandbox: false`, running inside a Linux `bwrap` sandbox (workspace, `/tmp`, and Antigravity brain RW; system dirs RO; `$HOME` masked with tmpfs; no network). Auto-allowed in workspace by the `PreToolUse` hook.
  - Always try sandboxed first; only set `bypass_sandbox: true` when network or host paths outside workspace are needed (gated by the Auto-mode `PreToolUse` hook).
  - Commands exceeding `wait_ms_before_async` auto-background; inspect/control them with **`manage_nu_task`** (`list`, `status`, `send_input`, `kill`).
- Use **`list_commands`** and **`command_help`** to verify exact flags for Nushell `0.117+` before guessing.

## Verification

Before handing a non-trivial `.nu` script to the user, syntax-check it with:
```nu
nu --ide-check 10 path/to/script.nu
```
Or validate a snippet via `nu -n -c "<snippet>"` (the `-n` / `--no-config-file` flag ensures reproducibility without relying on personal `config.nu`).
