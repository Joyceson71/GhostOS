# GhostOS Maintenance Suite

## Updates

    ghost-update status
    ghost-update check
    ghost-update upgrade
    ghost-update history

Review upstream maintenance notices before upgrading.

Never disable package signature verification.

## Backups

    ghost-backup create
    ghost-backup list

Backups contain desktop configurations and package lists.

They are stored under:

    ~/.local/share/ghostos/backups/

These are not complete system or personal-data backups.

## Recovery

    ghost-recovery safe
    ghost-recovery normal
    ghost-recovery list
    ghost-recovery restore BACKUP_NAME
    ghost-recovery reset

## Diagnostics

    ghost-doctor
    ghost-health

## Maintenance

    ghost-maintenance status
    ghost-maintenance clean-cache

## Limitations

GhostOS currently uses upstream package repositories.
Custom package updates require separate distribution.

Configuration backups do not provide atomic system rollback.

## Memory pressure

The ghostos-memory package supplies ZRAM defaults for future images: half RAM, capped at 4096 MiB, LZ4, priority 100. Existing installed systems can use the reviewed config as an administrator override; see UPDATE-REPOSITORY.md. ZRAM consumes physical memory as data is swapped and is not extra physical RAM.

## Desktop package migration recovery

After installing the verified desktop package, use the separate system and user migration plans in DESKTOP-MIGRATION.md. The rollback command restores only the files belonging to that migration, rejects later edits, and preserves backup directories. It does not roll back Pacman transactions, kernels, or the filesystem.
