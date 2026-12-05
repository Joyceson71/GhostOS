#!/usr/bin/env python3
"""Render original, static Void artwork and a matching spectral sigil."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
import math
import random

ROOT = Path(__file__).resolve().parents[1]
W, H = 1920, 1080
rng = random.Random(71)
# A dim violet atmosphere, with generous empty space for desktop icons.
im = Image.new("RGB", (W//2, H//2))
pixels = []
for y in range(H//2):
    for x in range(W//2):
        u, v = (x-650)/400, (y-260)/250
        glow = math.exp(-2*(u*u+v*v))
        fog = max(0, math.sin(x*.015+y*.022+math.sin(x*.007)*2))*glow
        n = rng.randrange(3)
        pixels.append((int(4+9*glow+3*fog+n),int(4+6*glow+2*fog+n),int(7+18*glow+6*fog+n)))
im.putdata(pixels)
im = im.resize((W,H), Image.Resampling.BICUBIC).convert("RGBA")

def silhouette(size, origin, scale, color):
    layer = Image.new("RGBA",size)
    d = ImageDraw.Draw(layer)
    ox,oy=origin
    def curve(points):
        out=[]
        for i in range(0,len(points)-1,3):
            a,b,c,e=points[i:i+4]
            for j in range(25):
                t=j/24; s=1-t
                out.append((ox+scale*(s**3*a[0]+3*s*s*t*b[0]+3*s*t*t*c[0]+t**3*e[0]),
                            oy+scale*(s**3*a[1]+3*s*s*t*b[1]+3*s*t*t*c[1]+t**3*e[1])))
        return out
    hood=[(0,0),(-50,5),(-84,68),(-86,117),(-90,161),(-133,210),(-142,270),(-92,231),(-61,246),(-46,302),(-20,262),(8,275),(22,335),(44,265),(76,255),(113,285),(95,208),(83,158),(80,110),(77,50),(36,0),(0,0)]
    face=[(0,49),(-35,50),(-51,80),(-49,111),(-47,151),(-16,168),(0,176),(26,163),(53,146),(51,111),(49,78),(32,50),(0,49)]
    d.polygon(curve(hood),fill=color)
    d.polygon(curve(face),fill=(0,0,0,0))
    return layer

# Faint, faceless presence; no eyes, gore, or cartoon outline.
ghost=silhouette((W,H),(1310,210),2.0,(161,152,199,66))
im=Image.alpha_composite(im,ghost.filter(ImageFilter.GaussianBlur(39)))
im=Image.alpha_composite(im,ghost.filter(ImageFilter.GaussianBlur(5)))
out=ROOT/"branding/wallpapers/void/veil.png"
out.parent.mkdir(parents=True,exist_ok=True)
im.convert("RGB").save(out,optimize=True)
mark=silhouette((512,512),(256,24),1.36,(225,222,239,255))
mark=mark.resize((128,128),Image.Resampling.LANCZOS)
for name in ("waybar","quickshell/ghostos"):
    mark.save(ROOT/"config"/name/"ghost-logo.png",optimize=True)
