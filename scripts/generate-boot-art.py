#!/usr/bin/env python3
"""Generate edition-neutral GhostOS branding without embedded stale version text."""
from pathlib import Path
import shutil
from PIL import Image, ImageDraw

root=Path(__file__).resolve().parents[1]
size=256
scale=4
img=Image.new("RGBA",(size*scale,size*scale),(0,0,0,0))
d=ImageDraw.Draw(img)
def point(x,y): return (x*scale,y*scale)
d.rounded_rectangle((0,0,size*scale-1,size*scale-1),radius=48*scale,fill="#0B1220")
outer=[point(128,24),point(232,128),point(128,232),point(24,128),point(128,24)]
d.line(outer,fill="#66D9E8",width=8*scale,joint="curve")
d.polygon([point(128,72),point(184,128),point(128,184),point(72,128)],fill="#66D9E8")
img=img.resize((size,size),Image.Resampling.LANCZOS)
paths=["branding/sddm/ghostos/logo.png","branding/plymouth/ghostos/logo.png","installer/calamares/branding/ghostos/logo.png"]
for rel in paths:
    img.save(root/rel,optimize=True)
a=root/"iso/ghostos/airootfs"
for src,dst in zip(paths,("usr/share/sddm/themes/ghostos/logo.png","usr/share/plymouth/themes/ghostos/logo.png","etc/calamares/branding/ghostos/logo.png")):
    shutil.copy2(root/src,a/dst)
p=a/"usr/share/pixmaps/ghostos.svg"
p.write_text(p.read_text().replace("#09090B","#0B1220").replace("#A78BFA","#66D9E8"))
# The authoritative GRUB generator also owns the Syslinux background.
import runpy
runpy.run_path(str(root/"scripts/generate-grub-artwork.py"),run_name="__main__")
print("GhostOS brand assets generated.")
