# Phantom Experience

A native, lightweight spectral desktop: window pop-in and fading, short
workspace slide/fade, launcher layer transitions, violet default Obsidian
palette, two-column Phantom launcher, static violet glow and hover transitions
in Waybar, and violet GhostOS-Phantom Xcursor artwork (24/32/48/64 px).
The ten Demonic Apparitions images and Alt+Shift+W remain unchanged.
Wallpaper-derived palettes still work; other named color themes remain available.

Motion is enabled by default in balanced mode, disabled in lightweight mode
unless explicitly requested. No blur, shadows, or continuous border loops.

    ghost-control motion on
    ghost-control motion off
    ghost-control motion auto

Super+L opens the native Hyprlock screen. It has a dark violet authentication
panel, apparition artwork, clock, date, and fade-in/out animation. It uses the
system PAM authentication unchanged. No looping animation or custom
authentication code is used. Test lock/unlock manually while at the machine.

The desktop cursor has a separate theme; GRUB, Plymouth and SDDM retain their
existing assets. Runtime wallpaper switching continues to use the spectral cycle.
