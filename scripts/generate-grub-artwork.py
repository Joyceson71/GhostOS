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
