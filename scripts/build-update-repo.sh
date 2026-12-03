#!/usr/bin/env bash
# Build an unsigned, isolated update candidate from committed source. Never publish.
set -euo pipefail
(( EUID != 0 )) || { echo "Run as a normal Arch build user." >&2; exit 1; }
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"
[[ -z "$(git status --porcelain)" ]] || { echo "Commit reviewed source first." >&2; exit 1; }
commit=$(git rev-parse HEAD)
mkdir -p work/update-repo
stage=$(mktemp -d "$ROOT/work/update-repo/${commit:0:12}.XXXXXXXX")
mkdir "$stage/x86_64" "$stage/source"
printf '%s\n' "$commit" > "$stage/SOURCE-COMMIT"
git archive "$commit" pkgbuilds/ghostos-memory | tar -x -C "$stage/source"
(
    cd "$stage/source/pkgbuilds/ghostos-memory"
    # This data-only package needs no runtime dependency during compilation.
    # Dependencies remain declared in its metadata; pacman resolves them on install.
    PKGDEST="$stage/x86_64" makepkg --nodeps --noconfirm --clean --nosign
)
python "$ROOT/scripts/verify-update-repo.py" "$stage/x86_64" --candidate
echo "UNSIGNED candidate (not installable from a trusted repository yet): $stage"
