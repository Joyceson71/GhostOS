# Veil desktop appearance

Design references (visual inspiration only; no external code or art imported):
- https://github.com/Blaze2216/dotfiles — compact workspace island.
- https://github.com/ShihaiKuroiro/Monochrome — restrained black UI.
- https://github.com/mylinuxforwork/dotfiles/wiki/Waybar — modular status bar.

One full-width near-black bar, actual GhostOS image logo without a wordmark,
centered state dots, small functional clock, and icon-only system indicators.
Metrics stay accessible in hover tooltips. The logo is loaded once using
Waybar's native image module. No polling scripts or new background services.
Wallpaper colors tint the selected workspace, lock icon and tooltip border.
Launcher removes decorative prompts, uses a single-column command palette
and follows the current palette. Window geometry is more compact.
All existing wallpapers, keyboard shortcuts and boot assets are preserved.

## Presence and Heartbeat hover menus

Hover over the GhostOS emblem for 180 ms to reveal a horizontal quick
launcher: terminal, file manager, browser, wallpaper random/library,
clipboard history and area screenshot. Leave the group to collapse it.
Left click on the emblem still opens applications; right click opens
GhostControl. Hover over the CPU icon to reveal RAM, disk, power profile
and keep-awake controls on the right. The menus use native Waybar drawers
with 240 ms transitions, no persistent helper process and no automatic
execution of commands. Keep-awake can inhibit automatic idle locking when
enabled. The clock tooltip now includes a monthly calendar; scroll over
the clock to change months.

The main bar also shows a scrollable brightness icon (5% minimum),
scrollable audio with right-click mute, DND notification status (right
click to toggle; left click to recall the last notification), and CPU/RAM
icons that open btop. Media controls appear for MPRIS players: left click
toggles playback, middle goes back and right advances. Microphone capture
and screen sharing indicators appear for active PipeWire streams; they
are informational, not a complete privacy audit. No additional persistent
processes are needed. Notification status polls at 30-second intervals
and refreshes on click. The GhostOS image logo and 36-pixel layout remain.

### Shared tools

The Presence hover drawer also includes a window finder. Right-click the
camera icon to save a region under Pictures/Screenshots; left-click still
copies a region. The microphone icon is a native WirePlumber source status
module; left-click toggles mute and right-click opens input settings.
Microphone scrolling is disabled to avoid accidental gain changes.
These tools are shared with the standalone GhostPresence shell.
