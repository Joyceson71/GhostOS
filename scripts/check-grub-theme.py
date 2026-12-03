#!/usr/bin/env python3
"""Check theme asset references, slice dimensions and safe screen geometry."""
from pathlib import Path
import re
from PIL import Image
root=Path(__file__).resolve().parents[1]
theme=root/"branding/grub/obsidian"
text=(theme/"theme.txt").read_text()
with Image.open(theme/"background.png") as img:
    assert img.size==(960,540) and img.mode=="P"
    assert len(img.getcolors(256))<=256
    img.load()
assert (theme/"background.png").stat().st_size < 200*1024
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
assert [kind for kind,_ in blocks]==["image","label","label","boot_menu","label","progress_bar","label"]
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
assert blocks[3][1]["menu_pixmap_style"]=='"panel_*.png"'
assert blocks[3][1]["selected_item_pixmap_style"]=='"select_*.png"'
assert blocks[3][1]["scrollbar"]=="true"
assert blocks[3][1]["scrollbar_width"]=="8"
assert blocks[3][1]["scrollbar_frame"]=='"scroll_track_*.png"'
assert blocks[3][1]["scrollbar_thumb"]=='"scroll_thumb_*.png"'
assert blocks[5][1]["id"]=='"__timeout__"'
# Keep real boot entries separate from styling and avoid image-baked text.
for target in (root/"iso/ghostos/grub/themes/obsidian",root/"iso/ghostos/airootfs/usr/share/grub/themes/obsidian"):
    for file in theme.iterdir():
        assert (target/file.name).read_bytes()==file.read_bytes()
print("GRUB theme assets and component bounds verified at six resolutions; visual VM rendering still required.")
