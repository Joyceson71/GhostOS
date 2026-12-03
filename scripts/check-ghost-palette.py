#!/usr/bin/env python3
"""Exercise dynamic palettes and renderer selection without changing a live desktop."""
import json, os, shutil, subprocess, tempfile
from pathlib import Path
from PIL import Image

root=Path(__file__).resolve().parents[1]
def lum(c):
    rgb=[int(c[i:i+2],16)/255 for i in (1,3,5)]
    return sum(w*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4)
               for w,v in zip((.2126,.7152,.0722),rgb))
def contrast(a,b):
    a,b=sorted((lum(a),lum(b)))
    return (b+.05)/(a+.05)
with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)
    config=base/"config"
    shutil.copytree(root/"config",config)
    colors=[]
    for name,value in (("red",(220,30,50)),("blue",(20,60,220)),("gray",(128,128,128)),("black",(0,0,0))):
        img=base/(name+".png")
        Image.new("RGB",(32,32),value).save(img)
        palette=json.loads(subprocess.check_output([str(root/"tools/ghost-palette"),str(img)],text=True))
        colors.append(palette["accent"])
        for bg in ("background","surface"):
            assert contrast(palette["foreground"],palette[bg])>=4.5
            assert contrast(palette["accent"],palette[bg])>=4.5
        subprocess.run(["bash",str(root/"tools/ghost-theme"),"--prepare",str(config),"auto",str(img)],check=True)
        assert json.loads((config/"ghostos/wallpaper-palette.json").read_text())==palette
        assert (config/"ghostos/active-theme").read_text().strip()=="obsidian"
        assert palette["accent"] in (config/"kitty/ghost-theme.conf").read_text()
        assert palette["background"] in (config/"waybar/style.css").read_text()
        assert palette["accent"] in (config/"rofi/ghost-theme.rasi").read_text()
        assert palette["accent"] in (config/"dunst/dunstrc").read_text()
        assert palette["accent"][1:] in (config/"hypr/modules/theme.lua").read_text()
    assert colors[0]!=colors[1]
    subprocess.run(["bash",str(root/"tools/ghost-theme"),"--prepare",str(config),"reset"],check=True)
    assert not (config/"ghostos/wallpaper-palette.json").exists()
    # Fake awww to verify no restart on an existing daemon and ordering.
    bin_dir=base/"bin"
    bin_dir.mkdir()
    log=base/"events"
    for name,body in {
        "awww": '#!/bin/bash\nprintf "awww %s\\n" "$*" >> "$EVENTS"\nif [[ "$1" == query ]]; then test -e "$READY"; elif [[ "$1" == img ]]; then test "${FAIL_IMG:-0}" = 0; fi\n',
        "awww-daemon": '#!/bin/bash\necho daemon >> "$EVENTS"\ntouch "$READY"\n',
        "pkill": '#!/bin/bash\necho "retire $*" >> "$EVENTS"\n',
    }.items():
        p=bin_dir/name
        p.write_text(body)
        p.chmod(0o755)
    env=dict(os.environ,PATH=str(bin_dir)+":"+os.environ["PATH"],WAYLAND_DISPLAY="fixture",XDG_RUNTIME_DIR=tmp,EVENTS=str(log),READY=str(base/"ready"))
    render=[str(root/"tools/ghost-render-wallpaper"),str(img)]
    subprocess.run(render,env=env,check=True)
    lines=log.read_text().splitlines()
    assert "daemon" in lines
    assert next(i for i,s in enumerate(lines) if "--transition-type none" in s)<next(i for i,s in enumerate(lines) if s.startswith("retire"))
    log.write_text("")
    subprocess.run(render,env=env,check=True)
    lines=log.read_text().splitlines()
    assert "daemon" not in lines
    assert any("--transition-type fade" in s and "--transition-duration 0.85" in s for s in lines)
    log.write_text("")
    result=subprocess.run(render,env=dict(env,FAIL_IMG="1"))
    assert result.returncode!=0 and "retire" not in log.read_text()
print("Dynamic palette contrast and animated renderer ordering passed.")
