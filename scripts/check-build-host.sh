#!/usr/bin/env bash
# Read-only native build prerequisites. Never installs software or imports keys.
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
missing=0
require() {
    if command -v "$1" >/dev/null 2>&1; then
        printf '[OK] %s\n' "$1"
    else
        printf '[MISSING] %s\n' "$1" >&2
        missing=1
    fi
}
for tool in mkarchiso pacman gpg gpgv jq luac grub-script-check bsdtar xorriso mksquashfs python flock; do
    require "$tool"
done
if ! python -c 'import yaml, PIL' 2>/dev/null; then
    echo '[MISSING] Python PyYAML/Pillow' >&2
    missing=1
fi
repo="$ROOT/repo/x86_64"
if [[ ! -s "$repo/ghostos.db.tar.gz" || ! -s "$repo/ghostos.db.tar.gz.sig" ]]; then
    echo '[MISSING] Signed local package database (see docs/RELEASING.md)' >&2
    missing=1
fi
shopt -s nullglob
packages=("$repo"/*.pkg.tar.zst)
if (( ${#packages[@]} == 0 )); then
    echo '[MISSING] Signed local packages: calamares, ghostctl and ghostos-memory required' >&2
    missing=1
fi
for pkg in "${packages[@]}"; do
    if [[ ! -s "$pkg.sig" ]]; then
        printf '[MISSING] Signature: %s\n' "${pkg##*/}" >&2
        missing=1
    fi
done
if ! command -v qemu-system-x86_64 >/dev/null; then
    echo '[NOTE] QEMU missing; runtime verification cannot run on this host.' >&2
fi
if (( missing )); then
    echo '[BLOCKED] Restore build prerequisites before building.' >&2
    exit 1
fi
echo '[OK] Build prerequisites present. Full signature validation is still required.'
