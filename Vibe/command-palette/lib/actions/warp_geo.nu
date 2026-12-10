# Cloudflare WARP vs Google GeoIP check with desktop notifications.

export def invoke []: nothing -> nothing {
    let bin = ("~/Vibe/bin/warp-geo" | path expand)
    if not ($bin | path exists) {
        ^notify-send -u critical -a warp-geo "WARP GeoIP" $"Missing ($bin)" o+e>| ignore
        return
    }

    # ^notify-send -a warp-geo -i network-vpn -h string:x-canonical-private-synchronous:warp-geo "WARP GeoIP" "Probing Cloudflare WARP & Google GeoIP…" o+e>| ignore

    let res = (^$bin --json | complete)
    if $res.exit_code != 0 {
        let err = ($res.stderr | str trim | if ($in | is-empty) { "probe failed" } else { $in })
        ^notify-send -u critical -a warp-geo -i network-vpn -h string:x-canonical-private-synchronous:warp-geo "WARP GeoIP" $err o+e>| ignore
        return
    }

    let data = try { $res.stdout | from json } catch {
        ^notify-send -u critical -a warp-geo -i network-vpn -h string:x-canonical-private-synchronous:warp-geo "WARP GeoIP" "Failed to parse warp-geo JSON" o+e>| ignore
        return
    }

    let w = $data.warp
    let probes = ($data.probes | default [])
    let probe_lines = ($probes | each {|p|
        $"($p.family): CF=($p.cf) | Google=($p.google) [($p.verdict)] · ($p.colo) · Gemini: ($p.gemini)"
    })

    let has_issue = ($probes | any {|p| ($p.verdict | str starts-with "MISMATCH") or ($p.gemini | str starts-with "blocked") })
    let urgency = if $has_issue { "critical" } else { "normal" }

    let header = $"WARP: ($w.status) \(($w.protocol), ($w.latency)\)"
    let body = ([$header] | append $probe_lines | str join "\n")

    ^notify-send -u $urgency -t 10000 -a warp-geo -i network-vpn -h string:x-canonical-private-synchronous:warp-geo $"WARP GeoIP — ($w.status)" $body o+e>| ignore
}
