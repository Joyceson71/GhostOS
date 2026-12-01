#!/usr/bin/env bash
set -euo pipefail

cd "$HOME/GhostOS"

VERSION="0.5.1-alpha"
TAG="v$VERSION"
REPO="Joyceson71/GhostOS"
KEY="EC8BD28334A48E3115C43FF2925C7CC07B4B013E"

ISO="ghostos-$VERSION-x86_64.iso"
SOURCE="$PWD/out/$ISO"
DIST="$PWD/releases/$VERSION"

export GPG_TTY="$(tty)"

echo "================================"
echo " GhostOS Obsidian Release"
echo "================================"

# Verify requirements

test -s "$SOURCE"
test -s keys/ghostos-release-v2.asc

gh auth status
gpg --list-secret-keys "$KEY"

# Ignore generated release assets

grep -Fxq '/releases/' .gitignore ||
    echo '/releases/' >> .gitignore

# Prepare release directory

mkdir -p "$DIST"

cp --reflink=auto "$SOURCE" "$DIST/$ISO"

cp keys/ghostos-release-v2.asc \
    "$DIST/ghostos-release-key.asc"

cd "$DIST"

# Generate and sign checksum

echo "=== Generating checksums ==="

sha256sum "$ISO" > SHA256SUMS

gpg --yes --armor \
    --local-user "$KEY" \
    --detach-sign \
    --output SHA256SUMS.asc \
    SHA256SUMS

sha256sum -c SHA256SUMS

gpg --verify SHA256SUMS.asc SHA256SUMS

# Split ISO for GitHub upload

echo "=== Splitting ISO ==="

rm -f -- "$ISO".part-*

split -b 1900M -d -a 2 \
    "$ISO" "$ISO.part-"

sha256sum "$ISO".part-* > SHA256PARTS

gpg --yes --armor \
    --local-user "$KEY" \
    --detach-sign \
    --output SHA256PARTS.asc \
    SHA256PARTS

sha256sum -c SHA256PARTS

# Verify reconstructed image

ORIGINAL=$(sha256sum "$ISO" | awk '{print $1}')
REBUILT=$(cat "$ISO".part-* | sha256sum | awk '{print $1}')

test "$ORIGINAL" = "$REBUILT"

echo "[OK] ISO reconstruction verified"

# Release documentation

cat > RELEASE-NOTES.md <<NOTES
# GhostOS 0.5.1 Alpha - Obsidian

An independently maintained Arch-derived Linux distribution.

## Features

- GhostOS custom branding
- GhostGRUB boot theme
- GhostBoot startup animation
- GhostLogin SDDM theme
- Hyprland desktop
- Experimental GhostShell
- GhostDock
- GhostMotion
- GhostCenter
- 16 GhostTheme palettes
- Experimental GhostInstall
- GhostUpdate
- GhostBackup
- GhostRecovery
- GhostDoctor
- GhostReport
- Virtual machine integration

## Download

Download both ISO parts and the checksum files.

Reconstruct the ISO on Linux:

    cat $ISO.part-* > $ISO

Verify the SHA256 checksum:

    sha256sum -c SHA256SUMS

## Signing fingerprint

    $KEY

## Warning

Experimental alpha software.

Installation, desktop stability and hardware compatibility
have not been fully validated.

Use a virtual machine. Do not install on a system
containing important data.

GhostOS is not an official Arch Linux product.
NOTES

cat > DOWNLOAD-INSTRUCTIONS.txt <<INSTRUCTIONS
GhostOS 0.5.1 Alpha - Obsidian

Download both ISO parts.

LINUX:

cat $ISO.part-* > $ISO

sha256sum -c SHA256SUMS

WINDOWS CMD:

copy /b $ISO.part-00+$ISO.part-01 $ISO

Verify the public signing key fingerprint
against a trusted project source.

gpg --import ghostos-release-key.asc
gpg --verify SHA256SUMS.asc SHA256SUMS

Use VirtualBox or QEMU for testing.

This is experimental alpha software.
INSTRUCTIONS

echo "=== Prepared release files ==="

ls -lh

cd "$HOME/GhostOS"

echo "=== Source status ==="

git status --short

if [[ -n "$(git status --porcelain)" ]]; then
    echo "[BLOCKED] Review and commit source changes."
    echo "Then run this script again."
    exit 1
fi

git push origin main

# Create release tag

if ! git rev-parse "$TAG" >/dev/null 2>&1; then
    git tag -a "$TAG" \
        -m "GhostOS $VERSION Obsidian"
fi

test "$(git rev-list -n 1 "$TAG")" = "$(git rev-parse HEAD)"

git push origin "$TAG"

# Upload release assets

cd "$DIST"

if ! gh release view "$TAG" \
    --repo "$REPO" >/dev/null 2>&1; then

    gh release create "$TAG" \
        --repo "$REPO" \
        --verify-tag \
        --title "GhostOS 0.5.1 Alpha - Obsidian" \
        --notes-file RELEASE-NOTES.md \
        --prerelease \
        --draft \
        --latest=false
fi

gh release upload "$TAG" \
    "$ISO".part-* \
    SHA256SUMS \
    SHA256SUMS.asc \
    SHA256PARTS \
    SHA256PARTS.asc \
    ghostos-release-key.asc \
    DOWNLOAD-INSTRUCTIONS.txt \
    --repo "$REPO"

echo "================================"
echo " GhostOS Release Draft Created"
echo "================================"

gh release view "$TAG" --repo "$REPO"
