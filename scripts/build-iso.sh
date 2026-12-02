#!/usr/bin/env bash

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
source "$ROOT/scripts/release-profile.sh"
REPO="$ROOT/repo/x86_64"

[[ $(uname -m) == x86_64 ]] || { echo "An x86_64 build host is required." >&2; exit 1; }
if grep -qi microsoft /proc/sys/kernel/osrelease; then
    echo "Use a native Linux build environment."
    exit 1
fi
"$ROOT/scripts/check-build-host.sh"
mkdir -p "$ROOT/out" "$ROOT/build"
exec 9>"$ROOT/build/release.lock"
flock -n 9 || { echo "Another build or preparation is running."; exit 1; }

test -z "$(git status --porcelain)" || { echo "Commit source changes before building."; exit 1; }
"$ROOT/scripts/prepare-iso.sh"
test -z "$(git status --porcelain)" || { echo "Review and commit the prepared profile."; exit 1; }
"$ROOT/scripts/validate-release.sh"
commit=$(git rev-parse HEAD)

CONF="$ROOT/build/pacman.conf"

sed '/^# BEGIN GHOSTOS REPO$/,/^# END GHOSTOS REPO$/d' \
    "$ROOT/iso/ghostos/pacman.conf" > "$CONF"

cat >> "$CONF" <<REPOCONF

[ghostos]
SigLevel = Required TrustedOnly
Server = file://$REPO
REPOCONF

output=$(mktemp -d "$ROOT/out/.build-XXXXXXXX")
cleanup() {
    local rc=$?
    if (( rc == 0 )); then
        rmdir -- "$output" 2>/dev/null || true
    else
        echo "Build failed; staging preserved at $output" >&2
    fi
}
trap cleanup EXIT
python "$ROOT/scripts/build-provenance.py" snapshot "$output/.inputs.json"
work=$(mktemp -d "$ROOT/work-XXXXXXXX")
sudo mkarchiso -v \
    -C "$CONF" \
    -w "$work" \
    -o "$output" \
    "$ROOT/iso/ghostos"

test "$(git rev-parse HEAD)" = "$commit" && test -z "$(git status --porcelain)" || {
    echo "Source changed during build. Discarding output."
    exit 1
}
test -s "$output/$ISO"
(cd "$output" && sha256sum "$ISO" > "$ISO.sha256")
printf '%s\n' "$commit" > "$output/$ISO.commit"
python "$ROOT/scripts/build-provenance.py" finish "$output/$ISO" "$output/.inputs.json"
rm -- "$output/.inputs.json"
bash "$ROOT/scripts/publish-iso.sh" "$output" "$ROOT/out" "$ISO"
echo "Built $ISO from $commit"
