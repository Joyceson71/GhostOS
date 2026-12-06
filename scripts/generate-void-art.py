#!/usr/bin/env python3
"""Derive the desktop's spectral portrait from the bundled cracked-mirror artwork."""
from pathlib import Path
from PIL import Image, ImageOps, ImageEnhance, ImageDraw
import math,random
root=Path(__file__).resolve().parents[1]
src=Image.open(root/"branding/wallpapers/apparitions/apparition-07.png").convert("RGB")
# Focus on the ghost's face, not the surrounding mirror frame.
src=src.crop((1090,90,1730,850)).resize((256,256),Image.Resampling.LANCZOS)
gray=ImageOps.autocontrast(ImageOps.grayscale(src),cutoff=2)
gray=ImageEnhance.Contrast(gray).enhance(1.12)
im=ImageOps.colorize(gray,"#08070b","#ece8e3").convert("RGBA")
mask=Image.new("L",(256,256)); p=mask.load(); g=gray.load()
for y in range(256):
 for x in range(256):
  r=math.sqrt(((x-135)/125)**2+((y-130)/126)**2)
  fade=max(0,min(1,(1-r)*4))
  p[x,y]=int(255*fade*min(1,.28+g[x,y]/95))
im.putalpha(mask)
im=im.resize((128,128),Image.Resampling.LANCZOS)
for name in ("waybar","quickshell/ghostos"):
 im.save(root/"config"/name/"ghost-logo.png",optimize=True)
# Original transparent fractured engraving for the central clock.
art=Image.new("RGBA",(640,144)); d=ImageDraw.Draw(art)
rng=random.Random(73)
for side in (-1,1):
 def coord(x,y):return (320+side*x,y)
 for base in (24,118):
  line=[coord(104,base),coord(145,base+side*3),coord(173,base-4),coord(199,base+6),coord(246,base-2),coord(302,base)]
  d.line(line,fill=(169,159,177,180),width=2)
  for x in (150,199,245):
   y=base
   d.line([coord(x,y),coord(x+9,y+(-1 if base>72 else 1)*rng.randint(12,23)),coord(x+24,y+(-1 if base>72 else 1)*rng.randint(16,27))],fill=(154,141,161,130),width=2)
 for x,y in [(110,72),(270,72),(300,72)]:
  d.polygon([coord(x,y-5),coord(x+5,y),coord(x,y+5),coord(x-5,y)],outline=(193,183,198,180),width=2)
art.save(root/"config/waybar/haunt-engraving.png",optimize=True)
