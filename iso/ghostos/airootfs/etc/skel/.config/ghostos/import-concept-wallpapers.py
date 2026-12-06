#!/usr/bin/env python3
"""Import the six scenes plus optional original concept-board ornament crops."""
from pathlib import Path
from PIL import Image
import os, sys, zipfile, tempfile
names={"haunt","spectre-core","obsidian-ritual","luna-drift","corpsefield","celestial-phantom"}
source=Path(sys.argv[1]).expanduser() if len(sys.argv)>1 else Path.home()/"Downloads/ghostos-reference-pack.zip"
dest=Path(os.environ.get("XDG_DATA_HOME",Path.home()/".local/share"))/"ghostos/concept-wallpapers"
config=Path(os.environ.get("XDG_CONFIG_HOME",Path.home()/".config"))
art=config/"waybar/reference-art"
wallpapers={n+".png":(1920,1080) for n in names}
ornaments={}
for n in names:
    for suffix,size in (("",(128,128)),("-clock",(480,120)),("-sidebar",(144,688)),("-widget",(400,360))):
        ornaments["art/"+n+suffix+".png"]=size
expected={**wallpapers,**ornaments}
dest.parent.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory(prefix=".concept-wallpapers-",dir=dest.parent) as tmp:
    stage=Path(tmp)
    with zipfile.ZipFile(source) as z:
        keys=set(z.namelist())
        if keys not in (set(wallpapers),set(expected)) or len(z.infolist())!=len(keys):
            raise SystemExit("Expected exactly the six concept wallpapers, with or without the matching art assets.")
        for info in z.infolist():
            if info.file_size>12*1024*1024:
                raise SystemExit("Asset exceeds size limit.")
            path=stage/info.filename
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(z.read(info))
            with Image.open(path) as im:
                if im.format!="PNG" or im.size!=expected[info.filename]:
                    raise SystemExit("Invalid PNG dimensions: "+info.filename)
                im.verify()
    dest.mkdir(exist_ok=True)
    for name in wallpapers:
        os.replace(stage/name,dest/name)
    if keys==set(expected):
        art.mkdir(parents=True,exist_ok=True)
        for name in ornaments:
            os.replace(stage/name,art/Path(name).name)
print("Installed six wallpapers"+(" and 24 original-reference UI ornaments." if keys==set(expected) else "."))
