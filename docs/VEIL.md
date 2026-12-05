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
