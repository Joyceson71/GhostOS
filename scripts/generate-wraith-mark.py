#!/usr/bin/env python3
"""Render Eidolon's face-free spectral mark for the desktop at native size."""
from pathlib import Path
from PIL import Image, ImageDraw

def render():
    # Angular folds surround a hollow hood. No eyes, mouth, or mascot outline.
    # The three trailing folds are intentionally asymmetrical.
    im=Image.new("RGBA",(512,512))
    d=ImageDraw.Draw(im)
    def poly(points,color):
        d.polygon([(x*4,y*4) for x,y in points],fill=color)
    poly([(66,6),(95,22),(112,53),(107,76),(85,92),(103,121),(76,109),(58,125),(40,107),(15,119),(29,91),(17,67),(24,38)],"#363144")
    poly([(66,6),(95,22),(112,53),(88,39),(66,21),(42,38),(32,58),(17,67),(24,38)],"#e3e4ed")
    poly([(66,21),(88,39),(98,61),(82,84),(63,97),(43,84),(32,58),(42,38)],"#121018")
    poly([(17,67),(32,58),(43,84),(63,97),(40,107),(15,119),(29,91)],"#77748d")
    poly([(95,22),(112,53),(107,76),(85,92),(103,121),(76,109),(82,84),(98,61),(88,39)],"#b1a6ca")
    poly([(43,84),(63,97),(82,84),(76,109),(58,125),(40,107)],"#4e495f")
    poly([(24,38),(66,6),(42,38),(32,58),(28,48)],"#f1eff7")
    return im.resize((128,128),Image.Resampling.LANCZOS)

if __name__=="__main__":
    root=Path(__file__).resolve().parents[1]
    for name in ("waybar","quickshell/ghostos"):
        render().save(root/"config"/name/"ghost-logo.png",optimize=True)
