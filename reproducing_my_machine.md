# Reproducing My Machine

Step-by-step guide to rebuild this Arch Linux + MangoWC + Noctalia + Breeze Dark workstation from scratch using the tracked dotfiles in this repository.

> For deep-dive GTK/Qt/KDE/Portal troubleshooting and root-cause notes, see [`docs/gtk-qt-setup.md`](docs/gtk-qt-setup.md) and [`AGENTS.md`](AGENTS.md).

---

## 1. Machine & Desktop Stack Overview

- **Hardware profile**: ASUS laptop (Intel TigerLake-H UHD Graphics via `vulkan-intel` + NVIDIA GeForce RTX 3050 Ti Mobile via `nvidia-open-lts` & `nvidia-prime`, Intel 500 Series CNVi Wi-Fi & HD Audio; `eDP-1` 1920x1080@144Hz at `1.5x` scale).
- **OS & Kernel**: Arch Linux (`linux-lts`) with ZRAM swap (`zstd`) and `ufw`.
- **Display Manager**: `sddm` using `sddm-silent-theme` (`configs/default-left.conf`).
- **Compositor & Shell**: `mango` (`mangowm-git`) + `xwayland-satellite :11`, `noctalia` (`polkit_agent = true`, `pure_black_dark = true`, `m3-rainbow`), and `fuzzel`.
- **User Shell & Prompt**: `nushell` (`/usr/bin/nu`) as login shell, `starship`, `zoxide`, `carapace-bin` (with `fish` and `zsh` also configured).
- **Audio & Input**: `pipewire` + `wireplumber`, `fcitx5` (`chewing` + `keyboard-us`).
- **Theming & Visuals**:
  - **Qt5 / Qt6 / KDE**: Native `QT_QPA_PLATFORMTHEME=kde` (`breeze`, `breeze5`, `plasma-integration`, `plasma5-integration`) with official `BreezeDark` and `widgetStyle=Breeze` in `~/.config/kdeglobals`.
  - **GTK 2 / 3 / 4**: `Celestial-Sea-Dark` (`prefer-dark`).
  - **Icons & Cursors**: `Papirus-Dark` (`papirus-icon-theme`, `breeze-icons`) and `Posy_Cursor_Black_125_175` at size `24`.
  - **Fonts**: `Adwaita Sans 11` (UI), `0xProto Nerd Font Mono 11` (mono), `Noto Sans CJK TC` / `JP` (CJK fallback).

---

## 2. Base System Setup

After installing base Arch Linux (`linux-lts`, `linux-lts-headers`, `linux-firmware`, `base`, `base-devel`, `sudo`) and creating your user:

1. **Locale & timezone**:
   ```sh
   sudo ln -sf /usr/share/zoneinfo/Asia/Taipei /etc/localtime
   sudo hwclock --systohc

   # Uncomment en_US.UTF-8 in /etc/locale.gen, then:
   sudo locale-gen
   echo 'LANG=en_US.UTF-8' | sudo tee /etc/locale.conf
   ```

2. **User groups**:
   ```sh
   sudo usermod -aG wheel,uucp,seat "$USER"
   ```

3. **`/etc/pacman.conf`**:
   Enable `Color`, `ILoveCandy`, `CheckSpace`, `ParallelDownloads = 5`, and uncomment `[multilib]`:
   ```ini
   [options]
   HoldPkg     = pacman glibc
   Architecture = auto
   Color
   ILoveCandy
   CheckSpace
   ParallelDownloads = 5
   DownloadUser = alpm
   SigLevel    = Required DatabaseOptional
   LocalFileSigLevel = Optional

   [core]
   Include = /etc/pacman.d/mirrorlist

   [extra]
   Include = /etc/pacman.d/mirrorlist

   [multilib]
   Include = /etc/pacman.d/mirrorlist
   ```
   Refresh package databases afterward:
   ```sh
   sudo pacman -Syu
   ```

4. **ZRAM swap** (`/etc/systemd/zram-generator.conf`, after installing `zram-generator`):
   ```ini
   [zram0]
   zram-size = ram
   compression-algorithm = zstd
   ```

---

## 3. Package Installation

### A. Official Arch Packages (`pacman`)

```sh
# 1. Kernel, Hardware, Power, Networking, Audio, System Utilities
sudo pacman -S --needed \
  base base-devel linux-firmware linux-lts linux-lts-headers \
  nvidia-open-lts nvidia-prime nvidia-settings vulkan-intel \
  asusctl bootvine power-profiles-daemon brightnessctl \
  bluez bluez-tools bluez-utils networkmanager iwd dhcpcd ufw \
  usb_modeswitch dosfstools zram-generator sudo reflector \
  alsa-utils pipewire-pulse pipewire-jack playerctl solaar

# 2. Wayland, SDDM, KDE Breeze, Qt/GTK Integration, Portals, IME, Flatpak
sudo pacman -S --needed \
  sddm xwayland-satellite wayland-utils wl-clipboard wlr-randr wev \
  swaylock fuzzel noctalia \
  breeze breeze5 breeze-gtk breeze-icons \
  plasma-integration plasma5-integration \
  papirus-icon-theme nwg-look qt6ct \
  xdg-desktop-portal-wlr \
  fcitx5 fcitx5-breeze fcitx5-chewing fcitx5-configtool \
  flatpak

# 3. Fonts
sudo pacman -S --needed \
  adobe-source-sans-fonts noto-fonts noto-fonts-cjk \
  noto-fonts-emoji noto-fonts-extra ttf-0xproto-nerd

# 4. Shells, Terminals, Editors, CLI Tools
sudo pacman -S --needed \
  nushell fish zsh starship zoxide \
  kitty foot tmux helix vim ex-vi-compat zed yazi opencode \
  bat btop nvtop eza fastfetch pfetch-rs fd fzf gdu dua-cli \
  jq ripgrep rsync w3m man-db man-pages less git mercurial \
  7zip unzip zip fuse2 resvg imagemagick perl-image-exiftool \
  poppler ffmpeg ffmpegthumbnailer tumbler mangohud

# 5. Development Toolchains, CUDA, Language Servers, SageMath
sudo pacman -S --needed \
  clang lldb go dotnet-runtime dotnet-sdk npm pnpm uv arduino-cli \
  cuda cudnn glfw \
  eslint jedi-language-server rust-analyzer tree-sitter-cli \
  typescript-language-server vscode-html-languageserver ruff \
  python-mutagen python-phitigra \
  sagemath sagemath-doc sagemath-giac sagetex \
  sage-data-elliptic_curves threejs-sage

# 6. GUI Applications, Media, Creative, Office, Gaming
sudo pacman -S --needed \
  dolphin ark thunar okular zathura zathura-cb zathura-djvu \
  zathura-pdf-poppler zathura-ps atril imv nsxiv \
  mpv mpd ncmpcpp flameshot wf-recorder \
  gpu-screen-recorder-notification obs-studio \
  v4l2loopback-dkms v4l2loopback-utils \
  kdenlive krita darktable gimp kolourpaint pinta \
  fontforge font-manager gedit xournalpp \
  calcurse kronometer kwalletmanager qpwgraph yt-dlp \
  steam cmatrix fortune-mod misfortune ponysay \
  waydroid python-pyclip
```

> Notes:
> - `qt5ct` is optional if you ever switch back from `QT_QPA_PLATFORMTHEME=kde` to `qt5ct`.
> - `vulkan-intel` provides `/usr/share/vulkan/icd.d/intel_icd.json` alongside `nvidia_icd.json`; without it, Qt6 WebEngine apps (such as `goldendict-ng`) render blank views when falling back from GBM to Vulkan on this hybrid Intel/NVIDIA Wayland setup.

### B. AUR Helper (`yay`) & AUR Packages

1. **Install `yay-bin`**:
   ```sh
   git clone https://aur.archlinux.org/yay-bin.git /tmp/yay-bin
   cd /tmp/yay-bin && makepkg -si
   cd ~ && rm -rf /tmp/yay-bin
   ```

2. **Install AUR packages**:
   ```sh
   # Desktop, Compositor, Themes, Cursors, SDDM Theme, ASUS Battery Limit
   yay -S --needed \
     mangowm-git celestial-gtk-theme posy-improved-cursors \
     sddm-silent-theme bat-asus-battery-bin \
     wlrctl wshowkeys-mao-git libclipboard-git selectdefaultapplication-fork-git

   # Browsers, Editors, Fonts, Audio/Media, Utilities
   yay -S --needed \
     brave-bin librewolf-bin vscodium-bin vscodium-bin-marketplace \
     antigravity antigravity-acp-bin antigravity-cli antigravity-ide \
     arduino-ide-bin carapace-bin cglm evince-no-gnome \
     fortune-mod-confucius fortune-mod-zh goldendict-ng jamesdsp lightcraft-bin \
     localsend-bin nomacs obs-vkcapture pdfcraft simpmusic-bin \
     superhtml-bin ttf-noto-megamerge ttf-yozai-font ytmdesktop \
     zsh-fast-syntax-highlighting
   ```

### C. Flatpak Applications

```sh
flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install -y flathub \
  com.spotify.Client \
  net.hovancik.Stretchly \
  org.vinegarhq.Sober \
  sh.ppy.osu
```

### D. Login Shell & Non-Pacman Dev Toolchains

```sh
# Set Nushell as default login shell
chsh -s /usr/bin/nu

# Rust toolchain (if using rustup)
rustup default stable
# Optional Cargo binaries used locally:
# cargo install hx-lsp
```

---

## 4. System Services & `/etc` Configuration

1. **SDDM theme** (`/etc/sddm.conf`):
   ```ini
   [Theme]
   Current=silent
   ```
   In `/usr/share/sddm/themes/silent/metadata.desktop`, select `ConfigFile=configs/default-left.conf`.

2. **Battery charge threshold (`80%`)**:
   Ensure `/etc/systemd/system/bat-multi-user.service` (managed via `bat-asus-battery-bin`) writes `80` to `/sys/class/power_supply/BAT1/charge_control_end_threshold`:
   ```ini
   [Unit]
   Description=Persist the battery charging threshold after multi-user
   After=multi-user.target
   StartLimitBurst=0

   [Service]
   Type=oneshot
   ExecStart=/usr/bin/sh -c 'echo 80 > /sys/class/power_supply/BAT1/charge_control_end_threshold'
   Restart=on-failure
   RemainAfterExit=true

   [Install]
   WantedBy=multi-user.target
   ```

3. **NVIDIA power management** (`/etc/modprobe.d/nvidia-power-management.conf`):
   Uncomment `# options nvidia NVreg_PreserveVideoMemoryAllocations=1` if needed for sleep/hibernate video-memory preservation, then enable the NVIDIA power units below.

4. **NetworkManager `iwd` Wi-Fi backend & `CK-user` 802.1X (PEAP + GTC)**:
   `wpa_supplicant 2:2.12` fails Layer 1 association on campus `CK-user` APs (`Reason: 6=CLASS2_FRAME_FROM_NONAUTH_STA`), while `iwd` connects reliably at default MTU (`auto` / `1500`).
   - `/etc/NetworkManager/conf.d/wifi-backend.conf` (`0644`):
     ```ini
     [device]
     wifi.backend=iwd
     ```
   - `/var/lib/iwd/CK-user.8021x` (`0600 root:root`): Create manually because NetworkManager's `iwd` converter does not support `phase2-auth=gtc`, and omit `EAP-PEAP-CACert` / `EAP-PEAP-ServerDomainMask` to avoid the `bad_certificate` alert on `aaa.tp.edu.tw`:
     ```ini
     [Security]
     EAP-Method=PEAP
     EAP-Identity=roychuang
     EAP-PEAP-Phase2-Method=GTC
     EAP-PEAP-Phase2-Identity=ck11300433
     EAP-PEAP-Phase2-Password=<YOUR_PASSWORD>

     [Settings]
     AutoConnect=true
     ```
   - Keep `802-1x.eap=external` and `802-11-wireless.mtu=auto` in NetworkManager's mirrored `CK-user` profile (persist it with `nmcli connection modify CK-user 802-11-wireless.mtu auto connection.autoconnect yes connection.interface-name ""`), avoid setting `802-1x.ca-cert` or `802-1x.domain-suffix-match` in NetworkManager, and stop `NetworkManager` before restarting `iwd` if re-provisioning manually so NetworkManager does not forget an unsaved mirror profile.

5. **Firewall (`ufw`)**:
   ```sh
   sudo ufw default deny incoming
   sudo ufw default allow outgoing
   sudo ufw allow 1714:1764/tcp comment 'KDE Connect'
   sudo ufw allow 1714:1764/udp comment 'KDE Connect'
   sudo ufw allow 8765/tcp comment 'Python service'
   sudo ufw allow in on waydroid0 to any port 67 proto udp comment 'Waydroid DHCP'
   sudo ufw allow in on waydroid0 to any port 53 comment 'Waydroid DNS'
   sudo ufw route allow in on waydroid0 comment 'Waydroid NAT forwarding'
   sudo ufw --force enable
   ```

6. **Waydroid (LineageOS GAPPS for Yeolpumta / YPT) & Hardening**:
   Arch `linux-lts` (6.18+) ships `CONFIG_ANDROID_BINDER_IPC_RUST=y` natively (no DKMS binder needed), and Waydroid automatically mounts Intel UHD Graphics (`/dev/dri/renderD128`) on Wayland.
   - **Initialize & enable**:
     ```sh
     sudo waydroid init -s GAPPS
     sudo systemctl enable --now waydroid-container.service
     ```
   - **Harden hardware & desktop notifications** (blocks host desktop notification forwarding in `notification_manager.py` and removes webcam `/dev/video*`, mic/audio `pulse/native`, and `/dev/uhid` mounts in `lxc.py` + generated LXC configs; keeps GPU, Wayland display + keyboard/mouse, and networking):
     - Install `/usr/local/sbin/waydroid-harden.py` (`0755`) and `/etc/pacman.d/hooks/waydroid-hardening.hook` (`PostTransaction` on `waydroid` install/upgrade), run `/usr/local/sbin/waydroid-harden.py`, then **restart `waydroid-container.service`** so the daemon reloads the patched `lxc.py` into memory.
     - Keep `allow_shortcuts_inhibit=0` in `~/.config/mango/config.conf` so Waydroid cannot hijack the `Super` key or MangoWM shortcuts.
   - **Play Store certification & YPT**:
     1. Start a session (`waydroid session start`), fetch the GSF `android_id` from `/data/data/com.google.android.gsf/databases/gservices.db` via `waydroid shell`, and register it at `https://www.google.com/android/uncertified/`.
     2. Restart the session (`waydroid session stop && waydroid show-full-ui`), sign into Play Store, and install **YPT - Yeolpumta** (`com.pallo.passiontimerscoped` — runs natively on `x86_64`, no `libhoudini` needed).
     3. Launch YPT inside the full Waydroid UI (`persist.waydroid.multi_windows=false`); to hide the standalone `fuzzel` entry permanently without Waydroid recreating it, add `NoDisplay=true` to `~/.local/share/applications/waydroid.com.pallo.passiontimerscoped.desktop`.

7. **Enable system & user services**:
   ```sh
   # wpa_supplicant stays disabled/stopped when wifi.backend=iwd
   sudo systemctl enable --now \
     NetworkManager iwd bluetooth seatd ufw systemd-resolved systemd-timesyncd \
     bootvine bootvine-shutdown bat-multi-user waydroid-container \
     nvidia-persistenced nvidia-suspend nvidia-hibernate \
     nvidia-resume nvidia-suspend-then-hibernate
   sudo systemctl enable sddm

   # User services (enable hindsight-agy*.service after completing Section 7)
   systemctl --user enable --now pipewire.service pipewire-pulse.socket wireplumber.service xdg-user-dirs.service
   # systemctl --user enable --now hindsight-agy.service hindsight-agy-ui.service
   ```

---

## 5. Deploy Dotfiles

1. **Clone and preview deployment**:
   ```sh
   mkdir -p ~/Projects
   git clone https://github.com/roychuang27/dotfiles ~/Projects/dotfiles
   cd ~/Projects/dotfiles
   python3 push_to_home.py --dry-run
   ```

2. **Deploy tracked configs to `$HOME`**:
   ```sh
   python3 push_to_home.py
   ```
   - `push_to_home.py` copies every path listed in `watching_files.txt` from the repo to `$HOME` (preserving executable bits) and prompts `[b]ackup & override, [s]kip` into `.backup/` on conflicts.
   - To sync local `$HOME` edits back into the repo later, always preview first:
     ```sh
     python3 pull_from_home.py --dry-run
     python3 pull_from_home.py
     ```
     *(Note: `pull_from_home.py` skips symlinks and does not remove repo files if deleted in `$HOME`.)*

---

## 6. One-Time User State (Not Tracked in `watching_files.txt`)

Run these once on the new machine (symlinks and binary `dconf` state are intentionally excluded from `watching_files.txt`):

1. **GTK / GNOME `gsettings` (`dconf`)**:
   ```sh
   gsettings set org.gnome.desktop.interface color-scheme 'prefer-dark'
   gsettings set org.gnome.desktop.interface gtk-theme 'Celestial-Sea-Dark'
   gsettings set org.gnome.desktop.interface icon-theme 'Papirus-Dark'
   gsettings set org.gnome.desktop.interface font-name 'Adwaita Sans 11'
   gsettings set org.gnome.desktop.interface monospace-font-name '0xProto Nerd Font Mono 11'
   gsettings set org.gnome.desktop.interface cursor-theme 'Posy_Cursor_Black_125_175'
   gsettings set org.gnome.desktop.interface cursor-size 24
   gsettings set org.gnome.desktop.interface font-antialiasing 'grayscale'
   gsettings set org.gnome.desktop.interface font-hinting 'slight'
   gsettings set org.gnome.desktop.interface font-rgba-order 'rgb'
   ```

2. **GTK 4 theme symlinks & stale `~/.themes` cleanup**:
   ```sh
   mkdir -p ~/.config/gtk-4.0
   for item in assets gtk.css gtk-dark.css; do
     ln -sfn "/usr/share/themes/Celestial-Sea-Dark/gtk-4.0/$item" "$HOME/.config/gtk-4.0/$item"
   done
   rm -rf ~/.themes/Celestial-Sea-Dark
   ```

3. **Mask `appmenu-gtk-module` systemd environment generator**:
   ```sh
   mkdir -p ~/.config/systemd/user-environment-generators
   ln -sfn /dev/null ~/.config/systemd/user-environment-generators/80-appmenu-gtk-module.sh
   ```

4. **Apply KDE Breeze Dark (`kdeglobals`)**:
   ```sh
   plasma-apply-colorscheme BreezeDark
   kwriteconfig6 --file kdeglobals --group KDE --key widgetStyle Breeze
   kwriteconfig6 --file kdeglobals --group Icons --key Theme Papirus-Dark
   kwriteconfig6 --file kdeglobals --group General --key ColorScheme BreezeDark
   ```
   Ensure `~/.config/kdeglobals` has only **one** `[General]` section (containing fonts + `ColorScheme=BreezeDark`).

5. **Noctalia plugins & settings check**:
   Verify `~/.local/state/noctalia/settings.toml` keeps:
   - `[shell]` `polkit_agent = true` (built-in Polkit GUI prompt for `pkexec`)
   - `[theme.templates]` `builtin_ids = [ "mango" ]` and `community_ids = [ "papirus-icons" ]` (do **not** re-enable `"kcolorscheme"` or `"qt"`)
   - Community plugins enabled: `ezequiel/mango_layouts` and `estvoid/sony_headphones` (install/update via Noctalia's plugin UI if needed on a fresh host).

6. **Fcitx5 input profile** (`~/.config/fcitx5/profile`):
   Configure via `fcitx5-configtool` (or write `~/.config/fcitx5/profile`) with `keyboard-us` and `chewing` (`DefaultIM=chewing`).

7. **Antigravity CLI global rules** (`~/.gemini/config/GEMINI.md`):
   `~/.gemini/config/GEMINI.md`, `mcp_config.json`, and `skills/` are tracked in `watching_files.txt`. Adjust CLI display verbosity or keybindings interactively in `agy` via `/config` and `/keybindings`. For the local Hindsight memory backend, see Section 7 below.

8. **GoldenDict-ng offline dictionaries** (`~/Documents/Dictionary/`):
   `~/.config/goldendict/config` and `~/.config/goldendict/styles/` are tracked in `watching_files.txt`, while the offline MDict dictionary files (`.mdx`/`.mdd`/`.css`/`.js`, ~1 GB total) are kept outside git. Copy them into `~/Documents/Dictionary/` so GoldenDict-ng can index them into `~/.cache/goldendict/index/` on launch (`vulkan-intel` must be installed for Qt6 WebEngine to render articles on Wayland).

9. **Yazi plugins** (`~/.config/yazi/package.toml`):
   `~/.config/yazi/{yazi.toml,init.lua,keymap.toml,package.toml}` are tracked in `watching_files.txt`. Install the locked plugins (`dedukun/relative-motions`) and apply the Yazi 26.x `ya.emit` compatibility patch if upstream `a603d9e` still calls the removed `ya.mgr_emit`:
   ```sh
   ya pkg install
   chmod u+w ~/.config/yazi/plugins/relative-motions.yazi/main.lua
   sed -i 's/ya\.mgr_emit(/ya.emit(/g' ~/.config/yazi/plugins/relative-motions.yazi/main.lua
   ```

10. **Reboot or re-login via SDDM -> Mango**, or run `dbus-update-activation-environment --systemd` for live session env propagation (`docs/gtk-qt-setup.md` has the exact command).

---

## 7. Hindsight Local Memory Server & Control Plane UI

Local Vectorize **Hindsight** memory backend for Antigravity CLI (`agy`), replacing the retired SQLite FTS5 `agy-memory` MCP server. Both services bind loopback-only (`127.0.0.1`), run CPU ONNX models so the RTX 3050 Ti dGPU stays asleep, and auto-start on login via `systemd --user`.

### Architecture & Asset Layout

- **API & MCP (`hindsight-agy.service`, `127.0.0.1:9077`)**: `hindsight-embed==1.3.1` + `hindsight-api-slim[local-onnx,embedded-db]==1.3.1` (Python 3.12 via `uv tool`), MCP endpoint `http://127.0.0.1:9077/mcp/default/` shared by Antigravity CLI (`~/.gemini/config/mcp_config.json`) and OpenCode (`~/.config/opencode/opencode.json`).
  - **Embeddings / Reranker**: Local CPU ONNX `intfloat/multilingual-e5-small` (384-dim) and `hindsight-ai/hs-rerank-1` (cached under `~/.cache/huggingface/hub/`).
  - **LLM**: `antigravity` provider (`gemini-4-hydrogen-medium`) via `~/.local/share/mcp/hindsight-agy-wrapper/agy`.
  - **Database**: Embedded PostgreSQL via `pg0` (`pg0://hindsight-embed-agy`) at `~/.pg0/instances/hindsight-embed-agy/` (`pg0` binaries at `~/.pg0/installation/18.7.0/`).
  - **Profile config**: `~/.hindsight/profiles/agy.env`.
- **Control Plane UI (`hindsight-agy-ui.service`, `127.0.0.1:19077`)**: `@vectorize-io/hindsight-control-plane@1.3.1` under `~/.local/share/hindsight-control-plane/`, ordered `After=`/`Wants=hindsight-agy.service`.
- **Self-Learning Loop (`self-reflect` skill)**: Storage, deduplication, and background observation consolidation run on Hindsight (`recall`, `reflect`, `retain`, `list_documents`); transcript harvesting (`~/.local/share/mcp/agy-memory/recent_sessions.py`) and skill/rule crystallization (`~/.gemini/config/skills/`, `~/.gemini/config/GEMINI.md`) remain agent-driven on demand.

### Fresh-Machine Setup (Nushell)

1. **Install Hindsight (`uv tool`, Python 3.12)**:
   ```nu
   uv tool install --python 3.12 "hindsight-embed==1.3.1" --with "hindsight-api-slim[local-onnx,embedded-db]==1.3.1"
   ```

2. **Configure `~/.hindsight/profiles/agy.env`** (active keys):
   ```ini
   HINDSIGHT_API_LLM_PROVIDER=antigravity
   HINDSIGHT_API_LLM_MODEL=gemini-4-hydrogen-medium
   HINDSIGHT_API_PORT=9077

   # Hindsight Embed settings
   HINDSIGHT_API_EMBEDDINGS_PROVIDER=onnx
   HINDSIGHT_API_RERANKER_PROVIDER=onnx
   ```

3. **Arch Linux `pg0` `libreadline.so.8` fix**:
   `pg0` 18.7.0 bundles an older `libreadline.so.8` that breaks Arch's `/bin/sh` (Bash 5.3) with `undefined symbol: rl_print_keybinding` during `initdb`. Back it up and symlink Arch's system library (re-apply after any `pg0` upgrade):
   ```nu
   let pg0_lib = ($env.HOME | path join ".pg0/installation/18.7.0/lib/libreadline.so.8")
   mv $pg0_lib $"($pg0_lib).pg0.bak"
   ln -s /usr/lib/libreadline.so.8 $pg0_lib
   ```

4. **Install the `agy` auto-cleanup wrapper**:
   Place an executable Python wrapper (`#!/usr/bin/env -S python3 -B`, `chmod +x`) at `~/.local/share/mcp/hindsight-agy-wrapper/agy` that proxies `stream-json` calls to `/usr/bin/agy`, captures the transient conversation UUID, and runs `/usr/bin/agy conversations clean --yes <id>` on exit so Hindsight's internal LLM calls do not pollute `agy` conversation history.

5. **Install the Control Plane Web UI**:
   ```nu
   mkdir ~/.local/share/hindsight-control-plane
   cd ~/.local/share/hindsight-control-plane
   npm install @vectorize-io/hindsight-control-plane@1.3.1
   ```

6. **Create & enable `systemd --user` units**:
   - `~/.config/systemd/user/hindsight-agy.service`:
     ```ini
     [Unit]
     Description=Hindsight Local Memory Server (profile: agy)
     After=network-online.target

     [Service]
     Type=simple
     EnvironmentFile=%h/.hindsight/profiles/agy.env
     Environment=HINDSIGHT_API_DATABASE_URL=pg0://hindsight-embed-agy
     Environment=HINDSIGHT_API_HOST=127.0.0.1
     Environment=HINDSIGHT_API_PORT=9077
     Environment=PATH=%h/.local/share/mcp/hindsight-agy-wrapper:%h/.local/bin:/usr/local/bin:/usr/bin
     ExecStart=%h/.local/share/uv/tools/hindsight-embed/bin/hindsight-api --host 127.0.0.1 --port 9077
     Restart=on-failure
     RestartSec=5

     [Install]
     WantedBy=default.target
     ```
   - `~/.config/systemd/user/hindsight-agy-ui.service`:
     ```ini
     [Unit]
     Description=Hindsight Control Plane UI (profile: agy)
     After=hindsight-agy.service
     Wants=hindsight-agy.service

     [Service]
     Type=simple
     Environment=PATH=/usr/local/bin:/usr/bin
     Environment=PORT=19077
     Environment=HOSTNAME=127.0.0.1
     Environment=HINDSIGHT_CP_DATAPLANE_API_URL=http://127.0.0.1:9077
     ExecStart=%h/.local/share/hindsight-control-plane/node_modules/.bin/hindsight-control-plane --hostname 127.0.0.1 --port 19077 --api-url http://127.0.0.1:9077
     Restart=on-failure
     RestartSec=5

     [Install]
     WantedBy=default.target
     ```
   - Enable and start both:
     ```nu
     systemctl --user daemon-reload
     systemctl --user enable --now hindsight-agy.service hindsight-agy-ui.service
     ```

### Known Gotchas

- **`"You did not call any tools... call the finish tool."` in `agy` transcripts**: Expected behavior of `agy`'s harness with `gemini-4-hydrogen-medium` (emits raw JSON on step 1, calls `finish` on step 3); Hindsight still receives valid `structured_output` and succeeds.
- **Internal Hindsight transcripts in `recent_sessions.py`**: Hindsight's `antigravity` provider generates transient transcripts containing `"You keep a long-term memory..."` or `"Extract SIGNIFICANT facts..."`. Skip these when running `self-reflect` (and note `recent_sessions.py` needs `BypassSandbox: true` via `bash-review` to read sibling brain directories).

---

## 8. OpenCode Setup (Plugins, Auth & Shared Hindsight MCP)

OpenCode (`opencode` from Arch `extra`, `>= 2.4.0` required for `google-agy-acp`) shares skills (`~/.gemini/config/skills`) and the local Hindsight memory bank (`http://127.0.0.1:9077/mcp/default/`) with Antigravity CLI (`agy`), while keeping `nushell` and `bash-review` MCP servers exclusive to `agy`.

### Tracked vs. Excluded Files

- **Tracked in `watching_files.txt`**:
  - `~/.config/opencode/AGENTS.md` — global OpenCode agent rules (use `opencode-bridge_bridge` tools over ACP, proactively query Hindsight for past experiences, `~/Vibe/` workspace convention, plus Nushell, `pkexec`, MangoWM, and dotfiles rules).
  - `~/.config/opencode/opencode.json` — local `local` (`llama.cpp`) and `strata` (`qwen4-35b-a3b-compact`) providers, configured `agents` (`compaction`, `general`, `explore`), plugins (`/home/roychuang/Vibe/opencode-agy-auth` listed **before** `@slkiser/opencode-quota`), shared `skills`, and `mcp.servers.hindsight`.
  - `~/.config/opencode/cli.json` — TUI layout, diffs, tabs, and session settings.
  - `~/.config/opencode/opencode-quota/settings.jsonc` — disables `copilot` and `opencode-go` (Google AGY only) and turns off completion toast popups (`toast.show: false`).
- **Excluded (runtime / host state & credentials)**:
  - `~/.config/opencode/node_modules/`, `package-lock.json`, `service.json`
  - `~/.local/share/opencode/opencode.db` (provider logins & session history) and `~/.local/share/opencode/agy-acp/`
  - `~/Vibe/opencode-agy-auth/` (cloned git repo + `node_modules/` + `dist/` build output)

### Local `opencode-agy-auth` & `opencode-bridge` Setup

Instead of the published npm package `@anthonyhaussman/opencode-agy-auth`, `~/.config/opencode/opencode.json` loads a local checkout & build at `~/Vibe/opencode-agy-auth` (upstream `main` at `8ab977d` / `1.5.27`, which includes `session/resume`, `session/fork`, pooled tool-free side-call agent, configurable bridge timeout, in-place `set_model`, upstream `tools: []` dropping `agy` built-in `read_file`, and hardened turn/proxy recovery). Upstream is the sole source of truth — never bump local versions (`package.json`, `agy-plugin/plugin.json`, `AGY_PLUGIN_VERSION`).

- **Local patches** (full diff and reproduction log in [`docs/opencode-agy-auth-local-patches.md`](docs/opencode-agy-auth-local-patches.md)):
  - **`Tool result before call` fix** (`src/acp/language-model.ts`):
    - In `AgyAcpLanguageModel` (`consume()`), call `turn.mapper.finish()` instead of `turn.mapper.flush()` before returning `{ kind: "tool-calls" }` while `!turn.settled`, closing unresolved provider-executed tool calls in the same `doStream` step.
  - **Shared MCP bridge tool schema union** (`src/acp/{mcp-bridge,live-session,language-model,register}.ts`):
    - Decouples `advertisedTools` (`tools/list`) from callable `tools` (`tools/call`) in `McpBridge.start()` and shares a process-wide `sharedKnownTools` union in `register.ts` merged synchronously in `doStream()` before any `await`, so narrower subagents (like `explore`) never wipe schemas such as `execute.json` from `agy`'s shared schema cache.
  - **Isolated `--gemini-dir` & `opencode.md` prompt overrides** (`src/acp/{constants,process,agy-plugin}.ts`, `agy-plugin/agents/opencode.md`, `test/acp/{agy-plugin,language-model}.test.ts`):
    - Spawns both primary and side-call `agy acp` processes with `--gemini-dir ~/.local/share/opencode/agy-acp/gemini-home/.gemini` via `agySpawnArgs()` / `agySideSpawnArgs()`. `ensureIsolatedGeminiDir()` symlinks only read-only auth/identity files (`jetski-standalone-oauth-token`, `antigravity-cli/antigravity-oauth-token`, `antigravity-cli/installation_id`) from `~/.gemini` and manages `opencode-bridge` with `HOME=~/.local/share/opencode/agy-acp/gemini-home`, preventing standalone `GEMINI.md`, `hooks.json`, and extra MCP servers (such as `hindsight`) from leaking into OpenCode.
    - Instructs the model in `agy-plugin/agents/opencode.md` to read `<appDataDir>/mcp/opencode-bridge_bridge/<tool>.json` using OpenCode's `read` tool (`call_mcp_tool` with `ToolName: "read"`) before the first call of any other tool, and overrides `agy`'s hardcoded `<artifacts>`/`<messaging>` wrapper blocks (direct chat summaries in standard GFM without `carousel` blocks, `/tmp/opencode/` for scratch, `~/Vibe/` for working projects).
  - **Fix `unknown tool: "call_mcp_tool"` race condition under isolated `--gemini-dir`** (`src/acp/{mcp-bridge,live-session,constants}.ts`):
    - Defers `McpBridge.markClient()` until the HTTP `tools/list` response finishes flushing (`res.once("finish")`), and adds `waitForBridgeIngest()` in `LiveSession.create()` (polling schema file `mtimeMs` + 15 ms settle, bounded by 250 ms) so `session/prompt` is never sent before `agy` finishes ingesting `opencode-bridge_bridge`.
- **`opencode-bridge` (`agy` plugin)**:
  - Installed automatically into OpenCode's isolated `~/.local/share/opencode/agy-acp/gemini-home/.gemini/config/plugins/` via `HOME=~/.local/share/opencode/agy-acp/gemini-home agy plugin install` on first use of `google-agy-acp` (leaving standalone `~/.gemini/config/plugins/` untouched). Bridges OpenCode tools to `agy` over a local bearer-authenticated MCP server on `127.0.0.1` via `agy-plugin/bridge-proxy.mjs`, with a 170 s soft timeout ahead of `agy`'s 180 s hard MCP timeout.
  - Never edit `~/.local/share/opencode/agy-acp/gemini-home/.gemini/config/*` by hand for `opencode-bridge`, and never uninstall `opencode-bridge` while an OpenCode session is active (it hot-unloads `opencode-bridge_bridge` mid-session; uninstall only outside active sessions with `with-env { HOME: ($env.HOME | path join ".local/share/opencode/agy-acp/gemini-home") } { agy plugin uninstall opencode-bridge }` and restart `opencode serve --service`).

### Fresh-Machine Setup (Nushell)

1. **Prerequisites**: Install `opencode` (Section 3A), install & sign into `agy` (`antigravity-cli`, Section 3B), deploy dotfiles (`push_to_home.py`, Section 5), and start `hindsight-agy.service` (Section 7).
2. **Clone, build, and test `opencode-agy-auth` in `~/Vibe/opencode-agy-auth`**:
   ```nu
   mkdir ~/Vibe
   git clone https://github.com/anthonyhaussman/opencode-agy-auth.git ~/Vibe/opencode-agy-auth
   cd ~/Vibe/opencode-agy-auth
   npm install
   # Apply the 4 local patches documented in docs/opencode-agy-auth-local-patches.md if not yet upstreamed
   npm run build
   npm test
   ```
3. **Ensure `@slkiser/opencode-quota` is installed** (OpenCode auto-installs plugins declared in `opencode.json`, keeping `/home/roychuang/Vibe/opencode-agy-auth` before `@slkiser/opencode-quota`):
   ```nu
   opencode plugin add @slkiser/opencode-quota
   ```
4. **Authenticate `google-agy-acp`** (stored in `~/.local/share/opencode/opencode.db`; initializes `~/.local/share/opencode/agy-acp/gemini-home/.gemini` and installs `opencode-bridge` there on first use; `@slkiser/opencode-quota` reads quota directly via `agy -p /usage --output-format json`, so the retired direct `google-agy` OAuth login is no longer needed):
   ```nu
   opencode auth login google-agy-acp
   ```
5. **Verify**:
   Run `opencode plugin list`, `opencode auth list`, and `opencode mcp list` (confirming `hindsight` is connected), then check `/quota_status` inside the TUI.

---

## 9. Local Utilities & `~/Vibe/bin/` Launchers

Agent-created projects, local clones/patches, and utility scripts live under `~/Vibe/` (kept separate from `~/Projects/`). `~/Vibe/bin` is added to `PATH` in `~/.config/nushell/env.nu` and `~/.bashrc` (and automatically picked up by `~/.local/bin/fuzzel-wrapper`, which queries Nushell's `PATH`).

### Launchers in `~/Vibe/bin/`

| Command | Target / Mode | Behavior |
|---|---|---|
| `clip_drop` | `~/Vibe/clip_drop/clip_drop.py` (port `8765`) | Executable wrapper (tracked in `watching_files.txt`): runs inside `footclient -T "Clip Drop" -a clip_drop` when launched without a TTY (`! -t 0`, e.g. from `fuzzel`), or directly in-place in a terminal. |
| `document_scanner` | `~/Vibe/document_scanner/{cli.py,server.py}` (port `8766`) | Executable wrapper (tracked in `watching_files.txt`) using `~/Vibe/document_scanner/.venv/bin/python`: `document_scanner scan ...` runs `cli.py` directly; server mode runs `server.py` inside `footclient -T "Document Scanner" -a document_scanner` when launched without a TTY (`! -t 0`), or directly in a terminal. |
| `fuzzel-open` | `~/Vibe/fuzzel-open/fuzzel_open.py` | Symlink: fast Wayland file picker and native `fuzzel` app launcher. |
| `media-chooser` | `~/Vibe/media-chooser/media-chooser.nu` | Symlink: choose active media player and sync focus across `playerctld` and Noctalia (`dev.noctalia.Mpris`). |
| `mermaid-plotter` | `~/Vibe/mermaid-plotter/mermaid-plotter.py` | Symlink to the standalone GTK4 + Libadwaita + WebKitGTK 6.0 desktop app. |
| `noctalia-curtain` | `~/Vibe/noctalia-curtain/build/noctalia-curtain` | Symlink: native C++20 Wayland display curtain (`zwlr_layer_shell_v1`) with Noctalia widgets, blur, and idle/sleep inhibition. |
| `qr_popup` | `~/Vibe/qr_popup.py` | Symlink: standalone GTK4 + Libadwaita (Tkinter fallback) QR code popup utility. |
| `warp-geo` | `~/Vibe/warp-geo/warp-geo.nu` | Symlink: compares Cloudflare WARP status vs. Google GeoIP across IPv4/IPv6. |

### Fresh-Machine Setup (Nushell)

`~/Vibe/bin/clip_drop` and `~/Vibe/bin/document_scanner` are regular wrapper scripts deployed by `push_to_home.py`. Symlinks under `~/Vibe/bin/` are excluded from `watching_files.txt` and must be recreated once on a fresh machine:

1. **Create `~/Vibe/bin` and set up `document_scanner`'s virtualenv** (`uv.lock` / `pyproject.toml` pin Python `>=3.11,<3.13` with `onnxruntime-gpu` overriding CPU `onnxruntime`):
   ```nu
   mkdir ~/Vibe/bin
   cd ~/Vibe/document_scanner
   uv sync
   ```
2. **Build `noctalia-curtain`** (generates Wayland protocol headers into `build/`, compiles `build/noctalia-curtain`, and symlinks `~/Vibe/bin/noctalia-curtain`):
   ```nu
   nu ~/Vibe/noctalia-curtain/build.nu
   ```
3. **Create the `~/Vibe/bin/` symlinks** (not tracked in `watching_files.txt`):
   ```nu
   ln -sfn ($env.HOME | path join "Vibe/fuzzel-open/fuzzel_open.py") ($env.HOME | path join "Vibe/bin/fuzzel-open")
   ln -sfn ($env.HOME | path join "Vibe/media-chooser/media-chooser.nu") ($env.HOME | path join "Vibe/bin/media-chooser")
   ln -sfn ($env.HOME | path join "Vibe/mermaid-plotter/mermaid-plotter.py") ($env.HOME | path join "Vibe/bin/mermaid-plotter")
   ln -sfn ($env.HOME | path join "Vibe/noctalia-curtain/build/noctalia-curtain") ($env.HOME | path join "Vibe/bin/noctalia-curtain")
   ln -sfn ($env.HOME | path join "Vibe/qr_popup.py") ($env.HOME | path join "Vibe/bin/qr_popup")
   ln -sfn ($env.HOME | path join "Vibe/warp-geo/warp-geo.nu") ($env.HOME | path join "Vibe/bin/warp-geo")
   ```
4. **Verify or recreate the `footclient`-backed wrappers** for `clip_drop` and `document_scanner` in `~/Vibe/bin/` (`chmod +x` if not already deployed by `push_to_home.py`):
   - `~/Vibe/bin/clip_drop`:
     ```sh
     #!/bin/sh
     TARGET="/home/roychuang/Vibe/clip_drop/clip_drop.py"
     if [ ! -t 0 ] && command -v footclient >/dev/null 2>&1; then
         exec footclient -T "Clip Drop" -a clip_drop "$TARGET" "$@"
     fi
     exec "$TARGET" "$@"
     ```
   - `~/Vibe/bin/document_scanner`:
     ```sh
     #!/bin/sh
     VENV_PY="/home/roychuang/Vibe/document_scanner/.venv/bin/python"
     if [ "${1:-}" = "scan" ]; then
         exec "$VENV_PY" /home/roychuang/Vibe/document_scanner/cli.py "$@"
     fi
     if [ ! -t 0 ] && command -v footclient >/dev/null 2>&1; then
         exec footclient -T "Document Scanner" -a document_scanner "$VENV_PY" /home/roychuang/Vibe/document_scanner/server.py "$@"
     fi
     exec "$VENV_PY" /home/roychuang/Vibe/document_scanner/server.py "$@"
     ```
   > If LAN access to `document_scanner` (port `8766`) is needed alongside `clip_drop` (`8765`), allow `8766/tcp` in `ufw` as well.

---

## 10. Post-Install Verification Checklist

```sh
# 1. Core services, Firewall, ZRAM, GPU, and Waydroid
systemctl is-active NetworkManager iwd bluetooth sddm seatd ufw bat-multi-user waydroid-container
sudo ufw status verbose
cat /etc/NetworkManager/conf.d/wifi-backend.conf
iwctl known-networks list
zramctl
nvidia-smi
ls /usr/share/vulkan/icd.d/
waydroid status
grep -E 'video|uhid|pulse' /var/lib/waydroid/lxc/waydroid/config_nodes /var/lib/waydroid/lxc/waydroid/config_session || true

# 2. Session environment, Qt/KDE Breeze Dark, and Noctalia Polkit
systemctl --user show-environment | grep -E 'QT_|XMODIFIERS|XCURSOR|UBUNTU_MENUPROXY|GTK_MODULES|XDG_CURRENT_DESKTOP'
noctalia config validate
noctalia msg config-get shell.polkit_agent
kreadconfig6 --file kdeglobals --group General --key ColorScheme
kreadconfig6 --file kdeglobals --group KDE --key widgetStyle
kreadconfig6 --file kdeglobals --group Icons --key Theme
QT_QPA_PLATFORMTHEME=kde QT_QPA_PLATFORM=offscreen qtdiag6 | grep -A 35 '^Theme:'

# 3. GTK, Portals, and Fcitx5 IM
gsettings get org.gnome.desktop.interface color-scheme
gsettings get org.gnome.desktop.interface gtk-theme
cat ~/.config/xdg-desktop-portal/portals.conf
QT_IM_MODULE=fcitx QT_IM_MODULES="wayland;fcitx;ibus" fcitx5-qt5-immodule-probing
QT_IM_MODULE=fcitx QT_IM_MODULES="wayland;fcitx;ibus" fcitx5-qt6-immodule-probing

# 4. Hindsight memory services, OpenCode, ~/Vibe/bin launchers, & dotfiles sync state
systemctl --user is-active hindsight-agy.service hindsight-agy-ui.service
opencode --version
opencode plugin list
opencode auth list
opencode mcp list
ls -la ~/Vibe/bin/
which clip_drop document_scanner fuzzel-open media-chooser mermaid-plotter noctalia-curtain qr_popup warp-geo
python3 ~/Projects/dotfiles/pull_from_home.py --dry-run
```
