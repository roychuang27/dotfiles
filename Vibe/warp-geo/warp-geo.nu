#!/usr/bin/env nu

# Check which country Cloudflare WARP reports vs. what Google GeoIP sees
# across both IPv4 and IPv6.

def get-warp-info [] {
    if (which warp-cli | is-empty) {
        return { status: "not installed", network: "-", protocol: "-", latency: "-" }
    }

    let status_res = (^warp-cli status | complete)
    let status_lines = ($status_res.stdout | lines)
    let status = (
        $status_lines
        | where { |l| $l | str starts-with "Status update:" }
        | first
        | default ""
        | str replace "Status update:" ""
        | str trim
        | if ($in | is-empty) { "unknown" } else { $in }
    )
    let network = (
        $status_lines
        | where { |l| $l | str starts-with "Network:" }
        | first
        | default ""
        | str replace "Network:" ""
        | str trim
        | if ($in | is-empty) { "-" } else { $in }
    )

    let stats_res = (^warp-cli tunnel stats | complete)
    let stats_lines = ($stats_res.stdout | lines)
    let protocol = (
        $stats_lines
        | where { |l| $l | str starts-with "Tunnel Protocol:" }
        | first
        | default ""
        | str replace "Tunnel Protocol:" ""
        | str trim
        | if ($in | is-empty) { "-" } else { $in }
    )
    let latency = (
        $stats_lines
        | where { |l| $l | str starts-with "Estimated latency:" }
        | first
        | default ""
        | str replace "Estimated latency:" ""
        | str trim
        | if ($in | is-empty) { "-" } else { $in }
    )

    {
        status: $status
        network: $network
        protocol: $protocol
        latency: $latency
    }
}

def probe-cloudflare [flag: string, timeout: int] {
    let res = (^curl $flag -sS --max-time ($timeout | into string) "https://www.cloudflare.com/cdn-cgi/trace" | complete)
    if $res.exit_code != 0 {
        return { ok: false, ip: null, colo: null, loc: null, warp: null, error: ($res.stderr | str trim) }
    }

    let kv = (
        $res.stdout
        | lines
        | where { |l| $l | str contains "=" }
        | each { |l|
            let parts = ($l | split row -n 2 "=")
            { key: $parts.0, val: $parts.1 }
        }
        | reduce -f {} { |row, acc| $acc | upsert $row.key $row.val }
    )

    {
        ok: true
        ip: ($kv.ip? | default null)
        colo: ($kv.colo? | default null)
        loc: ($kv.loc? | default null)
        warp: ($kv.warp? | default null)
        error: null
    }
}

def probe-google-country [flag: string, timeout: int] {
    # YouTube embeds Google's GeoIP country directly as "countryCode":"XX" / "GL":"XX"
    # without triggering /sorry/ captchas on shared WARP IPs.
    let res = (
        ^curl $flag -sS --max-time ($timeout | into string)
            -A "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            "https://www.youtube.com/"
        | complete
    )
    if $res.exit_code != 0 {
        return { ok: false, country: null, error: ($res.stderr | str trim) }
    }

    let cc_match = ($res.stdout | parse -r '"countryCode":"(?<code>[A-Z]{2})"')
    let gl_match = ($res.stdout | parse -r '"GL":"(?<code>[A-Z]{2})"')

    let country = (
        if not ($cc_match | is-empty) {
            $cc_match.0.code
        } else if not ($gl_match | is-empty) {
            $gl_match.0.code
        } else {
            null
        }
    )

    {
        ok: ($country != null)
        country: $country
        error: (if $country == null { "country code not found in Google response" } else { null })
    }
}

def probe-gemini [flag: string, timeout: int] {
    let res = (
        ^curl $flag -sS -I --max-time ($timeout | into string)
            -o /dev/null
            -w "%{http_code}|%{redirect_url}"
            "https://gemini.google.com/app"
        | complete
    )
    if $res.exit_code != 0 {
        return "unreachable"
    }

    let parts = ($res.stdout | str trim | split row "|")
    let code = ($parts | get 0? | default "")
    let redir = ($parts | get 1? | default "")

    if $code == "200" {
        "ok (200)"
    } else if ($redir | str contains "/sorry/") {
        $"rate-limited \(($code) /sorry\)"
    } else if ($redir | str contains "/faq") or ($redir | str contains "unsupported") {
        $"blocked \(($code) ($redir)\)"
    } else if not ($redir | is-empty) {
        $"redirect \(($code) -> ($redir | split row '?' | first)\)"
    } else {
        $"http ($code)"
    }
}

def probe-family [family: string, flag: string, timeout: int] {
    let tasks = [
        { name: "cf" }
        { name: "google" }
        { name: "gemini" }
    ]

    let results = (
        $tasks | par-each { |t|
            match $t.name {
                "cf" => { name: "cf", data: (probe-cloudflare $flag $timeout) }
                "google" => { name: "google", data: (probe-google-country $flag $timeout) }
                "gemini" => { name: "gemini", data: (probe-gemini $flag $timeout) }
            }
        }
    )

    let cf = ($results | where name == "cf" | first | get data)
    let google = ($results | where name == "google" | first | get data)
    let gemini = ($results | where name == "gemini" | first | get data)

    let verdict = (
        if (not $cf.ok) and (not $google.ok) {
            "unavailable"
        } else if ($cf.loc != null) and ($google.country != null) {
            if $cf.loc == $google.country { "MATCH" } else { $"MISMATCH \(($cf.loc) vs ($google.country)\)" }
        } else {
            "partial"
        }
    )

    {
        family: $family
        warp: ($cf.warp | default "-")
        colo: ($cf.colo | default "-")
        cf: ($cf.loc | default "-")
        google: ($google.country | default "-")
        verdict: $verdict
        gemini: $gemini
        ip: ($cf.ip | default "-")
    }
}

# Compare Cloudflare WARP's reported location vs. what Google GeoIP sees.
def main [
    --json (-j)            # Output structured JSON instead of a formatted summary
    --timeout (-t): int = 5 # Per-request curl timeout in seconds
] {
    let warp_info = (get-warp-info)

    let families = [
        { family: "IPv4", flag: "-4" }
        { family: "IPv6", flag: "-6" }
    ]

    let rows = (
        $families
        | par-each { |f| probe-family $f.family $f.flag $timeout }
        | sort-by family
    )

    if $json {
        print ({
            warp: $warp_info
            probes: $rows
        } | to json)
        return
    }

    print $"WARP: ($warp_info.status) | Network: ($warp_info.network) | Protocol: ($warp_info.protocol) | Latency: ($warp_info.latency)"
    print ($rows | table -i false -w 140)
}
