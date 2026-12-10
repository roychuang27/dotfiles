#!/usr/bin/env nu

# Build script for noctalia-curtain
let root = ($env.FILE_PWD? | default (pwd))
let build_dir = ($root | path join "build")
mkdir $build_dir

let proto_dir = ($root | path join "protocols")
let sys_proto = "/usr/share/wayland-protocols"

let protocols = [
  { name: "wlr-layer-shell-unstable-v1", xml: ($proto_dir | path join "wlr-layer-shell-unstable-v1.xml") }
  { name: "xdg-shell", xml: ($sys_proto | path join "stable/xdg-shell/xdg-shell.xml") }
  { name: "viewporter", xml: ($sys_proto | path join "stable/viewporter/viewporter.xml") }
  { name: "fractional-scale-v1", xml: ($sys_proto | path join "staging/fractional-scale/fractional-scale-v1.xml") }
  { name: "tablet-unstable-v2", xml: ($sys_proto | path join "unstable/tablet/tablet-unstable-v2.xml") }
  { name: "cursor-shape-v1", xml: ($sys_proto | path join "staging/cursor-shape/cursor-shape-v1.xml") }
  { name: "idle-inhibit-unstable-v1", xml: ($sys_proto | path join "unstable/idle-inhibit/idle-inhibit-unstable-v1.xml") }
]

mut proto_c_files = []
for p in $protocols {
  let hdr = ($build_dir | path join $"($p.name)-client-protocol.h")
  let src = ($build_dir | path join $"($p.name)-protocol.c")
  wayland-scanner client-header $p.xml $hdr
  wayland-scanner private-code $p.xml $src
  $proto_c_files = ($proto_c_files | append $src)
}

# Compile protocol C files
mut proto_objs = []
for cfile in $proto_c_files {
  let obj = ($cfile | str replace ".c" ".o")
  gcc -O2 -c $cfile -o $obj $"-I($build_dir)"
  $proto_objs = ($proto_objs | append $obj)
}

let pkg_flags = (pkg-config --cflags --libs wayland-client xkbcommon cairo pangocairo gdk-pixbuf-2.0 fontconfig gio-2.0 libcurl playerctl | str trim | split row " " | where { |x| ($x | str length) > 0 })
let cflags = ($pkg_flags | where { |f| not ($f | str starts-with "-l") and not ($f | str starts-with "-L") })
let ldflags = ($pkg_flags | where { |f| ($f | str starts-with "-l") or ($f | str starts-with "-L") or ($f == "-pthread") })

let cpp_files = [
  ($root | path join "src/blur.cpp")
  ($root | path join "src/config.cpp")
  ($root | path join "src/inhibitor.cpp")
  ($root | path join "src/media.cpp")
  ($root | path join "src/renderer.cpp")
  ($root | path join "src/main.cpp")
]

let out_bin = ($build_dir | path join "noctalia-curtain")
g++ -std=c++20 -O2 -Wall -Wextra -Wno-unused-parameter -Wno-missing-field-initializers $"-I($build_dir)" $"-I($root | path join 'src')" ...$cflags ...$cpp_files ...$proto_objs ...$ldflags -o $out_bin

# Install symlink into ~/Vibe/bin/noctalia-curtain (which is on PATH)
let vibe_bin = ($env.HOME | path join "Vibe/bin")
mkdir $vibe_bin
ln -sf $out_bin ($vibe_bin | path join "noctalia-curtain")

print $"Built and linked: ($vibe_bin | path join 'noctalia-curtain') -> ($out_bin)"
