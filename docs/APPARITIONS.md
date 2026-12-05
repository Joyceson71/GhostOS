# Demonic Apparitions wallpapers

The desktop library contains exactly ten user-provided 1920x1080 images
in branding/wallpapers/apparitions. Their import manifest records source
and output hashes. The original artwork is preserved; the old themed
and haunted wallpaper sets are no longer shipped. All 16 color palettes
use apparition-01.png as their common default.

Use Alt+Shift+W to rotate the ten images, or ghost-wallpaper menu
for manual selection. A stale selection falls back to apparition-01.png.

The import tool accepts a ZIP or folder containing exactly ten
full-resolution 16:9 images and rejects near-duplicates or low-resolution
exports. It refuses to overwrite the existing collection. Back up the
current pack before replacing it with another authorized export, then
run scripts/sync-profile.py --apply and source validation before committing.

GRUB, Plymouth and SDDM artwork is maintained separately.

## Spectral wallpaper transitions

Alt+Shift+W cycles the wallpaper and the default spectral transition rotates
through four native awww effects: dissolve (slow crossfade), mist (wide
drifting wave), portal (expanding reveal), and shadow (contracting reveal).
The daemon stays running; the first startup image is immediate. Lightweight
mode uses 30 FPS and a 1.15-second duration; other modes use 45 FPS and
approximately 1.65–1.8 seconds. Without awww, the existing static fallback
remains available. No flashing or full-screen overlay is added.

    ghost-wallpaper transition spectral
    ghost-wallpaper transition dissolve
    ghost-wallpaper transition mist
    ghost-wallpaper transition portal
    ghost-wallpaper transition shadow
    ghost-wallpaper transition off

Run ghost-wallpaper transition without arguments to show the chosen mode.
