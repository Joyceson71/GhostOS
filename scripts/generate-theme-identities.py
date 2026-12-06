#!/usr/bin/env python3
"""Generate lightweight, static identity portraits from the bundled artwork."""
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw, ImageEnhance, ImageFilter
import math
root=Path(__file__).resolve().parents[1]
out=root/"config/waybar/identities"
out.mkdir(parents=True,exist_ok=True)
profiles={
 "haunt":(7,(1090,90,1730,850),"#e8e1da"),
 "spectre-core":(2,(660,70,1390,800),"#c5a5ff"),
 "obsidian-ritual":(1,(540,40,1330,830),"#ec8d83"),
 "luna-drift":(5,(1100,80,1700,680),"#c7b9e7"),
 "corpsefield":(8,(590,20,1390,820),"#e7a29d"),
 "celestial-phantom":(3,(650,60,1370,780),"#b5bcff"),
}
for key,(num,crop,accent) in profiles.items():
 src=Image.open(root/f"branding/wallpapers/apparitions/apparition-{num:02}.png").convert("RGB")
 im=ImageOps.fit(src.crop(crop),(256,256),Image.Resampling.LANCZOS)
 im=ImageOps.colorize(ImageOps.autocontrast(ImageOps.grayscale(im),cutoff=2),"#060508",accent).convert("RGBA")
 mask=Image.new("L",(256,256));p=mask.load()
 for y in range(256):
  for x in range(256):
   r=math.sqrt(((x-128)/125)**2+((y-128)/125)**2)
   p[x,y]=int(255*max(0,min(1,(1-r)*5)))
 im.putalpha(mask)
 if key=="haunt": im=Image.open(root/"config/waybar/ghost-logo.png").convert("RGBA")
 if key=="luna-drift":
  im=Image.new("RGBA",(256,256));d=ImageDraw.Draw(im)
  d.ellipse((30,30,226,226),outline=accent,width=6);d.ellipse((65,22,236,193),fill=(0,0,0,0))
  # Clean crescent mask, transparent negative space.
  m=Image.new("L",(256,256));md=ImageDraw.Draw(m);md.ellipse((28,28,228,228),fill=255);md.ellipse((73,10,235,190),fill=0)
  im=Image.new("RGBA",(256,256),accent);im.putalpha(m)
 im.resize((128,128),Image.Resampling.LANCZOS).save(out/(key+".png"),optimize=True)
 # Theme ornaments are transparent line art around the clock, not a full bar backdrop.
 a=Image.new("RGBA",(480,120));d=ImageDraw.Draw(a)
 if key=="spectre-core":
  d.arc((170,-12,310,132),0,360,fill=accent,width=2)
  for x in (30,60,90,390,420,450):d.line((x,42,x,78),fill=accent,width=2)
 elif key=="obsidian-ritual":
  d.polygon([(240,4),(304,60),(240,116),(176,60)],outline=accent,width=2)
  for x in (55,425):d.polygon([(x,48),(x+12,60),(x,72),(x-12,60)],outline=accent,width=2)
 elif key=="corpsefield":
  for y in (18,102):
   d.line([(8,y),(55,y),(67,y+8),(98,y-4),(133,y),(165,y)],fill=accent,width=2)
   d.line([(315,y),(347,y),(382,y+6),(415,y-5),(472,y)],fill=accent,width=2)
 elif key=="celestial-phantom":
  for x,y,r in [(36,60,5),(88,25,4),(152,77,3),(328,35,4),(389,86,4),(445,60,6)]:
   d.line((x-r,y,x+r,y),fill=accent,width=2);d.line((x,y-r,x,y+r),fill=accent,width=2)
  d.arc((172,5,308,115),185,355,fill=accent,width=2)
 elif key=="luna-drift":
  d.arc((144,8,336,112),15,165,fill=accent,width=2)
 else:
  a=Image.open(root/"config/waybar/haunt-engraving.png").resize((480,120))
 a.save(out/(key+"-clock.png"),optimize=True)
