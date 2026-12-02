#!/usr/bin/env bash

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO="$ROOT/repo/x86_64"
CONF="$ROOT/iso/ghostos/pacman.conf"
PACKAGES="$ROOT/iso/ghostos/packages.x86_64"

test -f "$REPO/ghostos.db.tar.gz"
test -f "$REPO/ghostos.db.tar.gz.sig"

gpg --verify "$REPO/ghostos.db.tar.gz.sig" \
    "$REPO/ghostos.db.tar.gz"

echo "[+] Configuring GhostOS repository"

sed -i '/^# BEGIN GHOSTOS REPO$/,/^# END GHOSTOS REPO$/d' "$CONF"

cat >> "$CONF" <<REPOCONF

# BEGIN GHOSTOS REPO
[ghostos]
SigLevel = Required TrustedOnly
Server = file://$REPO
# END GHOSTOS REPO
REPOCONF

for pkg in calamares ghostctl; do
    if ! grep -Fxq "$pkg" "$PACKAGES"; then
        printf '%s\n' "$pkg" >> "$PACKAGES"
    fi
done

echo "[OK] GhostOS repository integrated"
