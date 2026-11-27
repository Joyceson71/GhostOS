#!/usr/bin/env bash

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "================================"
echo " GhostOS Genesis Build System"
echo " Version 0.1.0"
echo "================================"

if grep -qi microsoft /proc/sys/kernel/osrelease; then
    echo "Build requires a full Linux environment."
    echo "Transfer this repository to an Arch Linux VM."
    exit 1
fi

"$ROOT/scripts/prepare-iso.sh"

mkdir -p "$ROOT/out"

sudo mkarchiso -v \
    -w "$ROOT/work" \
    -o "$ROOT/out" \
    "$ROOT/iso/ghostos"

echo "=== BUILD COMPLETE ==="
ls -lh "$ROOT/out"
