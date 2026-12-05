# GhostOS Desktop Recovery

GhostOS uses a single transparent Unseen Waybar. GhostPresence is retained
as archived development source and is no longer launched by GhostShell.

## Restore Waybar

    ghost-shell fallback

Super+Shift+B and Super+Alt+N also ensure the same bar is running. Old
mode names are compatibility aliases, not alternative desktop shells.
The supervisor refuses to launch a duplicate Waybar.

## Reload Hyprland

    hyprctl reload

## Desktop diagnostics

    ghost-health

## Desktop logs

    ghost-shell logs

## Emergency terminal

Press Super + Shift + T.

If the graphical session is unavailable,
switch to a virtual console using Ctrl + Alt + F3
and authenticate using your configured credentials.
