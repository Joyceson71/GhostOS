# GhostTrace

Phase 06: session workspace timeline. Press Ctrl+Alt+J, search GhostTrace
in GhostCommand, or run ghost-trace. In GhostPresence, hover over the
workspace island and click the history icon. The existing recent workspace
dots are now clickable when the workspace still exists.

The existing compositor workspace-change signal records up to 40 visits
(newest first, including repeated visits separated by other workspaces).
Consecutive repeats are ignored. Only positive numbered workspace IDs
and local timestamps are retained. Special workspaces are excluded.
The timeline lives in GhostPresence memory and resets on shell reload or
restart. It is not stored on disk or transmitted externally. Clear history
requires confirmation and starts a new timeline with the current workspace.

The on-demand GTK viewer shows recent visits and current mapped applications
by application class, not historical window titles. Select a workspace
and choose Go to workspace, or select a currently open app and choose
Focus selected app. Closed workspaces are marked and cannot be restored.
Workspace IDs may be reused by the compositor; the viewer is not a saved
layout or application session. Navigation revalidates the live target.
The view is a manual-refresh snapshot. The classic Waybar fallback shows
current workspaces only, explicitly marked as live rather than historical.
No additional daemon, persistent tracking, screenshots or polling.

Use ghost-trace --check for counts only and python scripts/check-ghost-trace.py
for offline tests.
