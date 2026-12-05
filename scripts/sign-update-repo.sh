#!/usr/bin/env bash
# Run only on the authorized signing machine. Never exports a private key or publishes.
set -euo pipefail
(( EUID != 0 )) || exit 1
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
KEY=EC8BD28334A48E3115C43FF2925C7CC07B4B013E
stage=$(realpath -- "${1:?Usage: sign-update-repo.sh STAGE_DIRECTORY}")
[[ -f "$stage/SOURCE-COMMIT" && "$(cat "$stage/SOURCE-COMMIT")" == "$(git -C "$ROOT" rev-parse HEAD)" ]] || { echo "Candidate source commit mismatch." >&2; exit 1; }
[[ -z "$(git -C "$ROOT" status --porcelain)" ]] || { echo "Signing checkout must be clean." >&2; exit 1; }
gpg --batch --list-secret-keys "$KEY" >/dev/null 2>&1 || {
    echo "Current project secret signing key is unavailable on this machine." >&2
    exit 1
}
cd "$stage/x86_64"
python "$ROOT/scripts/verify-update-repo.py" "$PWD" --candidate
shopt -s nullglob
packages=(*.pkg.tar.zst)
[[ ${#packages[@]} == 3 && ! -e ghostos.db.tar.gz && ! -L ghostos.db ]] || { echo "Expected a fresh unsigned candidate." >&2; exit 1; }
for package in "${packages[@]}"; do
    [[ ! -e "$package.sig" && ! -L "$package.sig" ]] || exit 1
done
for package in "${packages[@]}"; do
    gpg --local-user "$KEY" --detach-sign --output "$package.sig" "$package"
done
repo-add --sign --key "$KEY" --include-sigs ghostos.db.tar.gz "${packages[@]}"
# Static HTTPS hosts require ordinary files, not local symbolic links.
for alias in ghostos.db ghostos.db.sig; do
    [[ -e "$alias" && ( -L "$alias" || -f "$alias" ) ]] || { echo "Unexpected repo-add alias: $alias" >&2; exit 1; }
    rm -- "$alias"
done
cp ghostos.db.tar.gz ghostos.db
cp ghostos.db.tar.gz.sig ghostos.db.sig
python "$ROOT/scripts/verify-update-repo.py" "$PWD"
echo "Signed staging directory ready for maintainer review; nothing has been published."
