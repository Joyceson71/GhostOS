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

## Adaptive performance

Run `ghost-hardware` for a read-only CPU, RAM, GPU-driver and power report. `ghost-control performance auto` opts in to adaptive desktop motion: balanced when plugged in with sufficient RAM and a detected hardware driver, lightweight on battery, below 6 GiB usable RAM, or with only virtual/basic graphics. A transient user systemd timer checks every 60 seconds and reloads Hyprland only when the effective profile changes. Explicit balanced/lightweight selections stop the timer. No driver, CPU governor, kernel, swap or system power profile is changed. A single active Hyprland session per user is supported.

## Core diagnostics

Use ghostctl boot, memory, storage, packages, or doctor. These do not change the kernel, bootloader, mounts, swap or services. See CORE.md.

## Local diagnostic reports

Run `ghost-report --json` for a read-only current-boot diagnostic summary, or
`ghost-report` to save a new private JSON report under
`~/.local/state/ghostos/reports/` (or XDG_STATE_HOME). Each report has a
unique name and owner-only permissions. The tool does not run as root,
upload reports, restart services, or collect crash dump contents. It replaces
the old unbounded raw-log report. Counts reflect only readable current-boot
journal entries, capped at 200 per query; errors are grouped into coarse
categories, not incident counts. Review before sharing. Use the journal
locally for detailed investigation, not the summary alone.

The first observed post-fastboot hardware boot was 17.972 seconds, versus
23.408 seconds before the timeout change. This is one observed reboot,
not an average or fresh-ISO installation attestation.
