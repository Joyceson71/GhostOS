#!/usr/bin/env python3
"""Check theme asset references, slice dimensions and safe screen geometry."""
from pathlib import Path
import re
from PIL import Image
root=Path(__file__).resolve().parents[1]
theme=root/"branding/grub/obsidian"
text=(theme/"theme.txt").read_text()
def check_png_header(data, background=False):
    # PNG IHDR: bit depth, color type, compression, filter, interlace.
    assert data[:16] == b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    assert data[24] == 8, "GRUB needs 8-bit channels; packed palettes are unsafe"
    assert data[25] in ((2,) if background else (2,6)), "GRUB requires RGB/RGBA"
    assert data[26:29] == bytes(3), "Use standard compression/filter, no interlace"

for png in theme.glob("*.png"):
    data=png.read_bytes()
    check_png_header(data, png.name=="background.png")
    with Image.open(png) as img:
        img.verify()

with Image.open(theme/"background.png") as img:
    assert img.size==(960,540) and img.mode=="RGB"
    img.load()
# RGB detail matters more than the obsolete indexed-image byte budget.
assert (theme/"background.png").stat().st_size < 2*1024*1024
# Regression: reject the exact 4-bit indexed IHDR that broke hardware boot.
bad=bytearray((theme/"background.png").read_bytes())
bad[24:26]=bytes((4,3))
try:
    check_png_header(bad, True)
except AssertionError:
    pass
else:
    raise AssertionError("Packed indexed PNG accepted")
for prefix in ("panel","select"):
    for slice in ("nw","n","ne","w","c","e","sw","s","se"):
        with Image.open(theme/f"{prefix}_{slice}.png") as img:
            assert img.mode=="RGBA"
            assert img.size == ((12 if "w" in slice or "e" in slice else 2,2) if prefix=="select" else
                                (10 if "w" in slice or "e" in slice else 2,8 if "n" in slice or "s" in slice else 2))
for prefix in ("scroll_track","scroll_thumb"):
    for slice in ("nw","n","ne","w","c","e","sw","s","se"):
        with Image.open(theme/f"{prefix}_{slice}.png") as img:
            assert img.mode=="RGBA" and img.size==(2,2)
            img.load()

for size in (16, 20, 32):
    data = (theme / f"ghostos-{size}.pf2").read_bytes()
    offset = data.index(b"NAME")
    length = int.from_bytes(data[offset+4:offset+8], "big")
    name = data[offset+8:offset+8+length].rstrip(bytes([0]))
    assert name.decode("ascii") in text
blocks=[]
for kind,body in re.findall(r"\+ (\w+)\s*\{([^}]+)\}",text):
    props=dict(re.findall(r'^\s*(\w+)\s*=\s*(.*?)\s*$',body,re.M))
    blocks.append((kind,props))
assert [kind for kind,_ in blocks]==["label","label","label","boot_menu","label","label"]
def size(value,dimension):
    if "%" in value:
        percent,extra=value.split("%")
        return int(dimension*int(percent)/100)+int(extra or 0)
    return int(value)
for w,h in ((640,480),(800,600),(1024,768),(1366,768),(1920,1080),(2560,1440)):
    last=0
    for kind,p in blocks:
        x,y,ww,hh=(size(p[name],dim) for name,dim in (("left",w),("top",h),("width",w),("height",h)))
        assert 0<=x and x+ww<=w and 0<=y and y+hh<=h,(kind,w,h)
        assert y>=last,(kind,w,h)
        last=y+hh
    menu=blocks[3][1]
    assert int(menu["item_height"])>2*2
assert blocks[3][1]["selected_item_pixmap_style"]=='"select_*.png"'
assert blocks[3][1]["scrollbar"]=="false"
assert blocks[4][1]["id"]=='"__timeout__"'
assert text.count("+ boot_menu")==1
assert "And the light shineth in darkness;" in text
assert "John 1:5 | KJV (excerpt)" in text
# Keep real boot entries separate from styling and avoid image-baked text.
for target in (root/"iso/ghostos/grub/themes/obsidian",root/"iso/ghostos/airootfs/usr/share/grub/themes/obsidian"):
    for file in theme.iterdir():
        assert (target/file.name).read_bytes()==file.read_bytes()
print("GRUB theme assets and component bounds verified at six resolutions; visual VM rendering still required.")
