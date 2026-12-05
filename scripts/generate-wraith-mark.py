#!/usr/bin/env python3
"""Render the desktop-only Wraith glyph; boot branding remains independent."""
from pathlib import Path
from PIL import Image, ImageDraw

def render():
    # Faceted spectral hood, tapered shroud and an empty, asymmetric face.
    im=Image.new("RGBA",(512,512))
    d=ImageDraw.Draw(im)
    def poly(points,color):
        d.polygon([(x*4,y*4) for x,y in points],fill=color)
    poly([(64,4),(98,21),(116,52),(111,85),(90,120),(72,101),(55,125),(37,103),(12,116),(19,69),(23,32)],"#292337")
    poly([(64,4),(98,21),(116,52),(91,43),(64,19),(39,43),(23,32)],"#e4e4ed")
    poly([(23,32),(39,43),(28,76),(37,103),(12,116),(19,69)],"#9393ab")
    poly([(98,21),(116,52),(111,85),(90,120),(81,92),(96,66),(91,43)],"#8c80ac")
    poly([(64,19),(91,43),(96,66),(77,95),(64,105),(45,89),(31,64),(39,43)],"#15131c")
    poly([(42,54),(58,61),(53,67),(42,63)],"#dddde9")
    poly([(70,61),(87,52),(85,63),(75,67)],"#beb1e4")
    poly([(45,89),(64,105),(77,95),(72,101),(55,125),(37,103)],"#66627c")
    return im.resize((128,128),Image.Resampling.LANCZOS)

if __name__=="__main__":
    root=Path(__file__).resolve().parents[1]
    for name in ("waybar","quickshell/ghostos"):
        render().save(root/"config"/name/"ghost-logo.png",optimize=True)
