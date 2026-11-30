#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VERSION="0.4.0-rc1"
CODENAME="Spectre"
PROFILE="$ROOT/iso/ghostos"
AIROOT="$PROFILE/airootfs"

echo "======================================"
echo " GhostOS Release Preparation"
echo " Version: $VERSION"
echo "======================================"

# 1. BACKUP

BACKUP="$HOME/.ghostos-backups/$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP"

cp -a config scripts tools packages iso "$BACKUP/"

echo "[OK] Backup: $BACKUP"

# 2. REQUIRED TOOLS

for cmd in git python jq gpg mkarchiso sha256sum; do
    command -v "$cmd" >/dev/null || {
        echo "[ERROR] Missing tool: $cmd"
        exit 1
    }
done

# 3. VALIDATE SHELL SCRIPTS

echo "[+] Validating Bash scripts"

while IFS= read -r -d '' script; do
    bash -n "$script"
    echo "[OK] $script"
done < <(find scripts -type f -name '*.sh' -print0)

# 4. VALIDATE JSON

echo "[+] Validating JSON"

while IFS= read -r -d '' file; do
    python -m json.tool "$file" >/dev/null
    echo "[OK] $file"
done < <(find config branding -name '*.json' -print0)

# 5. VALIDATE LUA

if command -v luac >/dev/null; then
    while IFS= read -r -d '' file; do
        luac -p "$file"
        echo "[OK] $file"
    done < <(find config/hypr -name '*.lua' -print0)
else
    echo "[ERROR] Install lua before release validation."
    exit 1
fi

# 6. CHECK EMPTY CONFIGURATIONS

EMPTY="$(find config -type f -empty)"

if [[ -n "$EMPTY" ]]; then
    echo "[ERROR] Empty configuration files:"
    printf '%s\n' "$EMPTY"
    exit 1
fi

# 7. VERIFY PACKAGE SIGNATURES

echo "[+] Validating signed repository"

REPO="$ROOT/repo/x86_64"

gpg --verify \
    "$REPO/ghostos.db.tar.gz.sig" \
    "$REPO/ghostos.db.tar.gz"

shopt -s nullglob

PKGS=("$REPO"/*.pkg.tar.zst)

if (( ${#PKGS[@]} == 0 )); then
    echo "[ERROR] No local packages found."
    exit 1
fi

for pkg in "${PKGS[@]}"; do
    gpg --verify "$pkg.sig" "$pkg"
done

# 8. SYSTEM SECURITY DEFAULTS

SYSTEMD="$AIROOT/etc/systemd/system"

mkdir -p "$SYSTEMD"

ln -sfn /dev/null "$SYSTEMD/sshd.service"

# Keep the unfinished graphical installer out of
# the application menu until installation is tested.

if [[ -f "$AIROOT/usr/share/applications/ghostos-installer.desktop" ]]; then
    sed -i '/^NoDisplay=/d' \
        "$AIROOT/usr/share/applications/ghostos-installer.desktop"

    echo 'NoDisplay=true' \
        >> "$AIROOT/usr/share/applications/ghostos-installer.desktop"
fi

# 9. RELEASE METADATA

sed -i \
    -e "s/^iso_version=.*/iso_version=\"$VERSION\"/" \
    -e 's/^iso_label=.*/iso_label="GHOSTOS_040_RC1"/' \
    -e 's/^iso_application=.*/iso_application="GhostOS Spectre Release Candidate"/' \
    "$PROFILE/profiledef.sh"

cat > "$AIROOT/etc/ghostos-release" <<EOF
NAME="GhostOS"
PRETTY_NAME="GhostOS $VERSION $CODENAME"
ID=ghostos
ID_LIKE=arch
VERSION="$VERSION"
VERSION_ID="$VERSION"
VERSION_CODENAME=spectre
BUILD_ID=rolling
EOF

cp "$AIROOT/etc/ghostos-release" \
    "$AIROOT/etc/os-release"

cat > "$AIROOT/etc/motd" <<EOF

    G H O S T O S

    $VERSION | SPECTRE
    Experimental Release Candidate

    Minimal. Powerful. Independent.

EOF

# 10. RELEASE DOCUMENTATION

mkdir -p docs/releases

cat > "docs/releases/$VERSION.md" <<EOF
# GhostOS $VERSION Spectre

Experimental Arch-based live operating system.

## Features

- Custom GhostOS desktop environment
- GhostShell and GhostDock
- GhostCenter quick settings
- GhostTheme with 16 color palettes
- GhostMotion desktop animations
- Plymouth boot animation
- Custom SDDM theme
- Developer utilities
- Signed local packages
- System diagnostics

## Known limitations

- Installation workflow is incomplete.
- Hardware compatibility is not fully tested.
- Desktop components require runtime validation.
- Secure Boot is not validated.
- This is not a production-ready operating system.

Use in a virtual machine or live environment only.
EOF

# 11. RELEASE CHECKLIST

cat > docs/RELEASE-CHECKLIST.md <<'EOF'
# GhostOS Release Gates

Complete these tests before stable publication.

- [ ] BIOS boot
- [ ] UEFI boot
- [ ] Plymouth splash
- [ ] SDDM authentication
- [ ] Hyprland configuration errors
- [ ] GhostShell stability
- [ ] Waybar recovery
- [ ] All 16 themes
- [ ] Keyboard shortcuts
- [ ] Audio playback
- [ ] Wi-Fi connectivity
- [ ] Suspend and resume
- [ ] Guest clipboard integration
- [ ] Virtual disk installation
- [ ] Installed system boot
- [ ] User authentication
- [ ] Package update safety
- [ ] Package signing audit
- [ ] ISO signature verification
- [ ] License compliance
- [ ] Recovery documentation
EOF

# 12. UPDATE BUILD DIRECTORY

sed -i -E \
    's|\$ROOT/work-[^"]*"|$ROOT/work-release-040-rc1"|g' \
    scripts/build-iso.sh

# 13. DEPLOY CONFIGURATIONS

./scripts/prepare-iso.sh

# 14. VALIDATE ISO PROFILE

bash -c '
set -e
declare -A file_permissions=()
source "$1"
echo "[OK] Archiso profile loaded"
' _ "$PROFILE/profiledef.sh"

echo ""
echo "======================================"
echo " Release source preparation complete"
echo "======================================"

echo "Backup: $BACKUP"
echo "Target: GhostOS $VERSION"
echo "Status: Runtime testing required"

git status --short

