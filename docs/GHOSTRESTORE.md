# GhostRestore

Phase 08: private, verified desktop configuration snapshots. Open with
Ctrl+Alt+K, search GhostRestore in GhostCommand, or run ghost-restore.
The existing ghost-backup utility remains available for broader archives.

Create a named snapshot, select it, preview the Create / Replace /
Unchanged plan, then explicitly confirm restoration. Current settings
are automatically snapshotted before any changed file is written.
By default, files absent from a snapshot are not deleted. Newly created files can
therefore remain when applying an earlier snapshot. Normal write failures
attempt to roll back already touched files, with the pre-restore snapshot
retained for manual recovery. This is not a power-loss-atomic transaction.
Close configuration editors and avoid changing themes during restoration.

Snapshots contain only a fixed allowlist of GhostOS desktop files:
Hyprland, Hyprlock, GhostPresence, Waybar, Rofi, Kitty, Dunst, Fastfetch
and selected GhostOS preferences/profiles. No home-directory traversal,
personal documents, vault, packages, system services, boot files, cached
runtime state or emergency shell selectors. Symlinks and unsafe file modes
are refused. Each file is limited to 2 MiB.

Storage: XDG_DATA_HOME/ghostos/restore (normally
~/.local/share/ghostos/restore). Snapshots use private directories and
mode-0600 payloads with SHA-256 manifests recording size and original mode.
Hashes detect accidental corruption, not malicious rewriting of both
payload and manifest. Snapshots are plaintext, not encrypted. Original
permissions are retained on restore. No automatic pruning or background
service. A manual snapshot is recommended before theme or system changes;
only pre-restore snapshots are automatic.

Restore does not request a compositor reload or reboot. Some running apps
(including Quickshell) may watch configuration files and reload themselves.
Review compatibility with your installed version before restoring older
snapshots. This is not a full system rollback, package downgrade or boot
recovery tool.

CLI:

    ghost-restore create "Before theme change"
    ghost-restore list
    ghost-restore verify SNAPSHOT_ID
    ghost-restore preview SNAPSHOT_ID
    ghost-restore restore SNAPSHOT_ID --yes

Run python scripts/check-ghost-restore.py for disposable fixture tests.

## Explicit exact rollback

Version-2 snapshots record which allowlisted paths were absent when captured.
The default GUI and CLI restore remain additive. To fully undo a previous
restore, preview the automatically created pre-restore snapshot in exact mode:

    ghost-restore preview BACKUP_ID --exact
    ghost-restore restore BACKUP_ID --exact --yes

Review every Remove entry: exact mode deletes only allowlisted paths explicitly
recorded absent. Paths outside the recorded scope remain untouched. An automatic
pre-change snapshot is retained so this operation can itself be undone.
Version-1 snapshots remain readable and restorable in normal mode but refuse
exact mode because absence was not recorded. No automatic desktop reload.
