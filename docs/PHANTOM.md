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

## Necropolis HUD

Waybar uses a dark plum/black metallic gradient, cut-corner panels, a skull
launcher, Roman-numeral workspaces, a serif clock and blood-violet detail
lines. The lock seal opens Hyprlock (right click opens the power menu).
The layout retains the native tray, CPU, RAM, network, Bluetooth, audio
and battery indicators. The bar uses native modules and only brief hover
transitions; no polling scripts, animated textures or idle render loops
were introduced. Wallpaper-derived colors remain available for the active
workspace outline and tooltip border without replacing the gothic chrome.
Rofi and notifications use sharper matching panels and retain the adaptive
palette. All ten wallpapers and the existing keyboard shortcuts remain intact.
