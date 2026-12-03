# Safe desktop ownership migration

Status: fixture-tested, not validated on a signed installed VM. Do not migrate
a production installation until the signing, publication and VM gates pass.

## Preconditions

Install the independently verified signed ghostos-desktop 0.2.0-1 or newer
package using Pacman with signature checking enabled. The package must own
all replacement commands in /usr/bin. The migration does not establish
signature trust itself, install packages, or change the bootloader.

Run the read-only diagnostics and review both plans. Close unnecessary
desktop applications before applying. Save work. Do not run a mutable
development checkout with root privileges.

## Administrator stage (packaged command only)

    /usr/bin/ghost-desktop-status
    sudo /usr/bin/ghost-desktop-migrate system plan
    sudo /usr/bin/ghost-desktop-migrate system apply

Only explicit GhostOS command names in /usr/local/bin are considered.
Package-owned legacy files, symlinks, special files, hard links and unsafe
ownership or permissions stop the plan. The user must review custom versions
before applying. The tool stores original bytes, permissions, group, SHA-256
and expected post-migration state in a private directory under
/var/lib/ghostos/desktop-migrations. No package-owned files are removed.

## User stage (no sudo)

    /usr/bin/ghost-desktop-migrate user plan
    /usr/bin/ghost-desktop-migrate user apply

The user stage requires retirement of the legacy system commands first.
It replaces only the exact development-checkout Hyprland bindings previously
written by GhostOS, syntax-checks the result with luac, and archives the two
known user-local GhostFetch/cache overrides. Other personal settings,
wallpaper files and unrelated commands are unchanged. Unknown custom paths
and bindings are not rewritten. The tool supports a configuration directory
inside the user's home. After applying, log out and log back in; review
command resolution and inspect compositor errors. Existing configuration
templates remain user-owned; merging future template changes is a separate
operation.

## Recovery

Each stage prints a migration backup name and retains its private backup.
List and roll back the user stage before the system stage:

    /usr/bin/ghost-desktop-migrate user list
    /usr/bin/ghost-desktop-migrate user rollback MIGRATION_NAME
    sudo /usr/bin/ghost-desktop-migrate system list
    sudo /usr/bin/ghost-desktop-migrate system rollback MIGRATION_NAME

Use the actual migration name printed by list. User backups are located at
~/.local/state/ghostos/desktop-migrations. Recovery checks each original
backup checksum and mode/group and refuses to overwrite later modifications.
A prepared journal also permits recovery from an interrupted apply, provided
each current file still matches its recorded pre- or post-migration state.
Apply/rollback use an exclusive lock. The process restores changes on handled
write failures; it is not a power-loss-safe filesystem transaction. Keep
backups and review conflicts manually rather than forcing rollback.

This is command/configuration migration recovery, not complete OS rollback.
It does not restore packages, kernel files, partitions, applications or
personal data. Full system snapshots remain future work.

## Runtime validation before production enrollment

In an installed disposable GhostOS VM, verify legacy ownership and an
independently authenticated signed package, apply the administrator and user
plans, log out/in, verify command resolution and exercise wallpaper changes,
themes, terminal images and maintenance tools. Roll back both stages and
verify the original files and configurations. Repeat with deliberate conflicts,
interrupted migration and package upgrades. Record the evidence against the
exact signed candidate. The source fixtures do not substitute for these tests.
