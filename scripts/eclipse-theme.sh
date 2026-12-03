

#!/usr/bin/env bash
set -euo pipefail

cd "$HOME/GhostOS"

echo "[GhostOS] Preparing Obsidian Eclipse..."

command -v python >/dev/null
command -v grub-mkfont >/dev/null
command -v fc-match >/dev/null

BACKUP="$HOME/.local/share/ghostos/eclipse-backups/$(date +%Y%m%d-%H%M%S)"

mkdir -p "$BACKUP"
cp -a branding "$BACKUP/"
cp -a scripts "$BACKUP/"

echo "[GhostOS] Backup created: $BACKUP"

python <<'PY'
from pathlib import Path
from PIL import Image, ImageDraw
import math
import random

root = Path.cwd()
grub = root / "branding/grub/obsidian"
sddm = root / "branding/sddm/ghostos"
plymouth = root / "branding/plymouth/ghostos"

# Eclipse palette
BLACK = (5, 5, 9)
PANEL = (15, 15, 21, 255)
BORDER = (43, 41, 53, 255)
SELECTED = (35, 31, 47, 255)
ACCENT = (139, 122, 184, 255)

# Dark background with a restrained orbital eclipse.
w, h = 960, 540
image = Image.new("RGB", (w, h))
pixels = image.load()

for y in range(h):
    for x in range(w):
        dx = x - w / 2
        dy = y - h * 0.40

        distance = math.hypot(dx, dy)
        glow = math.exp(-((distance - 210) / 65) ** 2)

        pixels[x, y] = (
            int(5 + glow * 5),
            int(5 + glow * 4),
            int(9 + glow * 12),
        )

draw = ImageDraw.Draw(image)
rng = random.Random(42)

# Subtle stars, deliberately sparse.
for _ in range(70):
    x = rng.randrange(w)
    y = rng.randrange(h)

    shade = rng.randrange(20, 55)

    draw.point(
        (x, y),
        fill=(shade, shade, shade + 8)
    )

image.quantize(colors=128).save(
    grub / "background.png",
    optimize=True
)

image.save(
    sddm / "celestial.png",
    optimize=True
)

# Monochrome ghost emblem with an orbital ring.
size = 256
emblem = Image.new("RGBA", (size, size))
draw = ImageDraw.Draw(emblem)

draw.arc(
    (18, 18, 238, 238),
    40, 315,
    fill=(139, 122, 184, 150),
    width=3
)

draw.ellipse(
    (73, 49, 183, 163),
    fill=(220, 220, 232, 255)
)

draw.polygon(
    [
        (73, 105),
        (183, 105),
        (183, 196),
        (155, 178),
        (128, 196),
        (101, 178),
        (73, 196),
    ],
    fill=(220, 220, 232, 255)
)

draw.ellipse(
    (98, 99, 115, 124),
    fill=(10, 10, 16, 255)
)

draw.ellipse(
    (141, 99, 158, 124),
    fill=(10, 10, 16, 255)
)

for directory in (grub, sddm, plymouth):
    emblem.save(
        directory / "celestial-emblem.png",
        optimize=True
    )

# GRUB panel assets.
for prefix in ("panel", "select"):

    for tile in ("nw", "n", "ne", "w", "c",
                 "e", "sw", "s", "se"):

        side = "w" in tile or "e" in tile

        width = (
            12 if side else 2
        ) if prefix == "select" else (
            10 if side else 2
        )

        height = 2 if prefix == "select" else (
            8 if "n" in tile or "s" in tile else 2
        )

        background = PANEL if prefix == "panel" else SELECTED
        edge = BORDER if prefix == "panel" else ACCENT

        asset = Image.new(
            "RGBA",
            (width, height),
            background
        )

        d = ImageDraw.Draw(asset)

        if "n" in tile:
            d.line((0, 0, width - 1, 0), fill=edge)

        if "s" in tile:
            d.line(
                (0, height - 1, width - 1, height - 1),
                fill=edge
            )

        if "w" in tile:
            d.line(
                (0, 0, 0, height - 1),
                fill=edge,
                width=2
            )

        if "e" in tile:
            d.line(
                (width - 1, 0, width - 1, height - 1),
                fill=edge
            )

        asset.save(grub / f"{prefix}_{tile}.png")

# Consistent Plymouth loading indicator.
dot = Image.new("RGBA", (10, 10))
ImageDraw.Draw(dot).ellipse(
    (1, 1, 8, 8),
    fill=ACCENT
)
dot.save(plymouth / "dot.png")

# GRUB styling.
theme = grub / "theme.txt"
text = theme.read_text()

replacements = {
    "Obsidian Celestial": "Obsidian Eclipse",
    "#090D19": "#050509",
    "#F4F0FF": "#E2E8F0",
    "#C3B2FF": "#8B7AB8",
    "#D0D9EB": "#B8B8C5",
    "#9FE0E8": "#A5A1B5",
    "#A78BFA": "#8B7AB8",
    "#252C42": "#191820",
    "#B4BFD5": "#858391",
    "G H O S T O S": "GhostOS",
    "C E L E S T I A L   /   B O O T   M A N A G E R":
        "OBSIDIAN ECLIPSE / BOOT MANAGER",
}

for old, new in replacements.items():
    text = text.replace(old, new)

theme.write_text(text)

# SDDM styling; retain all authentication functions.
qml = sddm / "Main.qml"
text = qml.read_text()

replacements = {
    "#0B1220": "#050509",
    "#E610192F": "#F00D0D13",
    "#647CB5": "#302E3C",
    "#101B34": "#111118",
    "#66D9E8": "#8B7AB8",
    "#53658D": "#34323F",
    "#B39BFA": "#8B7AB8",
    "#17263B": "#15151D",
    "#217F90": "#514666",
    "#29375B": "#25232E",
    "#141F39": "#121219",
    "#DCE7FF": "#D6D6DF",
    "#A3B5CD": "#9593A2",
    "G H O S T O S": "GhostOS",
    "Alpha | Celestial": "Alpha | Eclipse",
}

for old, new in replacements.items():
    text = text.replace(old, new)

# Use explicit font families on input controls.
for control in ("TextField", "ComboBox", "Button"):
    text = text.replace(
        control + " {",
        control + ' {\n            font.family: "JetBrainsMono Nerd Font"\n'
    )

text = text.replace(
    "font.pixelSize: 26 * root.uiScale",
    'font.family: "Noto Sans"\n'
    '            font.weight: Font.Medium\n'
    '            font.pixelSize: 28 * root.uiScale'
)

text = text.replace(
    "font.pixelSize: 42 * root.uiScale",
    'font.family: "JetBrainsMono Nerd Font"\n'
    '        font.pixelSize: 36 * root.uiScale'
)

text = text.replace(
    'color: "#050509"\n                font.bold: true',
    'color: "#FFFFFF"\n                font.bold: true'
)

qml.write_text(text)

# Near-black Plymouth splash.
script = plymouth / "ghostos.script"
text = script.read_text()

text = text.replace(
    "0.020, 0.035, 0.094",
    "0.020, 0.020, 0.035"
)

text = text.replace(
    "global.frame * 0.12",
    "global.frame * 0.08"
)

script.write_text(text)

print("[GhostOS] Eclipse artwork and interface styling generated.")
PY

echo "[GhostOS] Generating new GRUB fonts..."

FONT="$(fc-match -f '%{file}' 'Noto Sans:style=Medium')"

test -f "$FONT"

for SIZE in 16 20 32; do

    grub-mkfont \
        --name="GhostOS" \
        --size="$SIZE" \
        --range=0x20-0x7e \
        --output="branding/grub/obsidian/ghostos-$SIZE.pf2" \
        "$FONT"

done

echo "[GhostOS] Synchronizing GRUB font names..."

python <<'PY'
from pathlib import Path
import re

root = Path("branding/grub/obsidian")
theme = root / "theme.txt"
text = theme.read_text()

for size in (16, 20, 32):

    data = (root / f"ghostos-{size}.pf2").read_bytes()

    # PF2 stores the font name in its NAME section.
    offset = data.index(b"NAME")
    length = int.from_bytes(data[offset+4:offset+8], "big")

    name = data[offset+8:offset+8+length]
    name = name.rstrip(b"\0").decode("ascii")

    text = re.sub(
        rf'"GhostOS [^"]* {size}"',
        f'"{name}"',
        text
    )

theme.write_text(text)

# Keep the font validation aligned with actual generated PF2 metadata.
check = Path("scripts/check-grub-theme.py")
source = check.read_text()

start = source.index('for f in ("GhostOS Regular 16"')
end = source.index("blocks=[]", start)

source = source[:start] + '''
for size in (16, 20, 32):
    data = (theme / f"ghostos-{size}.pf2").read_bytes()
    offset = data.index(b"NAME")
    length = int.from_bytes(data[offset+4:offset+8], "big")
    name = data[offset+8:offset+8+length].rstrip(bytes([0]))
    assert name.decode("ascii") in text
''' + source[end:]

check.write_text(source)
PY

python scripts/sync-profile.py --apply

echo "[GhostOS] Checking theme geometry..."
python scripts/check-grub-theme.py

echo "[GhostOS] Checking source changes..."
git diff --check

echo "[GhostOS] Eclipse source update complete."
echo "[GhostOS] Backup: $BACKUP"
echo "[GhostOS] Review and validate before system-wide installation."
