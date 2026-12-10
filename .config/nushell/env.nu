use std/util "path add"
path add $"($env.HOME)/.local/bin"
path add $"($env.HOME)/Vibe/bin"
path add $"($env.HOME)/.opencode/bin"
path add "/opt/android-sdk/platform-tools"
path add $"($env.HOME)/.cargo/bin"
path add $"($env.HOME)/go/"
path add $"($env.HOME)/go/bin/"

$env.EDITOR = "helix"
$env.CUDA_DIR = "/opt/cuda/"

$env.CC = "/usr/bin/clang"
$env.CXX = "/usr/bin/clang++"

# $env.PROMPT_INDICATOR_VI_INSERT = ""
# $env.PROMPT_INDICATOR_VI_NORMAL = ""

$env.CARAPACE_BRIDGES = 'zsh,fish,bash'

