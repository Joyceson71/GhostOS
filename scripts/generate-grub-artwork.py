#!/usr/bin/env python3
"""Generate minimal GhostGRUB assets. Layout and text belong to GRUB, not PNGs."""
from pathlib import Path
from PIL import Image, ImageDraw

root = Path(__file__).resolve().parents[1]
output = root / "branding/grub/obsidian"
output.mkdir(parents=True, exist_ok=True)

# No baked-in logo or menu panel: those used to drift at different resolutions.
W, H = 1920, 1080
image = Image.new("RGB", (W, H))
draw = ImageDraw.Draw(image)
for y in range(H):
    t = y / (H - 1)
    color = (int(9 + 7*t), int(15 + 9*t), int(25 + 12*t))
    draw.line((0, y, W, y), fill=color)
# Restrained accent at the edges, clear center for the real menu.
for x in (0, W - 1):
    draw.line((x, 0, x, H), fill="#25455A", width=4)
image.save(output / "background.png", optimize=True)

# Vertical slices are 2px; horizontal sides add a 12px text inset.
# Old 16px top and bottom slices exceeded the selected row height.
for name in ("nw", "n", "ne", "w", "c", "e", "sw", "s", "se"):
    w = 12 if "w" in name or "e" in name else 2
    tile = Image.new("RGBA", (w, 2), (32, 64, 82, 255))
    d = ImageDraw.Draw(tile)
    if "n" in name:
        d.line((0, 0, w - 1, 0), fill="#66D9E8")
    if "s" in name:
        d.line((0, 1, w - 1, 1), fill="#66D9E8")
    if "w" in name:
        d.line((0, 0, 0, 1), fill="#66D9E8")
    if "e" in name:
        d.line((w - 1, 0, w - 1, 1), fill="#66D9E8")
    tile.save(output / f"select_{name}.png")

# Syslinux uses a 640x480 background and its own text-based layout.
image.resize((640, 480), Image.Resampling.LANCZOS).save(root / "iso/ghostos/syslinux/splash.png")
print("Generated GhostGRUB and Syslinux artwork.")
