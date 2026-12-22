#!/usr/bin/env python3
"""Regenerate the Faithful Witness boot surfaces from the canonical scene."""
from pathlib import Path
import argparse
from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "branding/boot/faithful-witness.jpg"
GRUB = ROOT / "branding/grub/obsidian"
PLYMOUTH = ROOT / "branding/plymouth/ghostos"
SDDM = ROOT / "branding/sddm/ghostos"

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--grub-only", action="store_true",
                    help="Regenerate GRUB and legacy BIOS assets only")
args = parser.parse_args()

with Image.open(SOURCE) as source:
    original = ImageOps.exif_transpose(source).convert("RGB")

def scene(size):
    image = ImageOps.fit(original, size, Image.Resampling.LANCZOS)
    # Darken the left reading area; the lighthouse remains unobstructed.
    w, h = image.size
    mask = Image.new("L", (w, 1))
    mask.putdata([round(200 * max(0.0, 1 - (x / w) / .78)) for x in range(w)])
    return Image.composite(Image.new("RGB", size, "#101923"), image,
                           mask.resize(size, Image.Resampling.NEAREST))

# GRUB hardware compatibility: standard, non-interlaced 8-bit RGB PNG.
scene((960, 540)).save(GRUB / "background.png", optimize=True)
if not args.grub_only:
    full = scene((1672, 941))
    full.save(PLYMOUTH / "visitor.png", optimize=True)
    full.save(SDDM / "visitor.png", optimize=True)
scene((640, 480)).save(ROOT / "iso/ghostos/syslinux/splash.png", optimize=True)

for name in ("nw", "n", "ne", "w", "c", "e", "sw", "s", "se"):
    side = "w" in name or "e" in name
    tile = Image.new("RGBA", (12 if side else 2, 2), "#EBD4A3")
    d = ImageDraw.Draw(tile)
    if "n" in name:
        d.line((0, 0, tile.width - 1, 0), fill="#FFF0CC")
    if "s" in name:
        d.line((0, 1, tile.width - 1, 1), fill="#B18C54")
    if "w" in name:
        d.rectangle((0, 0, 3, 1), fill="#FFF0CC")
    tile.save(GRUB / f"select_{name}.png")
    w = 10 if side else 2
    h = 8 if "n" in name or "s" in name else 2
    panel = Image.new("RGBA", (w, h), "#101923")
    d = ImageDraw.Draw(panel)
    if "n" in name:
        d.line((0, 0, w - 1, 0), fill="#6B685D")
    if "s" in name:
        d.line((0, h - 1, w - 1, h - 1), fill="#3A4855")
    panel.save(GRUB / f"panel_{name}.png")
    Image.new("RGBA", (2, 2), "#283746").save(GRUB / f"scroll_track_{name}.png")
    Image.new("RGBA", (2, 2), "#EBD4A3").save(GRUB / f"scroll_thumb_{name}.png")

if not args.grub_only:
    Image.new("RGBA", (2, 2), "#33434F").save(PLYMOUTH / "track.png")
    Image.new("RGBA", (2, 2), "#EBD4A3").save(PLYMOUTH / "progress.png")
print("Generated Faithful Witness GRUB, Syslinux, Plymouth and SDDM artwork.")
