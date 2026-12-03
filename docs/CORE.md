# GhostOS core management

GhostOS currently uses the upstream Arch Linux kernel, systemd, Pacman and
ext4. This phase adds a desktop-independent core management CLI, not a
custom kernel or a replacement package manager.

## Read-only diagnostics

    ghostctl info
    ghostctl boot
    ghostctl memory
    ghostctl storage
    ghostctl packages
    ghostctl doctor

From a development checkout, use bash tools/ghostctl before the signed
package is installed. The commands report system state without running
sudo, changing service enablement, activating swap or issuing TRIM.

## Native baseline (2026-12-03)

On the current development laptop, systemd-analyze reported:

- Firmware: 3.379 s
- Loader: 4.614 s
- Kernel: 6.077 s
- Userspace: 2.760 s
- Total: 16.831 s
- Graphical target: 2.740 s in userspace
- Failed system units: 0

NetworkManager was the longest individual listed service at 1.025 s.
Individual service durations overlap and are not additive. The graphical
target is not proof that the user desktop has finished rendering. Guest
integration services were inactive because their hardware conditions did
not match. Disabling those services would not meaningfully accelerate
this boot and might break VM compatibility.

The root filesystem is ext4 on NVMe; discard capability is reported by
lsblk, but fstrim.timer is disabled. Review the filesystem and storage
stack before optionally enabling periodic discard as an administrator.
Swap is absent, so activate and test the existing ZRAM policy separately.

## Core package and updates

ghostctl 0.6.0-1 is included in the staged update repository alongside
ghostos-memory and ghostos-desktop. Its update command delegates to
GhostUpdate's confirmed full-upgrade workflow. It does not refresh the
package database or perform partial upgrades on its own.

Signing, installed VM verification and repository publication must happen
before replacing the native installed 0.1.0-1 package. Source tests are
not proof of kernel, filesystem or bootloader compatibility.

## Future core work

Prioritize signed package distribution and recovery on the supported
ext4 installation. Full snapshots require a deliberate storage design
and migration/testing strategy, not a filesystem conversion on a live
laptop. Keep upstream kernel security updates. A custom kernel should
begin as a separate experimental project with its own reproducible build
and disposable VM tests.

## Experimental kernel

See [GHOSTKERNEL.md](GHOSTKERNEL.md) for the pinned experimental kernel profile, build-host checks and required VM validation. The production ISO still uses upstream linux.

## Filesystem diagnostics

Use ghostctl fs health, json, inventory and verify. See [GHOSTFS.md](GHOSTFS.md) for safe usage and recovery limitations.

## Security

See [GHOSTSECURITY.md](GHOSTSECURITY.md). Use ghostctl security audit, json or packages for non-mutating diagnostics.

## Boot recovery

Use ghostctl recovery audit or json. See [GHOSTBOOT.md](GHOSTBOOT.md) for recovery image testing and limitations.

## Ghost privilege command

Use `ghost pacman -Syu` exactly as `sudo pacman -Syu`. The ordinary executable delegates to /usr/bin/sudo with unchanged arguments. Authentication, sudoers and logs remain unchanged. Do not rename or remove sudo.
