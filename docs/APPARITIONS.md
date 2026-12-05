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
