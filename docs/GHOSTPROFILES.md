# GhostProfiles

Phase 05: editable application groups. Open with Ctrl+Alt+G, GhostCommand,
or ghost-profiles.

Starter profiles:
- Development: terminal, Vim, file manager, Firefox.
- Security lab: terminal, GhostEye and GhostShield. No scans or elevated actions.
- Productivity: file manager and Firefox.
- Diagnostics: Btop, GhostEye and GhostShield.

New, Edit and Remove modify named profiles using a fixed catalog of local
applications. Missing applications are marked and skipped; nothing is
installed automatically. A profile stores application IDs, not shell
commands. Up to 32 profiles can be saved. The file is created only on the
first edit under XDG_CONFIG_HOME/ghostos/rituals.json, normally
~/.config/ghostos/rituals.json. Writes are atomic and mode 0600. Unreadable,
invalid or externally changed profiles are not silently overwritten.

Select a profile, review its launch plan, then confirm the launch.
Only applications marked ready in the confirmation are considered.
The launcher rechecks mapped windows before spawning them; recognized
applications already open on any workspace are skipped. A 20-second
in-process cooldown avoids repeated launches while a window is opening.
Recognition is best effort, based on known application classes and
GhostOS utility titles, not process identity. It cannot guarantee that
every single-instance app or unmapped window is detected. Launch requested
means the command was started, not that a usable window has appeared.

No windows are closed, moved or automatically restored. New windows
follow the compositor/application's ordinary placement behavior. This is
an application group launcher, not a complete session snapshot or layout
restorer. No persistent daemon, polling, project-specific commands or
automated security testing. Launching several apps consumes their normal
RAM and CPU.

Run ghost-profiles --check for provider counts only. Run
python scripts/check-ghost-profiles.py for mocked launch and persistence tests.
