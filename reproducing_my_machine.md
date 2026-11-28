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
  kitty foot tmux helix vim ex-vi-compat zed yazi \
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
  steam cmatrix fortune-mod misfortune ponysay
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

5. **Enable system & user services**:
   ```sh
   # wpa_supplicant stays disabled/stopped when wifi.backend=iwd
   sudo systemctl enable --now \
     NetworkManager iwd bluetooth seatd systemd-resolved systemd-timesyncd \
     bootvine bootvine-shutdown bat-multi-user \
     nvidia-persistenced nvidia-suspend nvidia-hibernate \
     nvidia-resume nvidia-suspend-then-hibernate
   sudo systemctl enable sddm

   # Optional firewall (if using ufw)
   # sudo systemctl enable --now ufw && sudo ufw enable

   # User services
   systemctl --user enable --now pipewire.service pipewire-pulse.socket wireplumber.service xdg-user-dirs.service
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
   Create an always-on global rule instructing agents to present batch commands and temporary/scratch scripts in full before executing them (and adjust CLI display verbosity or keybindings interactively in `agy` via `/config` and `/keybindings`).

8. **GoldenDict-ng offline dictionaries** (`~/Documents/Dictionary/`):
   `~/.config/goldendict/config` and `~/.config/goldendict/styles/` are tracked in `watching_files.txt`, while the offline MDict dictionary files (`.mdx`/`.mdd`/`.css`/`.js`, ~1 GB total) are kept outside git. Copy them into `~/Documents/Dictionary/` so GoldenDict-ng can index them into `~/.cache/goldendict/index/` on launch (`vulkan-intel` must be installed for Qt6 WebEngine to render articles on Wayland).

9. **Reboot or re-login via SDDM -> Mango**, or run `dbus-update-activation-environment --systemd` for live session env propagation (`docs/gtk-qt-setup.md` has the exact command).

---

## 7. Post-Install Verification Checklist

```sh
# 1. Core services, ZRAM, and GPU
systemctl is-active NetworkManager iwd bluetooth sddm seatd bat-multi-user
cat /etc/NetworkManager/conf.d/wifi-backend.conf
iwctl known-networks list
zramctl
nvidia-smi
ls /usr/share/vulkan/icd.d/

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

# 4. Dotfiles sync state
python3 ~/Projects/dotfiles/pull_from_home.py --dry-run
```
