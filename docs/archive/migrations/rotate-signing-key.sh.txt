#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

OLD_KEY="6BE87CE4CB9054C8F9BD3CFD28F5EE35B7D504A3"
NEW_KEY="EC8BD28334A48E3115C43FF2925C7CC07B4B013E"

REPO="$ROOT/repo/x86_64"
BACKUP="$HOME/.ghostos-backups/key-rotation-$(date +%s)"

export GPG_TTY="$(tty)"

echo "================================"
echo " GhostOS Signing Key Migration"
echo "================================"

# 1. Verify replacement key

gpg --list-secret-keys "$NEW_KEY"

test -s "$ROOT/keys/ghostos-release-v2.asc"

# 2. Backup repository

mkdir -p "$BACKUP"

cp -a "$REPO" "$BACKUP/"
cp -a "$ROOT/keys" "$BACKUP/"

echo "[OK] Backup: $BACKUP"

# 3. Verify existing packages

cd "$REPO"

shopt -s nullglob

packages=(*.pkg.tar.zst)

if (( ${#packages[@]} == 0 )); then
    echo "[ERROR] No packages found"
    exit 1
fi

verify_key() {
    local expected="$1"
    local signature="$2"
    local data="$3"

    gpg --status-fd 1 \
        --verify "$signature" "$data" |
        awk -v key="$expected" '
            $2 == "VALIDSIG" &&
            ($3 == key || $NF == key) {
                valid=1
            }
            END {exit !valid}
        '
}

verify_key "$OLD_KEY" \
    ghostos.db.tar.gz.sig ghostos.db.tar.gz

for pkg in "${packages[@]}"; do
    echo "[VERIFY] $pkg"
    verify_key "$OLD_KEY" "$pkg.sig" "$pkg"
done

# 4. Stage new repository

STAGE=$(mktemp -d "$ROOT/repo/.rotation.XXXXXX")
trap 'rm -rf "$STAGE"' EXIT

cp -a "${packages[@]}" "$STAGE/"

cd "$STAGE"

# 5. Re-sign packages

for pkg in "${packages[@]}"; do
    echo "[SIGN] $pkg"

    gpg --local-user "$NEW_KEY" \
        --detach-sign "$pkg"

    verify_key "$NEW_KEY" "$pkg.sig" "$pkg"
done

# 6. Rebuild signed repository database

repo-add \
    --sign \
    --key "$NEW_KEY" \
    --include-sigs \
    ghostos.db.tar.gz \
    "${packages[@]}"

# 7. Verify new database signatures

verify_key "$NEW_KEY" \
    ghostos.db.tar.gz.sig ghostos.db.tar.gz

if [[ -f ghostos.files.tar.gz ]]; then
    if [[ ! -f ghostos.files.tar.gz.sig ]]; then
        gpg --local-user "$NEW_KEY" \
            --detach-sign ghostos.files.tar.gz
    fi

    verify_key "$NEW_KEY" \
        ghostos.files.tar.gz.sig ghostos.files.tar.gz
fi

# 8. Import and trust verified public key

sudo pacman-key --add \
    "$ROOT/keys/ghostos-release-v2.asc"

sudo pacman-key --lsign-key "$NEW_KEY"

# 9. Deploy validated repository

cp -a "$STAGE/." "$REPO/"

cd "$REPO"

for pkg in "${packages[@]}"; do
    verify_key "$NEW_KEY" "$pkg.sig" "$pkg"
done

verify_key "$NEW_KEY" \
    ghostos.db.tar.gz.sig ghostos.db.tar.gz

# 10. Record key migration

cd "$ROOT"

mkdir -p docs

cat > docs/SIGNING-KEYS.md <<EOF
# GhostOS Signing Keys

Current signing fingerprint:

$NEW_KEY

Legacy signing fingerprint:

$OLD_KEY

The legacy public key is retained for verification
of historical releases.

New repository packages and databases are signed
using the current release key.
EOF

echo ""
echo "================================"
echo " Repository key migration done"
echo "================================"

echo "Backup: $BACKUP"

echo ""
echo "=== EXISTING KEY INTEGRATION ==="

grep -RInE \
    'ghostos-release\.asc|ghostos-release-v2\.asc|pacman-key|6BE87CE4CB9054C8F9BD3CFD28F5EE35B7D504A3' \
    scripts \
    pkgbuilds \
    iso/ghostos/airootfs/usr/local/bin \
    iso/ghostos/airootfs/etc/systemd \
    2>/dev/null || true

echo ""
echo "=== GIT STATUS ==="

git status --short

