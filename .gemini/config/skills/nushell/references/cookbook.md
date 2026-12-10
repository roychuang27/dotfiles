# Nushell Cookbook & Modern Idioms (Nu 0.117+)

## 1. Files, Paths & Globs

```nu
# Recursive glob with exclusions (glob includes hidden dirs like .git unless excluded)
glob **/*.py --exclude [**/.git/** **/.venv/**]

# Path manipulation (cross-platform)
"/home/roychuang/Vibe/test.py" | path parse
# => { parent: /home/roychuang/Vibe, stem: test, extension: py }
["/tmp" "sub" "file.txt"] | path join
"~/Projects" | path expand

# Read raw text vs auto-parsed structured data
open --raw config.json        # string (skips auto-parse)
open config.json              # record/table (auto-parsed by extension)
open log.txt | lines          # list<string>
```

## 2. External Commands & Streams

```nu
# Capture stdout, stderr, and exit_code cleanly
let res = (^git status --porcelain | complete)
if $res.exit_code != 0 {
    error make { msg: $"git failed: ($res.stderr)" }
}

# Parse external command output into tables
^df -h | detect columns
^ps aux | detect columns --guess
^git log -n 10 --pretty=format:'%h|%an|%s' | lines | parse "{hash}|{author}|{subject}"

# Pass a list of arguments to an external command using spread (`...`)
let args = ["--color=never" "-n" "TODO"]
^rg ...$args src/
```

## 3. Environment & Configuration

```nu
# Temporary environment override (does not leak outside block)
with-env { PYTHONPATH: "/path/to/src", RUST_LOG: "debug" } {
    ^python3 -m my_pkg
}

# Append to PATH (PATH is a list<string> in Nu, not a colon-delimited string)
$env.PATH = ($env.PATH | prepend "/home/roychuang/.local/bin" | uniq)

# Minimal config.nu (Nu 0.101+ auto-populates defaults)
$env.config.show_banner = false
$env.config.buffer_editor = "hx"
```

## 4. Custom Commands, Closures & Error Handling

```nu
# Typed custom command with flags and pipeline input/output types
def filter-large [
    --min-size (-s): filesize = 10kb
]: table -> table {
    where size >= $min_size | sort-by size -r
}

# Closures take explicit parameters `{|row| ...}` or use `$in`
[1 2 3 4] | each {|x| $x * $x }
[1 2 3 4] | reduce --fold 0 {|it, acc| $acc + $it }

# Structured try/catch
try {
    open missing.json
} catch {|err|
    print -e $"Failed: ($err.msg)"
}
```

## 5. HTTP, JSON & Data Pipelines

```nu
# HTTP requests return parsed JSON/records automatically
http get https://api.github.com/repos/nushell/nushell
| select full_name stargazers_count open_issues_count

# Transform JSON in-place
open settings.json | upsert theme "dark" | to json --indent 2 | save -f settings.json

# Group & summarize
ls | group-by type | items {|k, v| { type: $k, count: ($v | length), total: ($v.size | math sum) } }
```

## 6. Background Jobs (Nu 0.103+)

```nu
let id = (job spawn { sleep 5sec; print "done" })
job list
job kill $id
```

## 7. Common Pitfalls & Version Notes (0.100–0.117)

1. **`find` is NOT GNU `find`**: `find` filters piped data; use `glob` or `ls **/*` for filesystem search.
2. **No `VAR=val cmd` for Nushell builtins**: Use `with-env { VAR: "val" } { ... }` (works for both builtins and externals).
3. **Strings do NOT interpolate `$var` unless prefixed with `$`**: Always use `$"hello ($name)"`, not `"hello $name"`.
4. **Closures cannot mutate outer `mut` variables**: Use `reduce`, `each`, or return values instead.
5. **Datetime type (`0.104+`)**: Type annotation is `datetime` (not `date`); use `date now` and `into datetime`.
6. **Runtime pipeline type-checking (`0.102+`)**: Mismatched input/output types raise runtime errors early; use `describe` to inspect any value's exact type.
7. **`match` arms (`0.103+`)**: Arms evaluate expressions, not implicit closures; wrap multi-statement arm bodies in `{ ... }` only when needed, or call closures explicitly with `do`.
8. **Null-safe access**: Use `$record.field?` (trailing `?`) when a column or key may be absent.
