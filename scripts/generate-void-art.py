#!/usr/bin/env python3
"""Reproducible spectral desktop mark: an empty hood, torn fabric and luminous edges."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
import math
root=Path(__file__).resolve().parents[1]
S=4; N=128*S
def pts(a):return [(int(x*S),int(y*S)) for x,y in a]
mask=Image.new("L",(N,N)); d=ImageDraw.Draw(mask)
hood=[(64,5),(51,7),(38,17),(28,32),(23,49),(25,67),(18,88),(8,117),(31,106),(38,122),(53,112),(63,126),(76,111),(92,122),(96,106),(120,117),(110,88),(103,67),(105,49),(100,32),(90,17),(77,7)]
d.polygon(pts(hood),fill=255)
mask=mask.filter(ImageFilter.GaussianBlur(1.0*S))
im=Image.new("RGBA",(N,N))
p=im.load(); m=mask.load()
for y in range(N):
 for x in range(N):
  X,Y=x/S,y/S
  if not m[x,y]:continue
  rim=math.exp(-((abs(X-64)-max(10,38-Y*.12))/6)**2)
  fold=(math.sin(X*.35+Y*.13)+1)/2
  light=min(1,.18+.58*rim+.24*fold)
  p[x,y]=(int(75+156*light),int(67+151*light),int(112+127*light),m[x,y])
d=ImageDraw.Draw(im)
d.ellipse((38*S,24*S,90*S,83*S),fill=(9,7,18,255))
d.polygon(pts([(38,44),(42,31),(53,26),(64,22),(76,26),(86,32),(90,44),(84,67),(76,83),(64,93),(52,83),(44,67)]),fill=(9,7,18,255))
# Two narrow, spectral points within the dark hood, not a smiling face.
d.polygon(pts([(45,52),(58,55),(57,59),(48,58)]),fill=(223,210,255,255))
d.polygon(pts([(83,52),(70,55),(71,59),(80,58)]),fill=(223,210,255,255))
d.line(pts([(24,50),(28,32),(38,17),(51,7),(64,5),(77,7),(90,17),(100,32),(104,50)]),fill=(222,216,240,255),width=2*S)
for a in [[(29,78),(23,99),(15,111)],[(46,84),(39,110)],[(79,84),(91,110)],[(99,78),(105,99),(113,111)]]:
 d.line(pts(a),fill=(177,164,221,230),width=2*S)
glow=Image.new("RGBA",(N,N),(115,82,194,0));glow.putalpha(mask.filter(ImageFilter.GaussianBlur(5*S)).point(lambda v:v//3))
im=Image.alpha_composite(glow,im).resize((128,128),Image.Resampling.LANCZOS)
for name in ("waybar","quickshell/ghostos"):
 im.save(root/"config"/name/"ghost-logo.png",optimize=True)
