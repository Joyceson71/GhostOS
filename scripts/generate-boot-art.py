#!/usr/bin/env python3
"""Propagate Luna OS brand assets and regenerate Faithful Witness artwork."""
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
# Generate the current Faithful Witness artwork, never the legacy source art.
runpy.run_path(str(root/"scripts/generate-grub-artwork.py"),run_name="__main__")
print("Luna OS brand assets generated; run sync-profile.py --apply.")
