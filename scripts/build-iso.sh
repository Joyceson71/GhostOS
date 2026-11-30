#!/usr/bin/env bash

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO="$ROOT/repo/x86_64"

echo "================================"
echo " GhostOS Obsidian Build System"
echo " Version 0.5.0-alpha"
echo "================================"

if grep -qi microsoft /proc/sys/kernel/osrelease; then
    echo "Use a native Linux build environment."
    exit 1
fi

echo "[+] Verifying repository"

gpg --verify "$REPO/ghostos.db.tar.gz.sig" \
    "$REPO/ghostos.db.tar.gz"

echo "[+] Verifying packages"

shopt -s nullglob
packages=("$REPO"/*.pkg.tar.zst)

if (( ${#packages[@]} == 0 )); then
    echo "No packages found."
    exit 1
fi

for pkg in "${packages[@]}"; do
    gpg --verify "$pkg.sig" "$pkg"
done

"$ROOT/scripts/prepare-iso.sh"

mkdir -p "$ROOT/out" "$ROOT/build"

CONF="$ROOT/build/pacman.conf"

sed '/^# BEGIN GHOSTOS REPO$/,/^# END GHOSTOS REPO$/d' \
    "$ROOT/iso/ghostos/pacman.conf" > "$CONF"

cat >> "$CONF" <<REPOCONF

[ghostos]
SigLevel = Required TrustedOnly
Server = file://$REPO
REPOCONF

sudo mkarchiso -v \
    -C "$CONF" \
    -w "$ROOT/work-obsidian-$(date +%Y%m%d-%H%M%S)" \
    -o "$ROOT/out" \
    "$ROOT/iso/ghostos"

echo "=== BUILD COMPLETE ==="
ls -lh "$ROOT/out"
