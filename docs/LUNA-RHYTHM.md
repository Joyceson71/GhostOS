# Luna Control Center — Daily rhythm

Open the Control Center (Super+Alt+C), then **Daily rhythm**. It connects
existing theme, performance, security and recovery tools to three new features.
No assistant process, bootloader change, kernel change or background Python
daemon is needed.

## Daily Bread

A deterministic local-date rotation of 16 KJV passages, with excerpt labels.
The verse appears in the Control Center and on the lock screen. Hyprlock's
existing authentication and password input are unchanged.

```sh
luna-rhythm bread show
luna-rhythm bread references
```

NIV is supported through a user-supplied, locally licensed JSON file. Use
the exact references from `bread references`, mapping each reference to
the corresponding text. For example, a schema placeholder (not scripture):

```json
{"Psalm 46:10": "Replace with your own licensed local NIV text"}
```

Choose **Import local NIV JSON**, then select Local NIV and Apply, or run:

```sh
luna-rhythm bread import-niv /path/to/local-niv.json
luna-rhythm bread translation NIV
```

Missing passages fall back to KJV and the effective translation is
displayed; NIV text is not distributed with Luna OS. The lock screen
wraps and may abbreviate longer text, labeling excerpts.

## Quiet Mode

Prayer, Study and Coding pause Dunst notifications; Off restores the
prior pause level, including an existing personal DND setting. If the
notification level was manually changed while Quiet Mode was active, Off
preserves that manual choice. The journal is session-local, private, and
survives appearance changes within that session. Quiet Mode does not mute
audio, close applications, block websites or suspend security services.
Exit GhostVoid before changing Quiet Mode to avoid conflicting restoration.

```sh
luna-rhythm quiet prayer
luna-rhythm quiet off
```

## Lunar Cycle

Off by default. Enable explicitly from Daily rhythm or:

```sh
luna-rhythm cycle on
luna-rhythm cycle off
```

A user-systemd calendar timer fires at six local-clock boundaries,
with no polling process. It uses the existing transactional theme tool
and does not change the user's choice again during the same time slot.
When focus is active it defers the slot; exiting Quiet Mode requests a
catch-up. Startup runs a one-shot catch-up if enabled.

| Local time | Theme |
| --- | --- |
| 00:00 | Luna Drift |
| 05:00 | Eternal Light |
| 08:00 | Faithful Witness |
| 13:00 | Moonlit Refuge |
| 17:00 | Lesser Light |
| 20:00 | Night of Praise |

## Existing utilities

Appearance includes the theme and wallpaper library; power and performance
include automatic, balanced and lightweight profiles. Security & recovery
opens the existing local read-only security audit, update center, network
monitor and backup/restore tools. Opening settings does not change security
policy, install updates or restore files. Per-user font overrides remain
a future appearance enhancement.

## Tests

```sh
python3 -B scripts/check-luna-rhythm.py
python3 scripts/check-desktop-package.py
python3 -B scripts/check-theme-transaction.py
```

The rhythm fixture uses a temporary config/runtime directory and mock
Dunst, systemd and theme commands. It never switches a real desktop.
