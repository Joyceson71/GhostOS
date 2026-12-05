# GhostVoid

**Historical feature:** the current Unseen Waybar-only desktop does not
launch GhostPresence. GhostVoid cannot hide Waybar; its existing recovery
command still restores saved notification state. The description below
applies to the previous GhostPresence desktop.

Phase 07: distraction-free focus mode for GhostPresence.

Press Ctrl+Alt+Z to toggle. The right control island has a focus button,
and GhostCommand has explicit GhostVoid focus mode and Exit GhostVoid
actions. Terminal controls:

    ghost-void on
    ghost-void off
    ghost-void toggle
    ghost-void status

GhostVoid closes and hides the launcher, workspace, control and media
panels and releases the reserved top screen space. Desktop applications,
wallpapers and keyboard shortcuts keep working. The focus mode suspends
GhostPresence's optional keep-awake inhibitor while hidden; that preference
returns with the panels. The mode does not disable authentication, idle
locking, network services or running applications.

Dunst's existing notification pause level is saved in a private runtime
file before setting pause level 100. Exiting restores the exact previous
level, including any prior DND setting. Notifications may be queued
or governed by Dunst's notification rules. This does not suppress browser
popups or other independent application notifications.

The runtime marker is session-only, survives shell reloads, and is not a
persistent preference. No new daemon or polling. If notification restoration
fails, the saved state is retained for retry. The panels are restored when
possible even when Dunst is unavailable.

GhostVoid requires the primary GhostPresence shell; it does not hide the
classic Waybar. Emergency shell switching keybindings first request
GhostVoid exit, then continue to the existing recovery command. If the
shell crashes and falls back to Waybar, use ghost-void off (or Ctrl+Alt+Z)
to restore the notification level. Direct shell mode changes outside the
keybindings should be preceded by ghost-void off.

If the primary shell cannot be reached, Super+Shift+B restores the
classic desktop. Use Super+Alt+N to restore GhostPresence.

Run python scripts/check-ghost-void.py for mocked restoration/failure tests.
