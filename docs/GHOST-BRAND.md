# Luna OS spectral identity

The original ghost emblem replaces the diamond artwork across SDDM, Plymouth,
Calamares, the application SVG and the terminal ASCII fallback. The default
pointer is a matching ghost-shaped Xcursor with a pointed upper-left hotspot
and static 24, 32, 48 and 64 pixel frames. The aliases default, arrow and
top_left_arrow use the same artwork. Other cursor shapes inherit Adwaita
rather than disguising resize, text and link actions as a pointer.

New ISO sessions select the legacy GhostOS cursor identifier before launching Hyprland; the Lua defaults
disable Hyprcursor only when this Xcursor theme is selected. SDDM also selects
GhostOS. Hardware cursor and performance options are not changed. The cursor
theme and logo are ISO branding assets, not a newly installed system package.

## Existing installations

Back up the system branding and user configuration before changing it.
Install the cursor files under ~/.local/share/icons/GhostOS or
/usr/share/icons/GhostOS. For the Luna OS session, review the cursor environment
lines in iso/ghostos/airootfs/usr/local/bin/ghostos-session and merge them into
the installed session wrapper. Merge the conditional cursor configuration in
config/hypr/hyprland.lua without replacing personal keybindings. Log out and in
to apply the compositor theme. Use GHOSTOS_CURSOR_THEME=Adwaita before session
startup to choose the fallback. GTK apps may need their own theme setting.

The SDDM and Calamares logos are normal PNG files. Back up and copy the matching
assets for the installed components. Plymouth's logo is also embedded in the
initramfs; a future successful mkinitcpio rebuild is needed for the new splash
to appear. Do not regenerate the working boot image just to preview a logo.
The GRUB menu layout and kernel, boot entries and boot files are unchanged.

## Regeneration

The authored vector shapes and a standalone Node.js generator are in the
repository. The checked-in raster files do not require Node.js to use.
Run node scripts/generate-ghost-brand.mjs to regenerate the PNG and Xcursor,
then python scripts/generate-boot-art.py and python scripts/sync-profile.py --apply.
The SVG and ASCII mark are hand-authored companion assets.

Run python scripts/check-ghost-brand.py and the full source-only testbench.
Native Hyprland, SDDM and Plymouth rendering and boot tests remain required.

## System-wide branding update

After reviewing the checkout, run `ghost /usr/bin/python -I scripts/install-ghost-brand.py` (or the original sudo command). This installs the fixed branding asset list, SDDM cursor settings and the known session wrapper with a private backup and rollback on handled failures. It does not restart the login manager or alter the existing initramfs. Plymouth changes appear only after a separately validated rebuild.
