#!/usr/bin/env python3
"""Render a sharp, face-free spectral insignia, not a cartoon mascot."""
from pathlib import Path
from PIL import Image, ImageDraw

root=Path(__file__).resolve().parents[1]
s=4
im=Image.new("RGBA",(128*s,128*s))
d=ImageDraw.Draw(im)
def stroke(points,color,width):
    d.line([(x*s,y*s) for x,y in points],fill=color,width=width*s,joint="curve")
# Three interrupted, tapered facets suggest a hood and a missing presence.
stroke([(13,91),(24,51),(64,9),(104,51),(115,91)],"#e8e5f0",4)
stroke([(27,97),(39,57),(64,31),(89,57),(101,97)],"#a69aba",3)
stroke([(43,92),(64,71),(85,92)],"#e8e5f0",3)
stroke([(28,108),(49,101),(64,118),(79,101),(100,108)],"#77718a",2)
im=im.resize((128,128),Image.Resampling.LANCZOS)
for name in ("waybar","quickshell/ghostos"):
    im.save(root/"config"/name/"ghost-logo.png",optimize=True)
