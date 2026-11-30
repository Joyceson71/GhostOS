#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PROFILE="$ROOT/iso/ghostos"
AIROOT="$PROFILE/airootfs"

test -f "$PROFILE/profiledef.sh"

VERSION="0.4.0"
CODENAME="Spectre"

BACKUP="$HOME/.ghostos-backups/identity-$(date +%s)"

mkdir -p "$BACKUP"
cp -a "$PROFILE" "$BACKUP/"

echo "=================================="
echo " GhostOS Identity Migration"
echo "=================================="

# 1. SYSTEM IDENTITY

mkdir -p "$AIROOT/etc"
mkdir -p "$AIROOT/usr/lib"

rm -f "$AIROOT/etc/os-release"
rm -f "$AIROOT/usr/lib/os-release"

cat > "$AIROOT/etc/os-release" <<EOF
NAME="GhostOS"
PRETTY_NAME="GhostOS $VERSION $CODENAME"
ID=ghostos
ID_LIKE=arch
VERSION="$VERSION"
VERSION_ID="$VERSION"
VERSION_CODENAME=spectre
BUILD_ID=rolling
ANSI_COLOR="38;2;167;139;250"
LOGO=ghostos
EOF

cp "$AIROOT/etc/os-release" \
    "$AIROOT/usr/lib/os-release"

cp "$AIROOT/etc/os-release" \
    "$AIROOT/etc/ghostos-release"

echo ghostos > "$AIROOT/etc/hostname"

# 2. TERMINAL IDENTITY

cat > "$AIROOT/etc/issue" <<'EOF'

   G H O S T O S
   Spectre Edition

EOF

cp "$AIROOT/etc/issue" "$AIROOT/etc/issue.net"

cat > "$AIROOT/etc/motd" <<'EOF'

  ██████  ██   ██  ██████  ███████ ████████
 ██       ██   ██ ██    ██ ██         ██
 ██   ███ ███████ ██    ██ ███████    ██
 ██    ██ ██   ██ ██    ██      ██    ██
  ██████  ██   ██  ██████  ███████    ██

          G H O S T O S

          Spectre Edition

EOF

# 3. BOOTLOADER BRANDING

find "$PROFILE/syslinux" \
     "$PROFILE/efiboot" \
     "$PROFILE/grub" \
     -type f \( -name '*.cfg' -o -name '*.conf' \) \
     -exec sed -i \
     -e 's/Arch Linux/GhostOS/g' \
     -e 's/Archlinux/GhostOS/g' \
     -e 's/GhostOS Genesis/GhostOS Spectre/g' \
     -e 's/GhostOS Phantom/GhostOS Spectre/g' \
     {} +

# Preserve internal Archiso boot paths.

# 4. CUSTOM FASTFETCH LOGO

mkdir -p config/fastfetch

cat > config/fastfetch/ghostos.txt <<'EOF'
           /\
          /  \
         / /\ \
        / /  \ \
       / / /\ \ \
       \ \ \/ / /
        \ \  / /
         \ \/ /
          \  /
           \/

        GHOSTOS
        SPECTRE
EOF

cat > config/fastfetch/config.jsonc <<'EOF'
{
    "logo": {
        "type": "file",
        "source": "/usr/share/ghostos/branding/logo.txt",
        "padding": {
            "top": 2,
            "right": 4
        },
        "color": {
            "1": "magenta"
        }
    },
    "modules": [
        "title",
        "separator",
        "os",
        "kernel",
        "uptime",
        "packages",
        "shell",
        "display",
        "wm",
        "terminal",
        "cpu",
        "gpu",
        "memory",
        "disk",
        "battery",
        "break",
        "colors"
    ]
}
EOF

install -Dm644 config/fastfetch/ghostos.txt \
    "$AIROOT/usr/share/ghostos/branding/logo.txt"

# 5. DESKTOP ICON

mkdir -p "$AIROOT/usr/share/pixmaps"

cat > "$AIROOT/usr/share/pixmaps/ghostos.svg" <<'EOF'
<svg xmlns="http://www.w3.org/2000/svg"
     width="256" height="256"
     viewBox="0 0 256 256">
  <rect width="256" height="256"
        rx="48" fill="#09090B"/>
  <path d="M128 24 L232 128 L128 232 L24 128 Z"
        fill="none"
        stroke="#A78BFA"
        stroke-width="8"/>
  <path d="M128 72 L184 128 L128 184 L72 128 Z"
        fill="#A78BFA"/>
</svg>
EOF

# 6. REMOVE UPSTREAM INSTALLER SHORTCUTS
# Only explicitly identified desktop launchers.

if [[ -d "$AIROOT/usr/share/applications" ]]; then
    find "$AIROOT/usr/share/applications" \
        -maxdepth 1 -type f \
        \( -name 'archinstall.desktop' \
        -o -name 'archlinux.desktop' \) \
        -print -delete
fi

# 7. SYSTEM DOCUMENTATION

mkdir -p docs

cat > docs/IDENTITY.md <<'EOF'
# GhostOS Identity

GhostOS is a separately maintained Linux distribution.

Its desktop experience, release identity, branding,
configuration and custom utilities are maintained by
the GhostOS project.

GhostOS currently uses upstream Arch Linux packages,
the Linux kernel, Pacman and Archiso infrastructure.

GhostOS is not an official Arch Linux product.

Upstream software licenses, copyright notices and
attributions remain applicable.
EOF

# 8. VERSION METADATA

sed -i \
    -e 's/^iso_name=.*/iso_name="ghostos"/' \
    -e 's/^iso_publisher=.*/iso_publisher="GhostOS Project"/' \
    -e 's/^iso_application=.*/iso_application="GhostOS Spectre Live Environment"/' \
    "$PROFILE/profiledef.sh"

# 9. DEPLOY

./scripts/prepare-iso.sh

# 10. REPORT REMAINING REFERENCES

echo ""
echo "=== REMAINING UPSTREAM REFERENCES ==="

grep -RiEn 'Arch Linux|Archlinux|archlinux.org' \
    "$PROFILE/syslinux" \
    "$PROFILE/efiboot" \
    "$PROFILE/grub" \
    "$AIROOT/etc" 2>/dev/null || true

echo ""
echo "=== SYSTEM IDENTITY ==="
cat "$AIROOT/etc/os-release"

echo ""
echo "=== IDENTITY MIGRATION COMPLETE ==="
echo "Backup: $BACKUP"

git status --short

