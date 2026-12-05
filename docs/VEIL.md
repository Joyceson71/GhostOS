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

## Quick tools

Click the three-dot control beside the clock to expand the native Waybar
drawer. It contains wallpaper random/library, clipboard history, area
screenshot to clipboard, root disk status, power profile and keep-awake
controls. Click the three dots again to collapse. Keep-awake is off at
startup and can inhibit automatic idle locking while enabled.

The main bar also shows a scrollable brightness icon (5% minimum),
scrollable audio with right-click mute, DND notification status (right
click to toggle; left click to recall the last notification), and CPU/RAM
icons that open btop. Media controls appear for MPRIS players: left click
toggles playback, middle goes back and right advances. Microphone capture
and screen sharing indicators appear for active PipeWire streams; they
are informational, not a complete privacy audit. No additional persistent
processes are needed. Notification status polls at 30-second intervals
and refreshes on click. The GhostOS image logo and 36-pixel layout remain.
