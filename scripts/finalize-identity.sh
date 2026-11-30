#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VERSION="0.5.0-alpha"
CODENAME="Obsidian"

KEY="EC8BD28334A48E3115C43FF2925C7CC07B4B013E"

PROFILE="$ROOT/iso/ghostos"
AIROOT="$PROFILE/airootfs"
KEYRING="$AIROOT/usr/share/pacman/keyrings"

BACKUP="$HOME/.ghostos-backups/identity-$(date +%s)"

echo "===================================="
echo " GhostOS Obsidian Identity Migration"
echo "===================================="

# 1. CHECK SIGNING KEY

test -s keys/ghostos-release-v2.asc

ACTUAL_KEY=$(gpg --show-keys --with-colons \
    keys/ghostos-release-v2.asc |
    awk -F: '$1=="fpr" && !seen++ {print $10}')

if [[ "$ACTUAL_KEY" != "$KEY" ]]; then
    echo "[ERROR] Public key fingerprint mismatch"
    exit 1
fi

# 2. VERIFY ROTATED REPOSITORY

verify_signature() {
    gpg --status-fd 1 --verify "$1" "$2" |
        awk -v key="$KEY" '
            $2=="VALIDSIG" &&
            ($3==key || $NF==key) {valid=1}
            END {exit !valid}
        '
}

REPO="$ROOT/repo/x86_64"

verify_signature \
    "$REPO/ghostos.db.tar.gz.sig" \
    "$REPO/ghostos.db.tar.gz"

shopt -s nullglob

packages=("$REPO"/*.pkg.tar.zst)

(( ${#packages[@]} > 0 ))

for pkg in "${packages[@]}"; do
    verify_signature "$pkg.sig" "$pkg"
done

echo "[OK] Repository signatures verified"

# 3. BACKUP

mkdir -p "$BACKUP"

cp -a config scripts iso "$BACKUP/"

echo "[OK] Backup: $BACKUP"

# 4. GHOSTKEYRING

mkdir -p "$KEYRING"

gpg --dearmor --yes \
    --output "$KEYRING/ghostos.gpg" \
    keys/ghostos-release-v2.asc

printf '%s:4:\n' "$KEY" \
    > "$KEYRING/ghostos-trusted"

touch "$KEYRING/ghostos-revoked"

chmod 644 "$KEYRING"/ghostos*

echo "[OK] GhostKeyring created"

# 5. LIVE KEYRING INITIALIZATION

SYSTEMD="$AIROOT/etc/systemd/system"

mkdir -p \
    "$SYSTEMD/pacman-init.service.d"

cat > "$SYSTEMD/pacman-init.service.d/ghostos.conf" <<'EOF'
[Service]
ExecStartPost=/usr/bin/pacman-key --populate ghostos
EOF

# 6. SYSTEM IDENTITY

mkdir -p "$AIROOT/etc"
mkdir -p "$AIROOT/usr/lib"

rm -f "$AIROOT/etc/os-release"
rm -f "$AIROOT/usr/lib/os-release"

cat > "$AIROOT/usr/lib/os-release" <<EOF
NAME="GhostOS"
PRETTY_NAME="GhostOS $VERSION $CODENAME"
ID=ghostos
ID_LIKE=arch
VERSION="$VERSION ($CODENAME)"
VERSION_ID="$VERSION"
VERSION_CODENAME=obsidian
BUILD_ID=rolling
LOGO=ghostos
ANSI_COLOR="38;2;167;139;250"
EOF

ln -s ../usr/lib/os-release \
    "$AIROOT/etc/os-release"

cp "$AIROOT/usr/lib/os-release" \
    "$AIROOT/etc/ghostos-release"

echo ghostos > "$AIROOT/etc/hostname"

# 7. BOOT BRANDING

python - "$PROFILE" <<'PY'
from pathlib import Path
import sys
import re

root = Path(sys.argv[1])

for directory in ("syslinux", "efiboot", "grub"):
    for path in (root / directory).rglob("*"):
        if not path.is_file():
            continue

        if path.suffix not in (".conf", ".cfg"):
            continue

        text = path.read_text()

        text = re.sub(
            r"Arch Linux|Archlinux",
            "GhostOS",
            text
        )

        text = text.replace(
            "GhostOS Spectre", "GhostOS Obsidian"
        )

        text = text.replace(
            "GhostOS Phantom", "GhostOS Obsidian"
        )

        text = text.replace(
            "GhostOS Genesis", "GhostOS Obsidian"
        )

        if directory == "grub":
            text = text.replace(
                "default=archlinux",
                "default=ghostos"
            )

            text = text.replace(
                "--class arch ",
                "--class ghostos "
            )

            text = text.replace(
                "--id 'archlinux'",
                "--id 'ghostos'"
            )

            text = text.replace(
                "--id 'archlinux-accessibility'",
                "--id 'ghostos-accessibility'"
            )

        path.write_text(text)
PY

# 8. TERMINAL BRANDING

cat > "$AIROOT/etc/issue" <<'EOF'

  G H O S T O S
  Obsidian Edition

EOF

cp "$AIROOT/etc/issue" "$AIROOT/etc/issue.net"

cat > "$AIROOT/etc/motd" <<EOF

  ┌──────────────────────────────┐
  │          GHOSTOS             │
  │      $VERSION Obsidian   │
  └──────────────────────────────┘

  Welcome to GhostOS.

EOF

# 9. DESKTOP IDENTITY

sed -i \
    -e '1c-- GhostOS 0.5.0 Alpha Obsidian' \
    config/hypr/hyprland.lua

if [[ -f config/fastfetch/ghostos.txt ]]; then
    sed -i 's/SPECTRE/OBSIDIAN/g' \
        config/fastfetch/ghostos.txt

    install -Dm644 config/fastfetch/ghostos.txt \
        "$AIROOT/usr/share/ghostos/branding/logo.txt"
fi

# 10. RELEASE METADATA

sed -i \
    -e 's/^iso_version=.*/iso_version="0.5.0-alpha"/' \
    -e 's/^iso_label=.*/iso_label="GHOSTOS_050_ALPHA"/' \
    -e 's/^iso_application=.*/iso_application="GhostOS Obsidian Live Environment"/' \
    "$PROFILE/profiledef.sh"

sed -i \
    -e 's/GhostOS Spectre Build System/GhostOS Obsidian Build System/g' \
    -e 's/Version 0.3.0/Version 0.5.0-alpha/g' \
    -e 's/work-release-040-rc1/work-obsidian-050-alpha/g' \
    scripts/build-iso.sh

# 11. REMOVE UNNECESSARY LIVE CLOUD SERVICES

if [[ -d "$SYSTEMD/cloud-init.target.wants" ]]; then
    find "$SYSTEMD/cloud-init.target.wants" \
        -maxdepth 1 -type l -delete
fi

ln -sfn /dev/null "$SYSTEMD/cloud-init.target"
ln -sfn /dev/null "$SYSTEMD/sshd.service"

# 12. DOCUMENTATION

mkdir -p docs/releases

cat > docs/releases/0.5.0-alpha.md <<'EOF'
# GhostOS 0.5.0 Alpha - Obsidian

GhostOS is an independently maintained,
Arch-derived Linux distribution.

## Identity

- GhostOS system branding
- GhostOS boot menu branding
- GhostOS desktop identity
- GhostOS public package signing keyring
- GhostOS release metadata

## Release limitations

- Experimental alpha release.
- Installer requires completion.
- Desktop runtime verification is pending.
- Hardware compatibility testing is pending.
- Upstream package repositories remain required.
EOF

# 13. DEPLOY

./scripts/prepare-iso.sh

# 14. VALIDATION

bash -n scripts/build-iso.sh

if command -v luac >/dev/null; then
    luac -p config/hypr/hyprland.lua
fi

echo ""
echo "=== SYSTEM IDENTITY ==="

cat "$AIROOT/etc/os-release"

echo ""
echo "=== GHOSTKEYRING ==="

ls -lh "$KEYRING"/ghostos*

echo ""
echo "=== KEY INITIALIZATION ==="

cat "$SYSTEMD/pacman-init.service.d/ghostos.conf"

echo ""
echo "=== REMAINING VISIBLE BOOT BRANDING ==="

grep -RiEn 'Arch Linux|Archlinux|Genesis|Spectre|Phantom' \
    "$PROFILE/syslinux" \
    "$PROFILE/efiboot" \
    "$PROFILE/grub" || true

echo ""
echo "=== GIT STATUS ==="

git status --short

echo ""
echo "===================================="
echo " GhostOS identity preparation done"
echo " Backup: $BACKUP"
echo "===================================="

