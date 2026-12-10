# GhostOS update repository: phase 5

Status: development staging only. No public update endpoint is configured,
and no unsigned packages should be installed. Existing GhostOS installations
continue to receive upstream Arch updates.

## Memory policy

The first independently versioned package, ghostos-memory, installs a vendor
drop-in at /usr/lib/systemd/zram-generator.conf.d/50-ghostos.conf and depends
on zram-generator. The default is half the usable RAM (maximum 4096 MiB),
LZ4 compression, and swap priority 100. ZRAM allocates compressed physical
RAM on demand; it does not reserve the full configured capacity at boot.
Administrator drop-ins override these defaults. No swappiness, GPU memory
or system service settings are modified.

Future ISOs require the signed ghostos-memory package in their local build
repository, alongside calamares and ghostctl. See RELEASING.md. Before
publishing an ISO, test ZRAM on installed BIOS and UEFI VMs using zramctl and
swapon --show and record the observed configuration and behavior.

### Existing native installation (manual administrator action)

First review any existing /etc/systemd/zram-generator.conf and drop-ins, and
check swapon --show. Do not replace active custom swap configuration. For a
system without existing ZRAM configuration, from the reviewed checkout:

    sudo pacman -Syu zram-generator
    sudo install -Dm644 pkgbuilds/ghostos-memory/50-ghostos.conf /etc/systemd/zram-generator.conf.d/50-ghostos.conf

Save work and reboot normally, especially if the kernel was upgraded. Then:

    zramctl
    swapon --show
    bash tools/ghost-update status

This manual local override is intentionally distinct from the vendor package
path, so package installation cannot overwrite an administrator's settings.
When migrating to the packaged defaults, review and remove the redundant
administrator override only when safe. Do not swapoff a busy system under
memory pressure.

## Desktop package and migration

The staging pipeline also builds ghostos-desktop 0.4.0-1. It contains
desktop and maintenance tools in /usr/bin and profile templates under
/usr/share/ghostos/desktop-defaults/config. Installation does not modify
/etc/skel, existing user configurations, wallpaper libraries, or legacy
/usr/local/bin files. The package currently targets installed GhostOS,
whose branding and base desktop assets already exist.
The 0.4.0 candidate includes all nine native utility commands, with explicit
GTK, Cairo, GnuPG, network-tool and core diagnostic dependencies. Desktop
launchers supplied by the ISO and existing user launchers remain outside
the update package to avoid file conflicts. The ownership audit covers
the new commands; system migration includes their legacy /usr/local/bin
copies. New user-level overrides, including development symlinks, are
reported but not automatically retired. Review them separately before
enrollment; do not delete personal or modified tools blindly.

Before enrollment, run the read-only migration audit from the source checkout:

    bash tools/ghost-desktop-status

It reports which commands resolve to local overrides rather than /usr/bin
and highlights checkout-specific Hyprland bindings. After installing signed
packages on disposable VMs, verify the packaged commands by absolute path.
Use the explicit migration procedure in DESKTOP-MIGRATION.md after installing
the verified package in a disposable VM. The tool archives unowned legacy
copies, updates only known checkout bindings, and supports checksum-checked
rollback. Existing configuration templates are not overwritten. Until the
migration passes installed-system runtime testing, do not enroll production
systems. Existing ISO overlay paths remain intact
and ghostos-desktop is not yet a required ISO package.

## Prepare an update candidate

From a clean committed checkout on a native Arch build host with base-devel:

    bash scripts/build-update-repo.sh

The script archives the committed recipe, runs makepkg as a regular user and
checks all three archives, dependency metadata, every payload path, mode and exact source bytes. Its output under
work/update-repo is an **unsigned candidate**; it is not a release.

Transfer the candidate to the authorized project signing machine through a
trusted channel. Check out the exact SOURCE-COMMIT and review the package.
The current project release fingerprint is recorded in SIGNING-KEYS.md.
Do not create a new key, export the secret key to CI, or disable signature
verification.

    bash scripts/sign-update-repo.sh /path/to/candidate

This signs all three packages and the database, embeds the package signatures in the
database, creates regular database aliases for static HTTPS hosting, and
checks signatures against the pinned public key. It does not publish.

    python scripts/verify-update-repo.py /path/to/candidate/x86_64

Before enabling a repository on real machines:
- Verify the signed output and package installation/update in disposable VMs.
- Establish a dedicated HTTPS hosting endpoint with atomic publication and
  immutable versioned packages; verify a freshly downloaded repository there.
- Require package **and database** signatures (SigLevel = Required TrustedOnly)
  and trust only the independently verified project key. Do not use TrustAll.
- Add channel enrollment and update/rollback tests; preserve admin configuration.
- Complete end-to-end testing of the explicit ownership migration in DESKTOP-MIGRATION.md.

The memory package changes only ZRAM vendor defaults. The desktop package
ships tools and templates, but does not yet activate them on existing
systems. A signed candidate is not a public repository, and this work
does not yet deliver automatic updates or atomic rollback. GhostUpdate's status command
reports repository configuration but does not assert that it is trustworthy.

## Core package

The update candidate also includes ghostctl 0.6.0-1, built from the same committed checkout and validated against the exact core CLI source. Ghostctl provides read-only boot, memory, storage and package diagnostics independently of the graphical desktop. The update command delegates to the existing confirmed GhostUpdate flow. See CORE.md.

## Local upgrade security preflight

GhostUpdate trust checks configured package-required, trusted-only
signature policy for every enabled repository. The GhostOS channel
additionally requires trusted database signatures. Unknown or partial
explicit overrides are refused. Normal Arch database-optional policy
remains supported; no signature policy is changed. Check updates and
full upgrade refuse unsafe or unavailable policies; upgrade repeats
the check after confirmation and configuration backup. This is a
user-facing preflight, not a privileged enforcement boundary. Pacman
must verify the actual package signatures during the transaction.
It does not prove the trusted keys are legitimate or the channel is
current or correctly hosted.

GhostUpdate integrity runs pacman -Qkk on six core package selections.
It checks file presence and metadata, not a cryptographic content
audit. Missing packages or nonzero checks require review; expected
administrator changes can generate warnings. The signed repository
verifier remains the independent cryptographic staging check.

New upgrades create private logs in the user's GhostOS state updates
subdirectory (0700, logs 0600), use a cooperative directory lock and
check both pacman and logging exit codes. Failed or interrupted updates
need administrator inspection, not blind retry or automatic rollback.
Older history remains visible; older log permissions are not changed.
Backups are configuration and package inventories, not disk snapshots.
The update panel exposes Verify trust and Package audit.

## Proposed channel configuration (preview only)

Once a real, independently reviewed HTTPS repository endpoint exists, render
a proposed repository stanza without changing the machine:

    python3 -B scripts/ghostos-channel-preview.py https://updates.example.invalid/ghostos

The example domain is deliberately nonfunctional. The helper validates literal
HTTPS DNS URLs and requires package and database signatures with TrustedOnly.
It neither contacts a server nor modifies pacman.conf, keyrings or caches.
Native pacman-conf fixtures verify the resulting signature policy and URL
expansion where available. Pacman uses its configured trusted keyring;
TrustedOnly does not itself pin an individual repository signing key. Verify
the exact project signer with the independent signed-repository verifier
before enrollment. Publication, client enrollment and rollback acceptance
remain separate tasks. Do not enable the preview on a production host.
