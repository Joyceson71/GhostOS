# GhostBoot recovery preparation

GhostBoot is a read-only readiness audit and an isolated fallback image
development lab. It is not an automatic boot repair tool.

    bash tools/ghostctl recovery audit
    bash tools/ghostctl recovery json
    bash scripts/ghostboot-lab.sh

The audit compares the stock kernel image to the running kernel's packaged
image, reports default and fallback initramfs files, recognizes simple
literal fallback preset declarations without sourcing shell code, and
checks GRUB syntax when the configuration is readable. Custom presets may
be reported as UNKNOWN. Artifact presence, hashes and syntax checks do not
prove bootability.

The lab requires the stock GhostOS mkinitcpio configuration, matching
running/installed kernel images, no custom configuration drop-ins, and
a regular user on an Arch development host. It builds into a unique private
directory under work/ghostboot, skips autodetect for broad hardware support,
uses Zstandard with two threads and disables post hooks. On a successful
build it checks essential paths, kernel release and representative storage
drivers (built-in or included), and records checksums. It never installs
the image or modifies GRUB. An unsuccessful build may leave an incomplete
image in the scratch directory: do not use it.

## Native development findings

- Running kernel 7.3.6-arch1-2 matches the installed stock kernel image.
- The machine boots using UEFI.
- The default initramfs and GRUB configuration exist but are not readable
  to the normal user. No permissions were weakened.
- The fallback initramfs is missing and the stock preset declares only
  the default image.
- The first broad-driver build ended with status 1 because the regular
  user could not read mount.nfs/mount.nfs4. Optional firmware warnings and
  a consolefont warning were also recorded. The resulting scratch image
  is incomplete and must not be used.

## Recovery and deployment gates

Use a disposable installed GhostOS VM to create a privileged fallback
image using the distribution's mkinitcpio preset mechanism. Preserve the
stock default image and kernel, and review disk space and required firmware
first. Test the fallback image's contents, generate and inspect GRUB
configuration, and boot both default and fallback entries before changing
production presets. Verify that future kernel upgrades refresh both images.

A fallback initramfs contains more drivers for the same kernel; it cannot
recover a broken kernel binary. A separate tested kernel or rescue medium
is required for kernel rollback. Keep offline backups and a trusted rescue
USB. Do not replace boot files with an untested image or run repair against
a mounted root filesystem.

Runtime testing is pending: QEMU and the current ISO are absent from the
development host. Signing and native package deployment remain pending.

## Fastboot

New installations and Obsidian migrations use a visible three-second GRUB countdown. For an existing stock installation, review and run `ghost /usr/bin/python -I scripts/ghost-fastboot.py`. The helper backs up the GRUB defaults and generated configuration, edits only the two timeout assignments in the recognized generated 00_header menu block, without running grub-mkconfig. It checks the original and candidate syntax and requires all other configuration bytes, including recovery and memory-test entries, to remain unchanged before replacement. It refuses unexpected settings and restores the prior files on handled failure. No kernel or service changes. The backup is not power-loss atomic. Keep rescue media available. After reboot, compare `systemd-analyze time` with the previous boot.
