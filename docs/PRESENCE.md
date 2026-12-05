# GhostPresence

A standalone Quickshell desktop, with no full-width visible bar. The original
GhostOS emblem opens a radial launcher on hover. The center island reveals
live schematic workspace layouts (not screenshots), including recent workspace
visits. The right island expands into CPU/RAM/disk meters, native PipeWire
audio, brightness, notification, network, Bluetooth, power, lock, idle-inhibit
and tray controls. A bottom media island appears only for a controllable MPRIS
player; local album art is used when available. Tooltip labels identify icons.
The shell uses a transparent masked layer, so empty space is not an input panel.
It reserves 60 pixels at the top for the floating islands.

Hover over an island to expand it; move away to collapse. Clicking the ghost
opens the application launcher; right-click opens settings. Only explicit
clicks and slider changes launch commands. Keep-awake defaults to off.
System telemetry is sampled every 2.2 seconds only while controls are open.
Wallpaper palette changes notify the shell through local IPC.

## Recovery

- Super+Alt+N: start GhostPresence (ghost-shell normal).
- Super+Shift+B or Super+Alt+F: return to the classic Waybar.
- Alt+Shift+W: switch wallpaper (unchanged).
- Super+L: lock (unchanged).

GhostShell supervises Quickshell and restores Waybar if the process exits.
The ISO retains safe-mode/Waybar as its default until a full fresh-install
test is performed. GhostPresence is enabled explicitly on the development
machine. The current interface targets the primary screen; extended monitor
layouts still require testing. Neither bootloader, login screen nor Plymouth
assets are changed.

## Development

Use qmllint on shell.qml and VeilSlider.qml, then use the supervised GhostShell mode switch to test the installed config.
Do not run a separate preview alongside the active Waybar.
The IPC target presence exposes status, preview (temporary pin for visual
inspection, expires after 20 seconds), close and refreshTheme. Run
python scripts/check-presence.py and the source release validation.
Media transport, system tray menus, physical hover and slider interaction
should also be tested with an active user session. Matching Qt/Quickshell
package builds are required for a fully supported runtime.

## Shared desktop tools

The radial launcher has ten distinct actions, including window search and
saving an area screenshot. The control panel also offers microphone mute
and window search. The same helper is used by the fallback Waybar.
Window search selects a mapped window using a validated compositor address.
Screenshot files are written only after a region is selected, with private
permissions, to the configured Pictures/Screenshots directory. Clipboard
cancellation preserves the current clipboard. None of these actions poll
or execute until explicitly selected.

## Memory optimization

The launcher, workspace schematic and control panel are instantiated only
while expanded. The top layer surface is 60 pixels high at idle, expands
to 386 pixels when required, and shrinks after its closing animation.
The screen's 60-pixel exclusive zone stays constant. The ghost logo and
tray icons are decoded at bounded sizes, and local album art is decoded
only on expanded media view, limited to 144 pixels with image caching off.

Development machine measurement (2026-12-05, Ryzen 3 7320U, 1366x768):
fresh idle GhostPresence PSS 154.1 MiB before, 147.6 MiB after; after
opening and closing all three panels, 148.2 MiB. The classic Waybar
fallback was 35.1 MiB. PSS includes proportional shared pages; it is
workload dependent, not a promise of fixed system-wide RAM usage.
The earlier long-running shell measured 197.1 MiB, which is not an
equivalent fresh-start comparison. Qt/Quickshell package matching remains
a separate runtime issue. No user apps or services were disabled.

Use Super+Shift+B for the lower-memory classic shell, Super+Alt+N to
restore GhostPresence. The ISO already includes the ghostos-memory and
zram-generator packages. Existing installations without swap require an
administrator to install/enable compressed swap; it mitigates pressure,
not idle memory usage.
