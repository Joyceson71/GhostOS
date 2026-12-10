#!/usr/bin/env bash
# Read-only native build prerequisites. Never installs software or imports keys.
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
missing=0
mode="${1:---build}"
case "$mode" in --build|--signer|--runtime) ;; *) echo "Usage: $0 [--build|--signer|--runtime]" >&2; exit 2;; esac
[[ $# -le 1 ]] || exit 2
source "$ROOT/scripts/release-profile.sh"
if [[ "$mode" == --signer ]]; then
    if gpg --batch --list-secret-keys "$KEY" >/dev/null 2>&1; then
        echo '[OK] Project secret key is listed; signing still requires authorization.'
    else
        echo '[BLOCKED] Authorized project signing key unavailable.' >&2
        exit 1
    fi
    exec python "$ROOT/scripts/check-unsigned-iso-inputs.py"
fi
if [[ "$mode" == --runtime ]]; then
    for tool in qemu-system-x86_64 qemu-img jq flock python; do
        command -v "$tool" >/dev/null || { echo "[MISSING] $tool" >&2; missing=1; }
    done
    for firmware in OVMF_CODE.4m.fd OVMF_VARS.4m.fd; do
        [[ -s "/usr/share/edk2/x64/$firmware" ]] || { echo "[MISSING] $firmware" >&2; missing=1; }
    done
    if [[ -r /dev/kvm && -w /dev/kvm ]]; then echo '[OK] KVM device accessible'; else echo '[NOTE] Software emulation only'; fi
    if (( missing )); then exit 1; fi
    python "$ROOT/scripts/vm-release-candidate.py" "$ROOT/out/$ISO" "$ROOT/testing"
    echo '[OK] Candidate identity and runtime prerequisites checked; no VM launched.'
    exit 0
fi
require() {
    if command -v "$1" >/dev/null 2>&1; then
        printf '[OK] %s\n' "$1"
    else
        printf '[MISSING] %s\n' "$1" >&2
        missing=1
    fi
}
for tool in mkarchiso pacman gpg gpgv jq luac grub-script-check bsdtar xorriso mksquashfs python flock git sudo; do
    require "$tool"
done
if ! python -c 'import yaml, PIL' 2>/dev/null; then
    echo '[MISSING] Python PyYAML/Pillow' >&2
    missing=1
fi
if ! python "$ROOT/scripts/check-unsigned-iso-inputs.py"; then
    echo '[BLOCKED] Local package inputs do not match source.' >&2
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
    echo '[MISSING] Signed local packages: calamares, ghostctl, ghostos-memory and linux-ghostos required' >&2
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
# Check the actual bytes and short aliases before reporting success.
keyring=$(mktemp -d)
trap 'rm -rf -- "$keyring"' EXIT
gpg --batch --dearmor --output "$keyring/public.gpg" "$ROOT/keys/ghostos-release-v2.asc"
verify() {
    gpgv --keyring "$keyring/public.gpg" --status-fd 1 "$1.sig" "$1" |
        awk -v key="$KEY" '$2=="VALIDSIG" && ($3==key || $NF==key) {ok=1} END {exit !ok}'
}
verify "$repo/ghostos.db.tar.gz"
for pkg in "${packages[@]}"; do verify "$pkg"; done
python "$ROOT/scripts/check-local-repo.py"
echo '[OK] Build inputs and project signatures verified. Builder trust and full validation still required.'
