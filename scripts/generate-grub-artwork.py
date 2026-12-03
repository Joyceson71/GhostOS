#!/usr/bin/env python3
"""Original, deterministic Obsidian artwork; GRUB owns all interactive text."""
from pathlib import Path
from math import exp, sin, pi
from PIL import Image, ImageDraw

root = Path(__file__).resolve().parents[1]
output = root / "branding/grub/obsidian"
output.mkdir(parents=True, exist_ok=True)
# Work at 960x540 for the light field, then render a full-HD background.
w, h = 960, 540
image = Image.new("RGB", (w, h))
pixels = image.load()
for y in range(h):
    v = y / (h-1)
    for x in range(w):
        u = x / (w-1)
        left = exp(-((u+.08)**2/.08 + (v-.16)**2/.26))
        right = exp(-((u-1.04)**2/.09 + (v-.77)**2/.18))
        bottom = exp(-((u-.5)**2/.40 + (v-1.08)**2/.045))
        shade = 1-.36*exp(-((u-.5)**2/.065 + (v-.49)**2/.21))
        grain = ((x*17+y*31+(x*y)%13)%7-3)*.28
        pixels[x,y] = tuple(max(0,min(255,round((base+a*left+b*right+c*bottom)*shade+grain)))
                            for base,a,b,c in ((9,54,4,15),(12,20,44,15),(25,90,53,35)))
image=image.resize((1920,1080),Image.Resampling.LANCZOS).convert("RGBA")
overlay=Image.new("RGBA",image.size)
d=ImageDraw.Draw(overlay)
# Architectural curved contours, kept away from the central menu.
for i in range(12):
    pts=[(round(-180+260*sin(t*pi*.86)+i*21),
          round(-160+1350*t)) for t in (j/180 for j in range(181))]
    d.line(pts,fill=(143,111,226,max(8,48-i*3)),width=2)
    pts=[(round(2070-290*sin(t*pi*.82)-i*23),
          round(-160+1350*t)) for t in (j/180 for j in range(181))]
    d.line(pts,fill=(74,191,210,max(8,44-i*3)),width=2)
# A subtle perimeter, not a baked-in menu or logo.
d.rounded_rectangle((25,25,1894,1054),radius=22,outline=(136,155,206,42),width=2)
for x in (38,1881):
    for y in (38,1041):
        d.ellipse((x-2,y-2,x+2,y+2),fill=(145,194,224,115))
image=Image.alpha_composite(image,overlay).convert("RGB")
# Half-resolution indexed source: preserve the artwork while reducing decode
# work and disk reads. Keep 8-bit palette indices for GRUB's PNG reader.
# Use an explicit 2x2 box average to reproduce the compact asset's pixels.
small=bytearray()
raw=image.tobytes()
for y in range(540):
    for x in range(960):
        p=(2*y*1920+2*x)*3
        for k in range(3):
            q=p+k
            small.append((raw[q]+raw[q+3]+raw[q+5760]+raw[q+5763]+2)//4)
for step in range(1,33):
    palette=[]
    lookup={}
    indices=bytearray()
    for p in range(0,len(small),3):
        color=tuple(min(255,((v+step//2)//step)*step) for v in small[p:p+3])
        if color not in lookup:
            if len(lookup)==256:
                break
            lookup[color]=len(lookup)
            palette.extend(color)
        indices.append(lookup[color])
    if len(indices)==960*540:
        break
else:
    raise RuntimeError("Unable to construct a compact palette")
compact=Image.frombytes("P",(960,540),bytes(indices))
compact.putpalette(palette+[0]*(768-len(palette)))
compact.save(output/"background.png",optimize=True,bits=8)
# Stretch-safe styled boxes: selected row keeps 2px vertical slices.
for name in ("nw","n","ne","w","c","e","sw","s","se"):
    side="w" in name or "e" in name
    tile=Image.new("RGBA",(12 if side else 2,2),(43,38,72,255))
    d=ImageDraw.Draw(tile)
    if "n" in name: d.line((0,0,tile.width-1,0),fill="#A78BFA")
    if "s" in name: d.line((0,1,tile.width-1,1),fill="#7865B0")
    if "w" in name: d.rectangle((0,0,3,1),fill="#B8A1FF")
    if "e" in name: d.line((tile.width-1,0,tile.width-1,1),fill="#7865B0")
    tile.save(output/f"select_{name}.png")
    # Opaque deep obsidian card with restrained metal-like border.
    width=10 if side else 2
    height=8 if ("n" in name or "s" in name) else 2
    tile=Image.new("RGBA",(width,height),(14,19,34,255))
    d=ImageDraw.Draw(tile)
    if "n" in name: d.line((0,0,width-1,0),fill="#56607B")
    if "s" in name: d.line((0,height-1,width-1,height-1),fill="#35415C")
    if "w" in name: d.line((0,0,0,height-1),fill="#414D69")
    if "e" in name: d.line((width-1,0,width-1,height-1),fill="#414D69")
    tile.save(output/f"panel_{name}.png")
    Image.new("RGBA",(2,2),"#252C42").save(output/f"scroll_track_{name}.png")
    Image.new("RGBA",(2,2),"#A78BFA").save(output/f"scroll_thumb_{name}.png")
# Legacy BIOS Syslinux background, without text or GRUB layout.
image.resize((640,480),Image.Resampling.LANCZOS).save(root/"iso/ghostos/syslinux/splash.png")
print("Generated Obsidian Aurora GRUB and Syslinux artwork.")
