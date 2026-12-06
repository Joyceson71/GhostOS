#!/usr/bin/env bash
# Sign only fresh ISO inputs using the current project key.
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
source "$ROOT/scripts/release-profile.sh"
requested="${1:?Usage: sign-packages.sh KEY_FINGERPRINT}"
[[ "$requested" == "$KEY" ]] || { echo "Refusing a non-current project signing key." >&2; exit 1; }
(( EUID != 0 )) || { echo "Run as the authorized signing user, not root." >&2; exit 1; }
gpg --batch --list-secret-keys "$KEY" >/dev/null 2>&1 || {
    echo "Current project secret signing key is unavailable on this machine." >&2
    exit 1
}

cd "$ROOT/repo/x86_64"
shopt -s nullglob
packages=(*.pkg.tar.zst)
(( ${#packages[@]} > 0 )) || { echo "No packages found." >&2; exit 1; }
for pkg in "${packages[@]}"; do
    [[ -f "$pkg" && ! -L "$pkg" && ! -e "$pkg.sig" && ! -L "$pkg.sig" ]] || {
        echo "Expected a fresh regular unsigned package: $pkg" >&2; exit 1;
    }
done
for entry in ghostos.db ghostos.db.sig ghostos.db.tar.gz ghostos.db.tar.gz.sig ghostos.files ghostos.files.sig ghostos.files.tar.gz ghostos.files.tar.gz.sig; do
    [[ ! -e "$entry" && ! -L "$entry" ]] || {
        echo "Existing database artifact; use a fresh ISO repository directory: $entry" >&2; exit 1;
    }
done

# Reject incomplete, stale or unexpected inputs before creating any signatures.
python "$ROOT/scripts/check-unsigned-iso-inputs.py" "$PWD"

keyring=$(mktemp -d)
trap 'rm -rf -- "$keyring"' EXIT
gpg --batch --dearmor --output "$keyring/public.gpg" "$ROOT/keys/ghostos-release-v2.asc"
verify_signature() {
    gpgv --keyring "$keyring/public.gpg" --status-fd 1 "$1" "$2" |
        awk -v key="$KEY" '$2=="VALIDSIG" && ($3==key || $NF==key) {valid=1} END {exit !valid}'
}
for pkg in "${packages[@]}"; do
    echo "[SIGNING] $pkg"
    gpg --local-user "$KEY" --detach-sign --output "$pkg.sig" "$pkg"
    verify_signature "$pkg.sig" "$pkg"
done

repo-add --sign --key "$KEY" --include-sigs ghostos.db.tar.gz "${packages[@]}"
verify_signature ghostos.db.tar.gz.sig ghostos.db.tar.gz
python "$ROOT/scripts/check-local-repo.py"
echo "[OK] GhostOS repository signed and source inventory verified."
