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

## Stabilization audit — 2026-12-08

The installed development machine is not a clean candidate installation.
ZRAM is now active (3612 MiB capacity, zero used at sampling), the fallback
initramfs exists, and no failed system or user units were reported.
Usable RAM was 7224.8 MiB, with 2830.1 MiB used and 4394.7 MiB available
while Firefox and development tools were running. CPU utilization was
7.6% over one second; the supported GPU reported 0% instantaneously.
Memory PSI avg10 was zero. Boot was 23.408 seconds, comprising 3.442s
firmware, 11.182s loader, 6.110s kernel and 2.674s userspace.
The installed GRUB defaults still request an eight-second menu.

Panel status polling was reduced (CPU 15s, memory/network/backlight 30s,
notification status 60s); these are configuration-level reductions,
not measured CPU/power savings. Existing notification controls remain
available. Fixed motion modes now persist consistent effective state and
stop the obsolete adaptive timer. The terminal launcher uses the same
instance group as the keyboard shortcut. No privileged settings,
boot files, kernel parameters or essential services changed.

The current build-host check confirms required build binaries are present,
but the local database and all three ISO package signatures are missing.
The authorized release secret key was not listed. Do not weaken package
verification, mint a substitute identity or publish unsigned artifacts.
No new ISO is available. Periodic SSD trim is disabled on this host;
review and enable fstrim.timer through authorized administrator maintenance
after checking filesystem/device suitability.

### Additional candidate-bound acceptance gates

| Gate | Required runtime evidence |
| --- | --- |
| window_management | Real keyboard maximize/minimize/restore, Alt+Tab hold/release/reverse/cancel, Win+Tab and panel window switcher; single and multiple monitor behavior. |
| developer_workflow | Project picker discovery, launch in editor/terminal/files, shortcut reference and missing-provider behavior. |
| luna_local_memory | Local model streaming, opt-in persistence, resume/delete, private permissions, unavailable-model and cancellation behavior. |
| luna_action_permissions | Preview and decline/approve flows in CLI and GUI, backup verification, sandbox isolation and failure/timeout handling. |
| luna_workspace_and_startup | Nine pages, fresh login startup, on-demand backend, shutdown ownership, notifications and no unwanted model preload. |
| optional_developer_integrations | Missing dependencies degrade safely; on a supported test setup exercise offline voice playback and editor color/icon synchronization. |

These gates are required in addition to the existing candidate-bound
installer, authentication, update, recovery, artwork and hardware checks.
Source fixtures and development-host observations cannot substitute for
fresh ISO installation evidence. Keep the version alpha until the signed
candidate passes the complete gate inventory.

### Additional stabilization acceptance requirements

- animated_cursor_roles: verify the installed ghost-only pointer and specialized
  text, wait, link, drag and resize cursors in native Wayland and XWayland
  applications, stable click hotspots, and a fresh login.
- installed_storage_maintenance: verify periodic SSD discard on a supported
  test filesystem/device, no failed maintenance units, and healthy storage
  after an installed-system restart. A device without discard support must
  remain usable without claiming discard was exercised.

The current build host's three unsigned package files passed the source
consistency check. The required release key is unavailable, and signed
database/package inputs and a fresh candidate are absent. This is not
runtime acceptance evidence and must not be copied into a passing report.

## Release candidate preparation (2026-12-09)

Source commit c8392d9 passed source CI. The development machine has
203 GiB free at audit, native Arch build tools, KVM access and OVMF
files. All three unsigned ISO inputs match the existing consistency
checks. All 246 non-local requested package names in that source
profile were present in the host's cached core/extra metadata. This
does not establish current mirror availability or a complete transaction.

The Calamares package build metadata lists Qt 6.12.1-1, kcoreaddons
6.32.0-1 and kpmcore 26.08.3-1, which match the cached repository
versions at audit. These version matches are not proof of ABI
compatibility or a functioning installer. Quickshell and fresh
guest runtime remain to be exercised.

The candidate adds explicit Bubblewrap, eSpeak NG and libpulse
dependencies to the ISO profile so the sandbox and basic local speech
tools are provisioned without depending on incidental transitive
packages. Ollama, model weights and neural speech environments remain
optional, explicitly provisioned; no model preload or download at boot.
The separately distributed desktop update package retains its optional
provider policy. No existing installed package or keyring was changed.

### New required candidate-bound gates

| Gate | Required evidence |
| --- | --- |
| luna_memory_upgrade_and_learning | Disposable older memory migration, backup/restore, explicit learning revisions/removal and scope isolation. |
| luna_reviewed_agent_recovery | Exact multi-file approval, separate isolated test, partial failure recovery and no unapproved action. |
| luna_browser_review | Actual temporary add-on in disposable Firefox profile, selected content, find/scroll, navigation confirmation, stale and private input rejection. No persistent signing claim. |
| luna_voice_handoff | Supported real microphone and playback, wake-to-UI handoff, review before Send, cancellation/focus loss/idle timeout. |
| luna_reminders_and_health | Actual test notification, locked-session deferral, completed-task suppression, opt-in health alerts and cooldown. |
| luna_dashboard_idle_backend | Nine pages, fresh readings, focused refresh, preserved details/draft and no unintended inference. |

The authorized release secret key is unavailable on this host, the
three package signatures and signed repository database are missing,
and no new ISO exists. The release stays 0.5.2-alpha. Do not stage,
publish, tag, or claim guest acceptance until the existing signing,
build and candidate-bound test procedures are completed. The Acer
CPU frequency restriction and physical microphone fault are separate
development-host limitations, not proof of a general GhostOS defect.

After the three explicit Luna provider additions, the profile requests
252 packages (249 external and three local). Pacman print-only resolution
using an empty temporary installed-package database and the host's cached
core/extra metadata completed successfully with 944 external packages
in the proposed transaction. The targets included the declared
dependencies of the three local package artifacts. This was not a
transaction containing the signed local packages; it did not download,
verify or install packages, and does not establish current mirror or
runtime compatibility. The signed-input gate remains mandatory.

### Resolver security regression

The candidate now defaults to global LLMNR=no, retaining existing
mDNS and ordinary DNS. Include effective resolver property, port 5355,
DNS, DHCP and supported mDNS observations in the existing network
acceptance gate on both live and installed guests. Source-only tests
and the currently installed development system do not attest to the
new default.

### Kernel and service hardening acceptance

The kernel_and_service_hardening gate requires the candidate to boot
with the effective seven sysctl baseline values, protected local
runtime directories and restrictive Luna service settings. Verify
actual process NoNewPrivs, umask and supported seccomp controls;
exercise local inference, microphone handoff, notifications, the
approved test sandbox and desktop actions. Verify later administrator
overrides and confirm that ordinary DNS, developer namespaces and
debugging remain available. Do not claim a full security sandbox
or use source checks as evidence of runtime enforcement.

### Security candidate firewall gate

Fresh installed guests must pass installed_firewall_policy: confirm
the dedicated firewall service and rules, actual IPv4/IPv6 DHCP and
DNS, outbound traffic, established replies, permitted discovery and
ICMP, blocked unsolicited TCP/UDP, reload and stop preserving unrelated
tables, and administrator override. The live installer does not enable
the firewall. Namespace rule loading is source-stage evidence only.
No fresh ISO or signed repository may be claimed until the authorized
signer and all candidate-bound guest checks are available.

The development host passed the two-namespace veth test for unsolicited
IPv4/IPv6 TCP and UDP denial and outbound TCP echo replies. Rule
reload and removal preserved an unrelated test table. No running host
firewall was changed. DHCP/DNS, mDNS, PMTU and full installed-guest
verification remain required. The security suite includes 12 groups
and the new installed firewall gate is mandatory for release evidence.

### Web developer toolkit dependency blocker (2026-12-09)

Public npm advisory lookup returned 37 affected package entries,
including one critical and twenty high. The optional pinned toolkit's
new-install path now blocks high/critical findings or failed advisory
lookups. The offline CI suite tests these decisions without querying
the registry. This does not remediate the dependency tree. Fresh
toolkit setup remains blocked; review and test a compatible
replacement lockfile and repeat the online audit before accepting
the developer integration gate. Existing installs were not changed.
The ISO signer and signed input checks remain blocked separately.

### Optional toolkit remediation (2026-12-10)

Registry audit of Vercel 68.9.0 (retained and fresh lock) reported
37 affected package entries, 1 critical and 20 high. The suggested
65.2.0 reported 36, 1 critical and 21 high. Neither was accepted.
Toolkit 1.1.0 with Vercel temporarily withheld resolved 227 entries
and reported zero findings (SHA-256
e9525d508328cbb3e16112f90fd9ea6b12550134ab4fb74efc3636b382ad1c4a).
The remaining ten direct versions are unchanged. The shared toolkit
does not install Vercel until a safe compatible candidate is verified.
Prior installations remain unchanged. This is not OS-wide remediation.
