# GhostInitramfs: boot image research

The installed GhostOS profile remains unchanged. The lab produces independent
images in work/initramfs-lab, never in /boot. It requires an installed stock
GhostOS initramfs configuration without custom drop-ins and the running kernel's
module tree. No root permissions, package installs, presets, post hooks, GRUB
changes or reboots are required.

    bash scripts/ghost-initramfs.sh audit
    bash scripts/ghost-initramfs.sh compare

The audit reports kernel, boot artifact sizes, configured preset and supported
compressors. If the installed image is inaccessible, it does not attempt to
elevate privileges. The comparison keeps the existing hook sequence, including
microcode, keyboard, storage, graphics, Plymouth, filesystems and fsck. It
checks required archive paths and compares the full sorted archive inventories.
This checks path inclusion, not binary equivalence or bootability.

## Initial host measurements (2026-12-03)

Prototype comparison on the development laptop, Linux 7.3.6-arch1-2,
mkinitcpio 42.2. A single run per profile, not a controlled boot benchmark.

| Profile | Image bytes | Build elapsed ms | Archive paths | Estimated decompression |
| --- | ---: | ---: | ---: | ---: |
| Stock Zstandard | 50694870 | 7063 | 1642 | 0.055 s |
| Zstandard level 1, two threads | 52426448 | 6964 | 1642 | 0.051 s |
| LZ4 fast | 57953632 | 6988 | 1642 | 0.062 s |

All three contained the same 1642 archive paths. Early uncompressed CPIO was
33.83 MiB in each case. All builds emitted the consolefont warning because no
console font is configured. The installed default image was 50694852 bytes,
but its contents were not directly accessible to the unprivileged user.

Decision: retain stock Zstandard. The experimental images were larger and a
few milliseconds of estimated decompression difference do not establish faster
boot or lower runtime RAM. The comparison records logs, archive listings,
analysis, checksums, source revision/status, and profile hashes for future runs.

## Remaining gates

Test any candidate in a disposable GhostOS VM, with both BIOS and UEFI boot
paths, before changing installed defaults. Keep a tested recovery path.
The current native stock preset contains only a default image; the recovery
image is absent. Designing and validating a separate fallback image is a
future task. Never remove the existing kernel or install an unsigned kernel
to make a test pass.

This lab tests the running upstream kernel, not the experimental GhostKernel.
GhostKernel compilation remains blocked by missing build dependencies, and
QEMU is not installed on the development host.
