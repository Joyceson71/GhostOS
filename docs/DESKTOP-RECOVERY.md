# GhostOS Desktop Recovery

GhostOS Alpha starts with Waybar safe mode enabled.

## Enable experimental GhostShell

Run:

    ghost-shell normal

Log out and log back in.

## Restore Waybar safe mode

Run:

    ghost-shell safe

Log out and log back in.

## Start emergency Waybar

    ghost-shell fallback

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
