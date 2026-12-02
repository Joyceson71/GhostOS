# GhostOS

An experimental Arch-based x86_64 Linux distribution with Hyprland and the
Obsidian desktop. This is an **alpha development project**, not a production
or security-hardened distribution. Test only in disposable virtual machines.

## Source layout

- `config/`: desktop defaults
- `branding/`: visual assets and themes
- `installer/`: Calamares configuration
- `tools/`: system utilities
- `iso/ghostos/`: Archiso profile and synchronized overlay
- `pkgbuilds/`: custom package recipes, with the Calamares recipe pinned
- `scripts/`: maintained build, verification and release utilities

The source directories above own their respective generated overlay paths.
Do not edit generated copies independently.

## Developer checks

```bash
python scripts/sync-profile.py --apply
bash scripts/validate-release.sh --source-only
```

Source checks do not need the project's private signing key, a built ISO or a
local package repository. Full validation additionally requires the signed
custom packages and database. Install Python, PyYAML, Pillow, Lua, jq, GRUB,
and Git before running the source suite.

## Build and test

Use a native x86_64 Arch-compatible build host. Prepare the pinned custom
packages and project trust configuration following [the release guide](docs/RELEASING.md).
After committing reviewed source changes:

```bash
./scripts/build-iso.sh
./scripts/test-iso.sh uefi
./scripts/test-iso.sh bios
```

Archiso compilation requires local administrator authorization. The two firmware
modes use different disposable virtual disk files. Installed boot tests are
`installed-uefi` and `installed-bios`. No physical disk is passed to QEMU by
these scripts.

## Current limitations

Installation, installed boot, encryption and hardware compatibility remain
release gates. The alpha installer only supports plain ext4; LUKS, LVM and
manual partitioning are disabled. The build records exact installed package
versions but still uses rolling repositories. Package and ISO signing use the
project key, and a fresh build must be tested before release.

See [release gates](docs/RELEASE-CHECKLIST.md), [release process](docs/RELEASING.md)
and [signing keys](docs/SIGNING-KEYS.md). Licensing of bundled and original
components must be reviewed before wider redistribution.
