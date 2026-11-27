#!/usr/bin/env bash

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KEY="${1:?Usage: sign-packages.sh KEY_FINGERPRINT}"

cd "$ROOT/repo/x86_64"

shopt -s nullglob
packages=(*.pkg.tar.zst)

if (( ${#packages[@]} == 0 )); then
    echo "No packages found."
    exit 1
fi

for pkg in "${packages[@]}"; do
    echo "[SIGNING] $pkg"

    gpg --local-user "$KEY" \
        --detach-sign \
        --output "$pkg.sig" "$pkg"

    gpg --verify "$pkg.sig" "$pkg"
done

repo-add -s -k "$KEY" \
    ghostos.db.tar.gz "${packages[@]}"

echo "[OK] GhostOS repository signed."
