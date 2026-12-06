#!/usr/bin/env python3
"""Install six validated wallpaper files without replacing the bundled library."""
from pathlib import Path
from PIL import Image
import os, sys, zipfile, tempfile, shutil
names={"haunt","spectre-core","obsidian-ritual","luna-drift","corpsefield","celestial-phantom"}
source=Path(sys.argv[1]).expanduser() if len(sys.argv)>1 else Path.home()/"Downloads/ghostos-concept-wallpapers.zip"
dest=Path(os.environ.get("XDG_DATA_HOME",Path.home()/".local/share"))/"ghostos/concept-wallpapers"
dest.parent.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory(prefix=".concept-wallpapers-",dir=dest.parent) as tmp:
    stage=Path(tmp)
    with zipfile.ZipFile(source) as z:
        expected={n+".png" for n in names}
        if set(z.namelist()) != expected or len(z.infolist())!=6:
            raise SystemExit("Expected exactly the six GhostOS concept PNGs.")
        for info in z.infolist():
            if info.file_size>12*1024*1024:
                raise SystemExit("Wallpaper exceeds size limit.")
            path=stage/info.filename
            path.write_bytes(z.read(info))
            with Image.open(path) as im:
                if im.format!="PNG" or im.size!=(1920,1080):
                    raise SystemExit("Expected 1920x1080 PNG: "+info.filename)
                im.verify()
    dest.mkdir(exist_ok=True)
    for name in expected:
        os.replace(stage/name,dest/name)
print("Installed all six concept wallpapers in",dest)
