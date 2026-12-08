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

## Automatic login fallback

Fresh ISO sessions use ghost-session-guard to validate the selected Hyprland
configuration with the compositor's own verifier before launch. A missing
or invalid configuration, or a verifier timeout, selects a minimal temporary
Lua configuration in the private runtime directory, after validating that
configuration too. No user config files are replaced, no snapshots are
restored automatically, and no automatic retries are attempted. Recovery
offers a Kitty terminal (Super+Enter) and logout (Super+Shift+E). Use
Ctrl+Alt+F3 if both configurations fail. The fallback does not restore full
desktop features. The verifier executes user Lua as the normal user; this
is not a sandbox for untrusted configurations.

Run `ghost-session-guard --check` to test the selection without starting a
second compositor. An existing installed session wrapper must be updated by
an authorized administrator before automatic login fallback is active there.
Do not run --session from inside a running graphical session.
