#!/usr/bin/env bash
# Build preparation is deliberately read-only. Explicit --sync is for developers.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
case "${1:---check}" in
    --check) python scripts/sync-profile.py ;;
    --sync) python scripts/sync-profile.py --apply ;;
    *) echo "Usage: $0 [--check|--sync]" >&2; exit 2 ;;
esac
python scripts/check-build-inputs.py
echo "GhostOS profile ready. Package resolution belongs to the Archiso build, not host mirrors."
