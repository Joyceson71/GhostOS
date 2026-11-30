#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PROFILE="$ROOT/iso/ghostos"
AIROOT="$PROFILE/airootfs"
THEME="$ROOT/branding/grub/obsidian"
BACKUP="$HOME/.ghostos-backups/final-$(date +%s)"

VERSION="0.5.0-alpha"
KEY="EC8BD28334A48E3115C43FF2925C7CC07B4B013E"

echo "=================================="
echo " GhostOS Obsidian Final Preparation"
echo "=================================="

# ==================================
# 1. BACKUP AND DEPENDENCIES
# ==================================

mkdir -p "$BACKUP"

cp -a config scripts tools installer iso "$BACKUP/"

echo "[OK] Backup: $BACKUP"

for cmd in python grub-mkfont \
    grub-script-check mkarchiso \
    gpg jq luac; do

    command -v "$cmd" >/dev/null || {
        echo "[ERROR] Missing command: $cmd"
        exit 1
    }

done

python -c 'from PIL import Image, ImageDraw'

mkdir -p "$THEME"
mkdir -p "$PROFILE/grub/themes/obsidian"

# ==================================
# 2. GENERATE GHOSTGRUB ARTWORK
# ==================================

cat > scripts/generate-grub-artwork.py <<'PY'
from PIL import Image, ImageDraw
from pathlib import Path
import math

output = Path("branding/grub/obsidian")
output.mkdir(parents=True, exist_ok=True)

W, H = 1920, 1080

image = Image.new("RGB", (W, H))
draw = ImageDraw.Draw(image)

# Obsidian atmospheric gradient.

for y in range(H):
    t = y / (H - 1)

    color = (
        int(8 + 12 * t),
        int(8 + 5 * t),
        int(14 + 18 * t)
    )

    draw.line((0, y, W, y), fill=color)

# Subtle geometric grid.

for x in range(0, W, 80):
    draw.line((x, 0, x, H), fill=(24, 22, 34))

for y in range(0, H, 80):
    draw.line((0, y, W, y), fill=(24, 22, 34))

# Large decorative rings.

cx, cy = 960, 180

for radius in (150, 125, 100):
    draw.ellipse(
        (
            cx - radius,
            cy - radius,
            cx + radius,
            cy + radius
        ),
        outline=(48, 38, 72),
        width=2
    )

# GhostOS diamond identity.

for radius, color in (
    (84, (167, 139, 250)),
    (60, (124, 92, 210)),
    (36, (167, 139, 250))
):

    points = [
        (cx, cy - radius),
        (cx + radius, cy),
        (cx, cy + radius),
        (cx - radius, cy)
    ]

    draw.polygon(points, outline=color, width=4)

# Boot menu backing panel.

draw.rounded_rectangle(
    (380, 375, 1540, 830),
    radius=28,
    fill=(15, 15, 24),
    outline=(65, 51, 91),
    width=2
)

# Lower accent line.

draw.line(
    (650, 965, 1270, 965),
    fill=(167, 139, 250),
    width=3
)

image.save(output / "background.png")

# GRUB selected item nine-slice artwork.

names = ("nw", "n", "ne", "w", "c", "e", "sw", "s", "se")

for name in names:
    tile = Image.new("RGBA", (16, 16), (51, 37, 82, 255))
    tile_draw = ImageDraw.Draw(tile)

    if "n" in name:
        tile_draw.line((0, 0, 15, 0), fill="#A78BFA", width=2)

    if "s" in name:
        tile_draw.line((0, 15, 15, 15), fill="#A78BFA", width=2)

    if "w" in name:
        tile_draw.line((0, 0, 0, 15), fill="#A78BFA", width=2)

    if "e" in name:
        tile_draw.line((15, 0, 15, 15), fill="#A78BFA", width=2)

    tile.save(output / f"select_{name}.png")

print("[OK] GhostGRUB artwork generated")
PY

python scripts/generate-grub-artwork.py

# ==================================
# 3. GRUB FONTS
# ==================================

FONT=$(find /usr/share/fonts \
    -type f -iname 'DejaVuSans.ttf' \
    -print -quit)

test -n "$FONT" || {
    echo "[ERROR] Install ttf-dejavu."
    exit 1
}

grub-mkfont \
    --name="GhostOS" \
    --size=20 \
    --output="$THEME/ghostos-20.pf2" \
    "$FONT"

grub-mkfont \
    --name="GhostOS" \
    --size=32 \
    --output="$THEME/ghostos-32.pf2" \
    "$FONT"

grub-mkfont \
    --name="GhostOS" \
    --size=16 \
    --output="$THEME/ghostos-16.pf2" \
    "$FONT"

# ==================================
# 4. GRAPHICAL GRUB THEME
# ==================================

cat > "$THEME/theme.txt" <<'EOF'
title-text: ""
desktop-image: "background.png"
desktop-color: "#09090B"

terminal-font: "GhostOS Regular 16"
terminal-box: "terminal_*.png"

+ label {
    top = 25%
    left = 0
    width = 100%
    height = 45
    align = "center"
    text = "G H O S T O S"
    font = "GhostOS Regular 32"
    color = "#F4F4F5"
}

+ label {
    top = 30%
    left = 0
    width = 100%
    height = 32
    align = "center"
    text = "OBSIDIAN | 0.5.0 ALPHA"
    font = "GhostOS Regular 16"
    color = "#A78BFA"
}

+ boot_menu {
    left = 23%
    top = 38%
    width = 54%
    height = 36%

    item_font = "GhostOS Regular 20"
    item_color = "#D4D4D8"
    selected_item_color = "#FFFFFF"

    item_height = 48
    item_padding = 12
    item_spacing = 6

    selected_item_pixmap_style = "select_*.png"

    scrollbar = false
}

+ label {
    id = "__timeout__"
    top = 81%
    left = 0
    width = 100%
    height = 32
    align = "center"
    text = "Booting in %d seconds"
    color = "#A78BFA"
    font = "GhostOS Regular 20"
}

+ label {
    top = 91%
    left = 0
    width = 100%
    height = 26
    align = "center"
    text = "UP / DOWN: Select    ENTER: Boot    E: Edit    C: Console"
    color = "#A1A1AA"
    font = "GhostOS Regular 16"
}

+ label {
    top = 96%
    left = 0
    width = 100%
    height = 24
    align = "center"
    text = "GHOSTOS PROJECT"
    color = "#71717A"
    font = "GhostOS Regular 16"
}
EOF

# No custom terminal assets are provided.

sed -i '/^terminal-box:/d' "$THEME/theme.txt"

echo "[OK] GhostGRUB theme created"

# ==================================
# 5. LIVE ISO THEME
# ==================================

cp -a "$THEME/." "$PROFILE/grub/themes/obsidian/"

# Archiso copies non-CFG GRUB assets
# into the ISO's /boot/grub directory.

sed -i "s/'uefi.systemd-boot'/'uefi.grub'/g" \
    "$PROFILE/profiledef.sh"

python - "$PROFILE/grub/grub.cfg" <<'PY'
from pathlib import Path
import re
import sys

p = Path(sys.argv[1])
s = p.read_text()

s = re.sub(
    r"# BEGIN GHOSTGRUB.*?# END GHOSTGRUB\n?",
    "",
    s,
    flags=re.S
)

block = r'''
# BEGIN GHOSTGRUB

set timeout=5
set timeout_style=menu

if [ -f /boot/grub/themes/obsidian/theme.txt ]; then
    insmod all_video
    insmod gfxterm
    insmod gfxmenu
    insmod png

    set gfxmode=1920x1080,1280x720,auto

    if loadfont /boot/grub/themes/obsidian/ghostos-20.pf2; then
        loadfont /boot/grub/themes/obsidian/ghostos-16.pf2
        loadfont /boot/grub/themes/obsidian/ghostos-32.pf2

        terminal_output gfxterm

        set theme=/boot/grub/themes/obsidian/theme.txt
        export theme
    fi
fi

# END GHOSTGRUB

'''

match = re.search(r"(?m)^menuentry\s", s)

if not match:
    raise RuntimeError("No GRUB menu entries found")

s = s[:match.start()] + block + s[match.start():]

p.write_text(s)
PY

# ==================================
# 6. INSTALLED GRUB THEME
# ==================================

mkdir -p "$AIROOT/usr/share/grub/themes/obsidian"

cp -a "$THEME/." \
    "$AIROOT/usr/share/grub/themes/obsidian/"

test -f tools/ghost-install-finalize

python - <<'PY'
from pathlib import Path
import re

p = Path("tools/ghost-install-finalize")
s = p.read_text()

# Configure GRUB before Calamares runs its
# bootloader installation job.

s = re.sub(
    r"(?m)^GRUB_THEME=.*\n",
    "",
    s
)

s = re.sub(
    r"(?m)^GRUB_GFXMODE=.*\n",
    "",
    s
)

s = re.sub(
    r"(?m)^GRUB_TIMEOUT_STYLE=.*\n",
    "",
    s
)

needle = 'GRUB_DISTRIBUTOR="GhostOS"'

assert needle in s, "GRUB configuration section missing"

s = s.replace(
    needle,
    needle + '''
GRUB_TIMEOUT_STYLE=menu
GRUB_GFXMODE=1920x1080,1280x720,auto
GRUB_THEME="/usr/share/grub/themes/obsidian/theme.txt"'''
)

p.write_text(s)
PY

install -Dm755 tools/ghost-install-finalize \
    "$AIROOT/usr/local/lib/ghostos/install-finalize"

# ==================================
# 7. PACKAGE DEPENDENCIES
# ==================================

for pkg in grub ttf-dejavu; do

    pacman -Si "$pkg" >/dev/null

    grep -Fxq "$pkg" packages/system.txt ||
        echo "$pkg" >> packages/system.txt

done

# ==================================
# 8. SOURCE VALIDATION
# ==================================

echo "=== Validating shell scripts ==="

while IFS= read -r -d '' file; do
    bash -n "$file"
    echo "[OK] $file"
done < <(find scripts -name '*.sh' -type f -print0)

for tool in tools/ghost-*; do
    if [[ -f "$tool" ]]; then
        if head -n 1 "$tool" | grep -q bash; then
            bash -n "$tool"
        fi
    fi
done

echo "=== Validating Lua configuration ==="

while IFS= read -r -d '' file; do
    luac -p "$file"
    echo "[OK] $file"
done < <(find config/hypr -name '*.lua' -print0)

echo "=== Validating theme database ==="

python -m json.tool \
    config/ghostos/themes.json >/dev/null

echo "=== Validating GRUB configuration ==="

grub-script-check "$PROFILE/grub/grub.cfg"

echo "=== Validating installer YAML ==="

python - <<'PY'
from pathlib import Path
import yaml

for p in Path("installer/calamares").rglob("*.conf"):
    yaml.safe_load(p.read_text())
    print("[OK]", p)
PY

# ==================================
# 9. SIGNATURE VALIDATION
# ==================================

verify_signature() {
    gpg --status-fd 1 --verify "$1" "$2" |
        awk -v key="$KEY" '
            $2 == "VALIDSIG" &&
            ($3 == key || $NF == key) {
                valid = 1
            }
            END {exit !valid}
        '
}

REPO="$ROOT/repo/x86_64"

verify_signature \
    "$REPO/ghostos.db.tar.gz.sig" \
    "$REPO/ghostos.db.tar.gz"

shopt -s nullglob

packages=("$REPO"/*.pkg.tar.zst)

(( ${#packages[@]} > 0 ))

for pkg in "${packages[@]}"; do
    verify_signature "$pkg.sig" "$pkg"
done

echo "[OK] Repository signatures verified"

# ==================================
# 10. REQUIRED RELEASE COMPONENTS
# ==================================

for tool in \
    ghost-shell \
    ghost-theme \
    ghost-health \
    ghost-install \
    ghost-update \
    ghost-backup \
    ghost-recovery \
    ghost-doctor \
    ghost-maintenance; do

    test -x "$AIROOT/usr/local/bin/$tool" || {
        echo "[ERROR] Missing GhostOS utility: $tool"
        exit 1
    }

done

test -s "$AIROOT/usr/share/pacman/keyrings/ghostos.gpg"

test -s "$AIROOT/etc/calamares/settings.conf"

# ==================================
# 11. RELEASE METADATA
# ==================================

sed -i \
    -e 's/^iso_version=.*/iso_version="0.5.0-alpha"/' \
    -e 's/^iso_label=.*/iso_label="GHOSTOS_050_ALPHA"/' \
    -e 's/^iso_application=.*/iso_application="GhostOS Obsidian"/' \
    "$PROFILE/profiledef.sh"

# Use a fresh work directory on each build.

python - <<'PY'
from pathlib import Path
import re

p = Path("scripts/build-iso.sh")
s = p.read_text()

s = re.sub(
    r'(?m)^echo " Version [^"]+"',
    'echo " Version 0.5.0-alpha"',
    s
)

s, count = re.subn(
    r'-w "\$ROOT/work-[^"]+"',
    '-w "$ROOT/work-obsidian-$(date +%Y%m%d-%H%M%S)"',
    s
)

if count != 1:
    raise RuntimeError("Review build work directory manually")

p.write_text(s)
PY

# ==================================
# 12. PREPARE ISO
# ==================================

./scripts/prepare-iso.sh

bash -n scripts/build-iso.sh

test -s "$PROFILE/grub/themes/obsidian/theme.txt"
test -s "$AIROOT/usr/share/grub/themes/obsidian/theme.txt"

echo ""
echo "=== BOOT MODES ==="
grep -A 3 '^bootmodes=' "$PROFILE/profiledef.sh"

echo ""
echo "=== STORAGE ==="
df -h "$ROOT"

echo ""
echo "=================================="
echo " GhostOS preflight passed"
echo " Release: $VERSION"
echo " GhostGRUB: Obsidian"
echo " Backup: $BACKUP"
echo "=================================="

git status --short

