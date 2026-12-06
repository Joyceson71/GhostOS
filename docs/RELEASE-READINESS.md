# GhostOS 0.5.2-alpha release readiness

This is a development candidate, not a stable release. The previously
published 0.5.1-alpha assets must not be relabeled as the current source.

## Development-host audit, 2026-12-06

- Previous source commit 8ea8ade passed GitHub source validation.
- Installed Hyprland reports no configuration errors, and system and user
  managers report no failed units. GhostPresence is the active shell.
- The build host has approximately 211 GiB free but lacks mkarchiso,
  xorriso, QEMU, and the signed local ISO package repository.
- ZRAM is inactive; zram-generator and ghostos-memory are absent from
  the installed development machine. The ISO profile requests both.
- Qt 6.12.1 is installed; Quickshell 0.3.2 reports it was built against
  Qt 6.12.0. This must be resolved with matching package builds.
- Installed GRUB defaults specify an eight-second visible console menu.
  The active configuration is not readable by the desktop user.
  Its theme and boot behavior are not established by a preview.
- No current candidate ISO has been built or tested by this audit.

## Candidate release gates

Run source validation, build-host readiness and the full signed-input
validation. Build the ISO from a clean commit using the existing release
guide. Test live and installed UEFI and BIOS in separate disposable VMs,
and perform physical USB testing with a known recovery medium available.
Do not change boot entries or regenerate the development machine's
custom GRUB configuration as part of the source audit.

In the candidate-bound evidence report, record the existing installer,
authentication, clipboard, package trust, update and recovery gates,
and the following additional checks:

| Gate | Required evidence |
| --- | --- |
| ghostpresence_and_waybar | Start both modes sequentially; one active shell, working menus, shortcuts, crash fallback and no duplicated panels. |
| native_utilities | Launch each of the eight utilities and the performance report; exercise the read-only data providers, search, profile launching and workspace navigation. |
| vault_roundtrip | Disposable test file encrypt/export, identical recovered bytes, wrong-password and corruption rejection, no overwrite. |
| focus_and_snapshot_recovery | Exact notification restoration and desktop visibility; snapshot preview, successful restore and failure recovery using disposable settings. |
| zram_and_performance | Installed swap configuration, observed pressure behavior, idle RAM and boot timing on specified hardware/workload. |
| boot_artwork_and_qt | Actual bootloader, Plymouth and SDDM rendering, recovery access and matching Qt/Quickshell without mismatch warnings. |

| six_theme_profiles | Cycle through all six named profiles; verify matching wallpaper, Waybar, sidebar, dialogs, lock screen and persistence across guest login. |
| native_hover_sidebar | Test actual hover enter/leave, all actions, seven-pixel trigger, no duplicate runtime, fallback and memory usage. |
| ghostcenter_controls | Open each page; verify read-only opening, explicit volume/brightness and power/motion changes on supported guest hardware, missing-provider handling and legacy menu. |
| ghostnetwork_connectivity | Verify connected state, refresh and saved/open/secured Wi-Fi connection on a disposable supported network device. No credentials in evidence; a wired-only VM does not establish Wi-Fi support. |
| ghostupdate_and_battery | Check preview, repository status and history without installing; confirm backup-before-upgrade in a disposable guest. Verify battery health/charge distinctions on supported hardware and absence handling in a desktop guest. |
| themed_maintenance | Inspect GhostUpdate, GhostRestore and GhostShield across theme switches; exercise disposable snapshot integrity and read-only security results, including unavailable providers. |

No synthetic fixture should be used as a runtime attestation.
The update package must also pass exact payload verification, signature
verification and a real installed upgrade on a disposable guest before
public enrollment. Review user-local shadows rather than retiring them
automatically. The update package is intentionally separate from the
signed ISO build repository.

See RELEASING.md, UPDATE-REPOSITORY.md, PERFORMANCE.md, and
GRUB-VISITOR.md for the existing documented maintenance paths.

## Follow-up host preparation

The pinned Calamares recipe was initialized at 167151beb537c06cb75c8dbfd409799ba308bb66
(version 3.4.2-2). Missing installer build dependencies are extra-cmake-modules,
ninja and qt6-tools. The current release secret key was not listed in the
development user's GnuPG keyring; the committed public key matches the expected
fingerprint. The signing scripts now explicitly check key availability, and
the ISO database embeds the required package signatures. Real signing still
requires the authorized signing machine.

The running kernel matches the installed kernel image. The default initramfs
exists, but the fallback image is missing and the preset declares only default.
Restore a fallback through reviewed administrator maintenance before boot
experiments. Neither the current boot files nor package installation state
were modified by this preparation.

## Latest release preparation (2026-12-06)

The earlier audit above is historical. The development host now has the build
tools, QEMU/KVM and OVMF, all three unsigned ISO packages have passed input
consistency checks, and the fallback initramfs is present. BIOS and UEFI
paused VM initialization succeeded, not guest installation. The current
release signing key and signed repository remain unavailable. No fresh ISO
or release runtime report has been generated. The release candidate must
pass every current gate, including the six new desktop-specific gates.
