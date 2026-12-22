<div align="center">

<img src="branding/identity/logo.png" alt="Luna OS emblem" width="120">

# Luna OS

Luna OS is a faith-inspired personal Linux distribution. For compatibility, the former project name and legacy identifiers remain in package names, commands, some application search labels, configuration paths, device identifiers, documentation filenames and repository URLs.

**A faith-inspired, lightweight, keyboard-driven Arch Linux experience.**

[![Development version](https://img.shields.io/badge/development-0.6.0--alpha-66D9E8?style=flat-square)](docs/releases/0.6.0-alpha.md)
[![Published alpha](https://img.shields.io/badge/download-0.5.1--alpha-A78BFA?style=flat-square)](https://github.com/Joyceson71/GhostOS/releases/tag/v0.5.1-alpha)
![Architecture](https://img.shields.io/badge/architecture-x86__64-172638?style=flat-square)
![Base](https://img.shields.io/badge/base-Arch%20Linux-1793D1?style=flat-square)
![Desktop](https://img.shields.io/badge/desktop-Hyprland-0B1220?style=flat-square)

[Features](#features) · [Download](#download) · [Commands](#luna-os-commands) · [Performance](#performance) · [Build](#build-and-test) · [Roadmap](#roadmap)

</div>

> **Alpha software:** Luna OS is an experimental personal distribution, not a production-ready or security-hardened operating system. Use disposable virtual machines for installation testing. Keep backups and rescue media available.

## What is Luna OS?

Luna OS combines the upstream Arch Linux software ecosystem with a cohesive
Hyprland desktop, original faith-inspired branding, system diagnostics and
recovery-oriented utilities. Its goal is a responsive daily computing
environment with a small desktop footprint, practical developer tools and
transparent system maintenance.

The current distribution uses upstream Linux, systemd, Pacman and ext4.
Luna OS does not replace these components or claim to ship its own kernel.

## Features

| Area | Implementation in the development tree |
| --- | --- |
| Desktop | Hyprland, one transparent Unseen Waybar, Rofi, Kitty and Dunst |
| Appearance | Six Luna themes, adaptive wallpaper palettes and faith-inspired artwork |
| Boot | Faithful Witness GRUB theme and Plymouth splash, visible three-second countdown on new installations |
| Login | SDDM with matching Luna OS branding |
| Cursor | Animated Luna Xcursor in 24, 32, 48 and 64 px; Adwaita fallback for specialist cursors |
| Performance | Lightweight, balanced and hardware-aware automatic motion profiles |
| Connectivity | Waybar network and Bluetooth status; on-demand settings instead of resident tray applets |
| Management | Luna Control Center, Luna Update, Luna FS, Luna Security and Luna Boot diagnostics |
| Recovery | Configuration backups, guarded migration, rollback and recovery readiness checks |
| Native utilities | Luna Eye, Luna Shield, Luna Command, Luna Vault, Luna Profiles, Luna Trace, Luna Void, Luna Restore and performance reporting |
| Installation | Calamares on a restricted plain-ext4 installation path |

The table describes the **current source tree**, not the contents of every
previously published ISO. Some features require new signed packages or
an explicit migration on existing installations.

### The Faithful Witness experience

<img src="branding/grub/obsidian/background.png" alt="Faithful Witness boot background" width="720">

*Actual boot-theme background asset. This is not a screenshot of the running desktop.*

The Faithful Witness boot menu, splash and login share a cinematic lighthouse scene,
Scripture (John 1:5) and a restrained gold-and-midnight palette. GRUB uses a
non-interlaced 8-bit RGB PNG, native selection panel and countdown. The desktop
supports wallpaper-driven colors while retaining a lightweight fallback mode.
Plymouth now fades in the verse and title, animates a small gold beacon and
handles masked password prompts and ordinary questions. These paths were
verified in a diskless QEMU guest, not the installed system.
See [the boot and login theme](docs/LUNA-FAITH-BOOT.md) for screenshots and test boundaries.

See [branding](docs/GHOST-BRAND.md) and [desktop recovery](docs/DESKTOP-RECOVERY.md).

### Native desktop utilities

| Utility | Access | Purpose |
| --- | --- | --- |
| [Luna Eye](docs/GHOSTEYE.md) | Ctrl+Alt+E | Local network monitoring |
| [Luna Shield](docs/GHOSTSHIELD.md) | Ctrl+Alt+S | Read-only security review |
| [Luna Command](docs/GHOSTCOMMAND.md) | Super+Shift+D | Apps, windows, files and settings search |
| [Luna Vault](docs/GHOSTVAULT.md) | Ctrl+Alt+V | Per-file GnuPG encrypted copies |
| [Luna Profiles](docs/GHOSTPROFILES.md) | Ctrl+Alt+G | Editable application groups |
| [Luna Trace](docs/GHOSTTRACE.md) | Ctrl+Alt+J | Session workspace timeline |
| [Luna Void](docs/GHOSTVOID.md) | Archived | Requires the retired presence-shell implementation |
| [Luna Restore](docs/GHOSTRESTORE.md) | Ctrl+Alt+K | Verified desktop snapshots |
| [Performance](docs/PERFORMANCE.md) | ghost-performance | On-demand performance report |

Unseen Waybar is the only automatically started desktop bar. All historical shell recovery shortcuts now ensure that same Waybar is running. The retired native presence-shell implementation remains in the source tree for development but is not started by the desktop session.
The latest development tools are not in the previously published ISO.
See [release readiness](docs/RELEASE-READINESS.md) for remaining gates.

## Download

| Channel | Version | Status |
| --- | --- | --- |
| [Published release](https://github.com/Joyceson71/GhostOS/releases/tag/v0.5.1-alpha) | 0.5.1 Alpha | Experimental pre-release |
| [Development branch](https://github.com/Joyceson71/GhostOS/tree/main) | 0.6.0 Alpha (proposed) | Local qualification; distribution build blocked |

The published 0.5.1 Alpha ISO is split into two parts because of the
release asset size limit. Download **both numbered parts**, the signed
checksum manifests, the release public key and DOWNLOAD-INSTRUCTIONS.txt
from the release page.

Before reconstructing the image, independently verify the project key
fingerprint against [the signing documentation](docs/SIGNING-KEYS.md) and
authenticate the manifests. Then follow the release instructions to verify
both parts and the reconstructed ISO.

See [release instructions](docs/RELEASING.md) for details. Do not install
an unverified image or use the alpha installer on a disk containing
important data.

## Luna OS commands

The current core package provides the following commands. For a source
checkout before package deployment, use `bash tools/ghostctl` in place of
`ghostctl`.

| Command | Purpose |
| --- | --- |
| `ghostctl info` | System identity |
| `ghostctl boot` | Boot timing and critical path |
| `ghostctl memory` | Memory and swap diagnostics |
| `ghostctl storage` | Storage overview |
| `ghostctl doctor` | General system diagnostics |
| `ghostctl fs health` | Filesystem and capacity audit |
| `ghostctl security audit` | Kernel, permissions and repository policy audit |
| `ghostctl recovery audit` | Boot and fallback readiness |
| `ghost-control` | Desktop control center |
| `ghost-update check` | Check upstream package updates |
| `ghost-backup create` | Create a configuration backup |

### Luna OS privilege command (legacy executable)

`ghost` delegates directly to the real sudo executable. It preserves
authentication, permissions, sudoers rules and logging. It does not grant
additional privileges or replace the original sudo binary.

Once installed:

```bash
ghost pacman -Syu
ghost systemctl status
ghost reboot
```

The current signed package deployment is pending; existing installations
may still have an older core CLI. See [core management](docs/CORE.md).

### Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| Super + Enter | Terminal |
| Super + D | Application launcher |
| Super + E | File manager |
| Super + B | Browser |
| Super + Q | Close window |
| Super + Alt + C | Luna Control Center |
| Super + T | Theme menu |
| Super + Alt + Right / Left | Next / previous wallpaper |
| Super + Shift + R | Reload Hyprland |
| Super + Alt + F | Fallback desktop |

These are source defaults; existing user configurations may differ.

## Performance

Measurements from the development laptop on December 3, 2026. They are
individual test observations, not system requirements or universal results.

| Metric | Before | After / current |
| --- | ---: | ---: |
| Waybar and resident network/Bluetooth applet memory (PSS) | 109.67 MiB | 36.28 MiB |
| GRUB background asset | 627,601 bytes | 61,723 bytes |
| Installed GRUB countdown | 8 s | 3 s (new source default) |
| Source testbench | — | 126 passed, 0 failed |

Removing resident applets reduced their combined desktop PSS by 73.39 MiB.
In the same live sample, total used system memory changed from 2426.2 MiB
to 2418.0 MiB. Applications remained open, so this was **not a clean idle
boot benchmark**. Bluetooth pairing notifications or applet-specific
features may require launching an applet manually.

### Boot timing

| Stage | Measured | Projected with shorter countdown |
| --- | ---: | ---: |
| Firmware | 3.099 s | 3.099 s |
| Bootloader | 11.134 s | 6.134 s |
| Kernel | 5.471 s | 5.471 s |
| Userspace | 2.747 s | 2.747 s |
| Total | **22.453 s** | **17.453 s** |

The projected value assumes otherwise identical boot conditions. A
post-change reboot measurement is pending. Graphical target timing is
not necessarily the time until the entire desktop is rendered.

The development tree also includes a ZRAM policy (LZ4, half of RAM
capped at 4 GiB), guarded motion-profile changes and separate kernel and
initramfs research tools. These are not claims of measured swap or custom
kernel performance.

## Existing installations

Review the source and make a backup before applying changes. Do not install
unsigned candidate packages or bypass signature checks.

```bash
cd ~/GhostOS
git pull --ff-only origin main
bash scripts/validate-release.sh --source-only
```

On supported installed Luna OS systems, the reviewed branding and fastboot
helpers require administrator authorization:

```bash
sudo /usr/bin/python -I scripts/install-ghost-brand.py
sudo /usr/bin/python -I scripts/ghost-fastboot.py
```

If `ghost` is installed, it can be used instead of `sudo`. These helpers
back up affected files and attempt rollback on handled errors. Fastboot
requires the stock visible GRUB menu and refuses unexpected boot-entry
changes. Neither helper regenerates the working initramfs. Plymouth
branding changes require a separately validated rebuild.

Read the [branding guide](docs/GHOST-BRAND.md), [boot guide](docs/GHOSTBOOT.md)
and [desktop migration guide](docs/DESKTOP-MIGRATION.md) before proceeding.

## Source layout

| Path | Responsibility |
| --- | --- |
| `config/` | Desktop defaults and user configuration templates |
| `branding/` | Original identity, cursor, wallpapers and boot themes |
| `installer/` | Calamares configuration |
| `tools/` | Desktop and core system utilities |
| `iso/ghostos/` | Archiso profile and synchronized overlay |
| `pkgbuilds/` | Custom package recipes and pinned Calamares packaging |
| `scripts/` | Build, synchronization, validation and migration tools |
| `docs/` | Architecture, maintenance, release and recovery guides |

The source directories own their respective generated overlay paths.
Do not edit generated copies independently.

## Build and test

Use a native x86_64 Arch-compatible build host. The project uses Archiso,
a pinned Calamares packaging submodule and signed local packages. Rolling
repositories mean recorded build inputs provide traceability, not
bit-for-bit reproducibility.

```bash
git clone https://github.com/Joyceson71/GhostOS.git
cd GhostOS
git submodule update --init pkgbuilds/calamares
bash scripts/check-build-host.sh
```

Install the dependencies described in [RELEASING.md](docs/RELEASING.md).
For source-only checks, install Python, PyYAML, Pillow, Lua, jq, GRUB,
Git and the required command-line utilities.

```bash
python scripts/sync-profile.py --apply
bash scripts/validate-release.sh --source-only
```

After reviewing and committing changes, a native Arch builder can stage
an unsigned update candidate for inspection:

```bash
bash scripts/build-update-repo.sh
```

This builds and verifies candidate payloads for `ghostctl`, `ghostos-desktop`
and `ghostos-memory`. **It does not publish or authorize installation of
unsigned packages.** Signing and release gates are described in the
[update repository guide](docs/UPDATE-REPOSITORY.md).

Prepare the signed build inputs according to the release guide before
building an ISO and testing disposable virtual disks:

```bash
bash scripts/build-iso.sh
bash scripts/test-iso.sh uefi
bash scripts/test-iso.sh bios
bash scripts/test-iso.sh installed-uefi
bash scripts/test-iso.sh installed-bios
```

Archiso compilation requires local administrator authorization. Do not
run installation tests against physical disks. Record test evidence for
the exact ISO being considered for publication.

## Roadmap

| Area | Development status |
| --- | --- |
| Faith-inspired desktop and Luna identity | Implemented in source |
| Luna diagnostics and privilege command | Implemented; signed deployment pending |
| Desktop memory optimization | Live applet sample verified |
| Guarded branding and performance rollback | Source fixtures passed |
| Fastboot countdown | Implemented; native reboot verification pending |
| ZRAM | Policy prepared; native activation and testing pending |
| Luna Linux kernel candidate | Experimental recipe; compilation and boot tests pending |
| Fallback initramfs | Readiness audit available; working fallback image pending |
| Signed update distribution | Candidate staging available; signing and enrollment pending |
| Full BIOS/UEFI installation and recovery testing | Pending for current development revision |
| Stable release | Not yet available |

## Documentation

| Guide | Topic |
| --- | --- |
| [Release notes](docs/releases/0.6.0-alpha.md) | Development changes |
| [Release checklist](docs/RELEASE-CHECKLIST.md) | Publication gates |
| [Releasing](docs/RELEASING.md) | ISO build and verification |
| [Signing keys](docs/SIGNING-KEYS.md) | Project trust |
| [Core management](docs/CORE.md) | CLI commands |
| [Luna Boot](docs/GHOSTBOOT.md) | Fastboot and recovery |
| [Luna Linux kernel candidate](docs/GHOSTKERNEL.md) | Experimental kernel |
| [Initramfs](docs/INITRAMFS.md) | Compression and validation |
| [Luna FS](docs/GHOSTFS.md) | Storage diagnostics |
| [Luna Security](docs/GHOSTSECURITY.md) | Read-only security audit |
| [Desktop migration](docs/DESKTOP-MIGRATION.md) | Upgrade and rollback |
| [Maintenance](docs/MAINTENANCE.md) | System maintenance |

## Limitations and licensing

The alpha installer supports ordinary ext4 partitions only. LUKS, LVM,
manual partitioning and dual-boot support remain unvalidated or disabled.
The custom kernel, full system restoration and security hardening are
not completed features. A passing source suite is not proof of reliable
installation or booting on all hardware.

Luna OS includes original project assets and upstream free/open-source
components governed by their respective licenses. A project-wide licensing
and redistribution review is still required.

## Contributing

Report reproducible issues through [GitHub Issues](https://github.com/Joyceson71/GhostOS/issues).
Include the Luna OS version, source commit, relevant hardware, exact
reproduction steps and sanitized logs. Never include passwords or private
keys.

Keep changes focused, synchronize generated profile files, run the source
suite and document limitations or unverified behavior.

---

<div align="center">

**Luna OS · Faithful Witness**

Built for a responsive desktop, thoughtful customization and transparent system maintenance.

</div>

## Six Luna OS themes

Luna Drift, Faithful Witness, Lesser Light, Moonlit Refuge, Night of Praise and Eternal Light are the six desktop themes. The moon-inspired designs use original reflections and references to Scripture. Open the selector with `luna-theme menu`.
Each uses its own bundled reference wallpaper, matching Waybar, launcher and application colors.
Press **Ctrl+Alt+W** for the next theme, **Ctrl+Alt+Shift+W** for the previous theme, or **Super+Alt+T** for the theme picker. **Super+Alt+Right** advances and **Super+Alt+Left** goes back in the order listed above; **Alt+Shift+W** and the wallpaper button advance in the same order. Wallpaper switching selects the associated theme.
Hover over the middle of the left edge to reveal the application sidebar. Floating desktop widgets have been removed.
The six wallpapers and decorative assets are bundled, so no separate download is required.

### System dialogs

The application launcher, power menu, confirmations, clipboard and fallback settings lists use dedicated Rofi layouts with the active palette. Power actions never accept free-form text; logout, reboot and shutdown require a second explicit selection.

### Lightweight desktop runtime

The hover sidebar uses GTK layer shell by default, with the existing Quickshell implementation
as a recovery fallback. It only redraws on hover or a theme change. The seven-pixel edge trigger
does not reserve desktop space. The wallpaper renderer skips an upload when all outputs already
show the same cached image, and the derived image cache retains the twelve most recently used
copies per cache directory, preserving the active image. Original 2560×1440 wallpapers are kept intact by the display-sized cache.

### Luna Control Center

Open system settings with **Super+Alt+C**, the sidebar settings button, or the Luna OS emblem's right-click action. Luna Control Center provides network and Bluetooth shortcuts, volume and brightness adjustments, power and animation policies, themes, diagnostics and backup tools. Settings are read on demand and applied only through explicit Apply actions. The previous menu remains available as `ghost-control legacy-menu`.

### No-reboot maintenance interfaces

- **Luna Update:** `ghost-update gui` or Luna Control Center → Maintenance. Read-only update previews, repository status and history. Full upgrades remain explicitly confirmed in the terminal and may need a reboot. Configuration backups are not package rollbacks.
- **Luna Recovery:** `ghost-recovery gui` or `ghost-restore`. Verified snapshot previews, backup-before-restore, and expanded coverage of six theme assets and the sidebar. Restore files explicitly; review before reloading.
- **Luna Battery:** Luna Control Center → Power & performance. On-demand charge, reported power, capacity-based health and cycle count where supported, with explicit power profile controls.
- **Luna Shield:** Theme-aware read-only security center. No automatic firewall, permission or service changes.

### Luna local assistant (optional)

Open `ghost-command --luna`, search for Luna in Luna Command, or open
Luna Control Center → Maintenance. Luna uses the theme-aware GTK interface and an
independently started Ollama server bound to 127.0.0.1:11434. No model is
downloaded automatically. On low-memory machines start with a small local
model; only installed models with reported size up to 4 GiB are listed.
The client requests a 2048-token context, up to 384 output tokens and
immediate model unloading after each reply. This limits usage but does
not guarantee a particular RAM footprint. Conversation history stays in
the open session; the optional System summary button fills an editable
prompt, not an automatic upload. Model answers are displayed as text,
never executed. Configure the Ollama server for local-only operation
before using private prompts. The client itself uses loopback only.

On an installed Arch system, install Ollama using the normal system
package manager after reviewing the transaction. Start its local server
manually when needed and install a small local model separately. Luna
shows a clear unavailable state if the service is not running. Neither a
startup service nor an AI model is required by the Luna OS desktop.

### Luna Battery saver

Open `ghost-command --battery` or search Luna Battery in Luna Command.
On confirmed battery power, the optional preset selects power-saver and
caps the display brightness at 50%, without increasing a lower brightness.
Review and confirm the proposed changes. Undo is available in the same open
control center session; it refuses to overwrite newer manual changes.
Reconnecting AC does not automatically restore settings. No background
service or automatic policy change is introduced. Actual battery life
depends on the workload and must be measured while unplugged.

### Luna Lab personal security workspace

Open `ghost-command --lab`, use the security workspace in the application search, or use Luna Control Center →
Maintenance. Luna Lab brings the existing defensive utilities together,
provides on-demand local read-only diagnostics, displays installed tool
availability, and includes offline HTTP-header, SHA-256 integrity and
private socket-pair exercises. It does not install tools, scan remote
systems, capture packets, or start background services. External tools
open only when explicitly selected; use them only on authorized systems.

#### Kali-style security toolkit

Luna OS uses signed Arch repository packages rather than mixing Debian/Kali
repositories into the system. The standard ISO includes the core networking
and web-security toolkit in `packages/security.txt`. Wireshark/TShark and
password-auditing utilities are optional (`packages/security-extra.txt`).
Luna Lab's Tool inventory tab groups executables, shows availability, and
copies explicit install commands. It never starts scans or installs packages
automatically. Packet capture privileges are not granted by Luna OS.
On installed systems, review the full Arch upgrade and package transaction:

```bash
sudo pacman -Syu --needed nmap tcpdump openbsd-netcat bind whois traceroute socat curl wget openssl iproute2 openssh gobuster sqlmap nikto
# Optional, only if needed:
sudo pacman -Syu --needed wireshark-qt wireshark-cli john hydra
```

ffuf is shown as externally managed, not bundled. No AUR build is
automatically fetched. Use tools only in your own or authorized labs.

### Integrated desktop services

The notification icon opens Notifications: searchable Dunst history,
plain-text message details, explicit replay/removal, and Do Not Disturb.
Right-click retains the existing DND shortcut. The center reads on open
and refresh, stores no extra history, and starts no notification daemon.
Core applications have standard desktop menu entries with descriptive
names, independent of the selected visual theme.

### System Settings

Open System Settings using the application menu or `ghost-control`.
The existing Luna Control Center now exposes persistent sidebar and wallpaper
transition preferences, with the original command-line providers as the
source of truth. About this device displays the actual OS identity,
distribution base, running kernel, architecture and active appearance.
The sidebar disable marker is included in future configuration snapshots.
Restoring a snapshot restores files; restart or reload the appropriate
desktop component to apply recovered state.

### Native desktop shell preview and design system

Super+D opens the native application overview; Super+Ctrl+D retains Rofi
as a fallback. The optional `ghost-shell preview` opens a native GTK
layer-shell panel at the bottom, with workspace navigation, clock,
battery indicator, network, notifications, settings, lock and power.
Close preview removes it. It does not replace the active Waybar or reserve
screen space. Tray, media, privacy and multi-monitor parity remain
requirements before replacing Waybar.

Native Luna Command interfaces use a shared design stylesheet and theme
tokens from `config/ghostos/design.py`. Six theme palettes and wallpapers
remain intact. This standardizes typography, spacing, borders, focus,
selection and disabled states while keeping application-specific layouts.

### Spectral terminal

Kitty uses JetBrainsMono Nerd Font, theme-aware ANSI colors and tabs,
and a compact HyDE-inspired Bash prompt with Git branch, tracked changes,
ahead/behind counts, project context, clock and nonzero exit status. Git lookups are bounded and do not enumerate
untracked files. The terminal displays the active wallpaper and system information with
Fastfetch once per new local interactive Kitty shell. A bounded startup
wait lets Kitty settle into its final window size before choosing the image;
genuinely narrow or remote terminals retain the text fallback. Run `fastfetch`
again manually, or set `GHOST_TERMINAL_FETCH=0` to disable startup output.
No external prompt framework is needed.

The console shortcut uses a separate Kitty instance group so existing sessions can finish without sharing an older GPU glyph cache.

The Fastfetch startup card uses a cached square crop of the active wallpaper,
aligned system and hardware fields, and theme-accent colors. The original
wallpapers and display-sized caches are unchanged; terminal crops have their
own bounded cache directory.

### Desktop UI refinement

The six appearances now share compact transparent system chrome, consistent
workspace and status controls, a legible clock, themed tooltips, and the same
GTK control and selection styling across the native applications, including
Recovery and Security. Theme-specific wallpapers, emblems, workspace symbols,
and window shapes remain. Notifications use a calmer card layout; the
lockscreen uses theme surfaces and consistent spacing without changing PAM.

### Luna local assistant

The native Luna CLI provides local Ollama streaming and opt-in persistent
SQLite conversations. See [Luna documentation](docs/luna.md) for setup,
privacy controls, commands, tests and implementation status.

### Luna OS for Visual Studio Code

The local `ghostos-local.ghostos-themes` extension provides six color and file-icon
themes generated from the desktop palettes, plus original Luna OS
product symbols for the activity bar and selected controls. Its optional
`ghostos.followDesktop` setting follows changes to
`~/.config/ghostos/active-appearance.json` (or XDG_CONFIG_HOME) using a
file watcher inside VS Code. Disable this setting to select a color theme
manually; disable `ghostos.followIcons` for manual icon-theme selection.
The Luna OS status-bar item opens a branded developer walkthrough. No CSS injection, editor patching, or external service is used.

Install VS Code separately using the official Linux distribution from
Microsoft or your distribution's package manager. For a user-local
Microsoft archive installation, extract to ~/.local/opt/vscode and expose
its bin/code launcher on PATH. The binary is not vendored in Luna OS.

Install the local theme extension from a trusted checkout:

    mkdir -p ~/.vscode/extensions
    cp -r config/ghostos/vscode-extension ~/.vscode/extensions/ghostos-local.ghostos-themes-1.1.0

Reload VS Code after installing or updating the extension. An existing
workspace-level theme setting may take precedence over the user theme.
Use `python scripts/generate-vscode-themes.py` after palette changes
and `python scripts/generate-vscode-icons.py` for palette-specific SVG icons.
The original product-symbol font is generated with
`python scripts/generate-vscode-icons.py --font` (requires fontTools).
Use `python scripts/check-vscode-themes.py` to check generated files.
The native VS Code application logo and unmodified built-in symbols remain;
no internal application assets are patched.

### Window management shortcuts

- Super+Up: toggle maximize (keep the panel and margins).
- Super+Down: minimize the focused regular window without closing it.
- Super+Shift+Down: restore one minimized window onto the current workspace.
- Super+F: fullscreen; Super+Q: close.

Minimization uses a dedicated hidden Hyprland special workspace. Pinned
windows and other special workspaces are not moved by this shortcut.
Restore repeatedly to retrieve multiple minimized windows.

Open the searchable window switcher with **Super+Tab**. Selecting a
minimized window restores it to the current workspace. **Super+F1** opens
the keyboard-shortcut guide, which reads active Hyprland bindings.
Both tools are also available in System Settings under Appearance.

### Alt+Tab recent-window switcher

Alt+Tab opens a native, theme-aware window selection overlay ordered by
recent focus. Hold Alt and press Tab to cycle, or Alt+Shift+Tab to cycle
in reverse. Release Alt to select; Escape cancels. Enter or clicking a
card also selects. Minimized windows can be restored from the overlay.
Win+Tab remains the searchable window manager.

The overlay runs on demand, uses app icons and titles instead of live
screenshots, and closes after selection or a 20-second safety timeout.
No resident switcher daemon or extra desktop bar is required.

### Developer workflow

Super+P opens the searchable project picker. Enter opens the selected
project in VS Code, Ctrl+Enter opens a terminal at its directory, and
Shift+Enter opens it in Dolphin. Project discovery is bounded to Luna OS
and immediate visible folders under ~/Projects, ~/projects, ~/Code and
~/code. No background indexing or project commands are executed.
Super+Ctrl+Escape opens the existing btop resource monitor. Application,
window and project launcher modes use separate application IDs so a
different invocation cannot simply activate the wrong picker.

### Luna OS Apparition cursor

The desktop defaults to an animated Xcursor extracted from the approved
eight-frame original Luna cursor concept. The apparition's pointed hood is the
click hotspot; there is no conventional arrow attached. The default size
is 32 pixels for everyday use. Eight frames per size
(24, 32, 48 and 64 pixels) loop every 880 ms with an unchanged click hotspot.
The same apparition is used across 23 animated interaction roles, with 105
standard and compatibility cursor names: links, text, busy, drag, precision,
resize, copy, prohibited, help, menu and zoom. Small integrated action marks
identify precise hotspots; uncommon unmapped names may inherit Adwaita.
No background animation service is needed. The original cursor theme identifiers `GhostOS` and `GhostOS-Phantom` are retained for compatibility.

To switch the running Hyprland session back to the static violet pointer:

    hyprctl setcursor GhostOS-Phantom 24
    gsettings set org.gnome.desktop.interface cursor-theme GhostOS-Phantom
    gsettings set org.gnome.desktop.interface cursor-size 24

For persistent selection on a stock session, set GHOSTOS_CURSOR_THEME and
XCURSOR_SIZE before login; developer installations with a local explicit
cursor startup override must update that override as well. SDDM artwork
and cursor remain unchanged. The extracted source sprite sheet is retained in branding/cursor-art. Rebuild the animated assets using
`python scripts/generate-apparition-cursor.py` and synchronize the ISO
overlay before validation.

## Experimental independent kernel

A separate freestanding x86-64 kernel, not derived from Linux, lives in [kernel/independent](kernel/independent/README.md). Version 0.0.41 adds slab redzones, free-memory poisoning, ownership validation, runtime allocator auditing and guarded NMI/machine-check stacks to the independent x86-64 kernel, building on higher-half execution, limited KASLR and existing exploit mitigations. It does not replace the Luna Linux kernel candidate or support the existing desktop yet.
