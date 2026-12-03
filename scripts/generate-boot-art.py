#!/usr/bin/env python3
"""Propagate the original GhostOS mark, retaining the independent GRUB artwork."""
from pathlib import Path
import shutil
import runpy

root=Path(__file__).resolve().parents[1]
brand=root/"branding/identity"
paths=["branding/sddm/ghostos/logo.png","branding/plymouth/ghostos/logo.png","installer/calamares/branding/ghostos/logo.png"]
for rel in paths:
    shutil.copyfile(brand/"logo.png",root/rel)
a=root/"iso/ghostos/airootfs"
for src,dst in zip(paths,("usr/share/sddm/themes/ghostos/logo.png","usr/share/plymouth/themes/ghostos/logo.png","etc/calamares/branding/ghostos/logo.png")):
    shutil.copyfile(root/src,a/dst)
shutil.copyfile(brand/"logo.svg",a/"usr/share/pixmaps/ghostos.svg")
shutil.copyfile(root/"config/fastfetch/ghostos.txt",a/"usr/share/ghostos/branding/logo.txt")
# The Visitor is independently maintained; do not overwrite working theme art.
if not (root/"branding/visitor/1.png").is_file():
    runpy.run_path(str(root/"scripts/generate-celestial.py"),run_name="__main__")
else:
    print("Retaining Visitor artwork; use prepare-visitor.py for regeneration.")
print("GhostOS brand assets generated; run sync-profile.py --apply.")
