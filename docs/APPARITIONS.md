# Demonic Apparitions wallpapers

The desktop library contains exactly ten user-provided 1920x1080 images
in branding/wallpapers/apparitions. Their import manifest records source
and output hashes. The original artwork is preserved; the old themed
and haunted wallpaper sets are no longer shipped. All 16 color palettes
use apparition-03.png as their common default.

Use Alt+Shift+W to rotate the ten images, or ghost-wallpaper menu
for manual selection. A stale selection falls back to apparition-03.png.

The import tool accepts a ZIP or folder containing exactly ten
full-resolution 16:9 images and rejects near-duplicates or low-resolution
exports. It refuses to overwrite the existing collection. Back up the
current pack before replacing it with another authorized export, then
run scripts/sync-profile.py --apply and source validation before committing.

GRUB, Plymouth and SDDM artwork is maintained separately.

## Spectral wallpaper transitions

The six current Luna OS themes retain their original static wallpaper artwork.
Theme switching dispatches the wallpaper reveal after the theme files are
committed, before refreshing the other desktop components. Spectral mode
rotates through five awww transitions: dissolve (crossfade), mist (wave),
portal (expanding reveal), shadow (contracting reveal), and Eclipse (diagonal
wipe). The first image is immediate; the existing daemon is reused and
identical images are not reanimated. The spectral cursor is per Wayland display.

Balanced mode uses 45 FPS and approximately 1.45–1.8 seconds. In lightweight
mode, motion auto disables the reveal; explicit motion on uses 30 FPS and
1.15 seconds. Motion off or wallpaper effect off always switches instantly.
Without awww, the static fallback remains available. No full-screen overlay or
permanent animation loop is used.

    ghost-wallpaper transition spectral
    ghost-wallpaper transition eclipse
    ghost-wallpaper transition dissolve
    ghost-wallpaper transition mist
    ghost-wallpaper transition portal
    ghost-wallpaper transition shadow
    ghost-wallpaper transition off

Quickshell animates its shared accent over 440 ms in balanced mode (scaled by
the existing motion policy in lightweight mode); it watches the published
appearance file and retains the IPC refresh fallback. Rust declares bounded
GTK color transitions; classic Waybar still refreshes through its existing
reload mechanism. Native toolkit behavior determines the final appearance.

The real nested Wayland test on 2026-12-22 verified theme transactions,
the Eclipse/wave renderer dispatch, original wallpaper paths, and motion
policy changes. Renderer fixtures verified suppression and spectral ordering.
Rust tests/build and the desktop settings fixtures passed. No frame-by-frame
visual timing measurement of the Quickshell or Rust accent change was made.
