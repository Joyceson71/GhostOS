#!/usr/bin/env bash

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROFILE="$ROOT/iso/ghostos"
AIROOT="$PROFILE/airootfs"
PKGLIST="$PROFILE/packages.x86_64"

echo "=== GhostOS ISO Preparation ==="

test -f "$PROFILE/profiledef.sh"
test -f "$PKGLIST"

# Validate packages before modifying the profile.
packages=()

while IFS= read -r pkg; do
    [[ -z "$pkg" || "$pkg" == \#* ]] && continue

    if pacman -Si "$pkg" >/dev/null 2>&1; then
        packages+=("$pkg")
        echo "[OK] $pkg"
    else
        echo "[MISSING] $pkg"
        exit 1
    fi
done < <(cat "$ROOT/packages/"{desktop,development,system}.txt)

echo "[+] Deploying desktop configuration"

mkdir -p "$AIROOT/etc/skel/.config"

cp -a "$ROOT/config/." "$AIROOT/etc/skel/.config/"

echo "[+] Synchronizing installer and branding"
cp -a "$ROOT/installer/calamares/." "$AIROOT/etc/calamares/"
install -Dm755 "$ROOT/tools/ghost-install" "$AIROOT/usr/local/bin/ghost-install"
install -Dm755 "$ROOT/tools/ghost-install-finalize" "$AIROOT/usr/local/lib/ghostos/install-finalize"
cp -a "$ROOT/branding/sddm/ghostos/." "$AIROOT/usr/share/sddm/themes/ghostos/"
cp -a "$ROOT/branding/grub/obsidian/." "$PROFILE/grub/themes/obsidian/"
cp -a "$ROOT/branding/grub/obsidian/." "$AIROOT/usr/share/grub/themes/obsidian/"
echo "[+] Deploying base theme"

install -Dm644 "$ROOT/branding/themes/phantom.json" \
    "$AIROOT/usr/share/ghostos/themes/phantom.json"

echo "[+] Integrating packages"

for pkg in "${packages[@]}"; do
    if ! grep -Fxq "$pkg" "$PKGLIST"; then
        printf '%s\n' "$pkg" >> "$PKGLIST"
    fi
done

echo
echo "=== GhostOS profile prepared ==="


# BEGIN VIRTUALBOX PACKAGE CONFLICT FIX

sed -i '/^[[:space:]]*virtualbox-guest-utils-nox[[:space:]]*$/d' \
    "$ROOT/iso/ghostos/packages.x86_64"

# END VIRTUALBOX PACKAGE CONFLICT FIX
