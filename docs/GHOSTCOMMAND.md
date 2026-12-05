# GhostCommand

Phase 03: universal keyboard-first local command palette.

Press Super+Shift+D, click the GhostPresence emblem, select its app-grid
action, click the classic Waybar emblem, or run ghost-command.
Super+D still opens the original Rofi application launcher, and Super+Space
still toggles floating windows. Right-clicking the emblem still opens
GhostControl.

Type words to find matching apps, open windows, settings and GhostOS
utilities. Use Up/Down and Enter, or double-click a result. Escape closes.
Optional prefixes narrow the results:

- app: Firefox — installed visible desktop applications (Gio desktop entries)
- win: Firefox — mapped windows from the local Hyprland client list
- set: audio — desktop settings
- cmd: shield — predefined GhostOS actions
- file: report — name-only search of configured Desktop, Documents,
  Downloads, Pictures, Music and Videos folders inside the home directory

File searches require at least two characters, run in a cancellable worker,
and have a 0.85-second/12,000-entry budget with at most 60 results. Results
may be incomplete. Hidden entries, symlinks, common build directories,
executable files and desktop launchers are excluded. No file contents are
read. No persistent index, query history, usage tracking or external requests.
The application/window catalog is refreshed on launch. The search field never
executes arbitrary shell text: application launching uses Gio, window
focusing uses validated addresses, and built-in commands use fixed argv.
The tool is an on-demand GTK3 application; no new background service.

Use ghost-command --check for provider counts only, and
python scripts/check-ghost-palette-search.py for offline fixtures.
