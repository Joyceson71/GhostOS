#!/usr/bin/env python3
"""Exercise dynamic palettes and renderer selection without changing a live desktop."""
import json, os, shutil, subprocess, tempfile, re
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
        assert (config/"ghostos/active-theme").read_text().strip()=="luna-drift"
        assert palette["accent"] in (config/"kitty/ghost-theme.conf").read_text()
        bar=(config/"waybar/style.css").read_text()
        assert palette["accent"] in bar
        assert "VOID:" in bar and "#050507" in bar
        assert "0 0 7px "+palette["accent"] in bar
        assert "background: transparent;" in bar.split("/* BEGIN GHOSTTHEME */",1)[1]
        generated=bar.split("/* BEGIN GHOSTTHEME */",1)[1]
        # Popups need opaque surfaces, but bar chrome must stay transparent.
        for selector,body in re.findall(r"([^{}]+)\{([^{}]*)\}",re.sub(r"/\*.*?\*/","",generated,flags=re.S)):
            if re.search(r"background(?:-color)?\s*:\s*#",body):
                assert all(part.strip() in ("tooltip","menu","menuitem:hover") for part in selector.split(",")),selector
        assert palette["accent"] in (config/"rofi/ghost-theme.rasi").read_text()
        assert palette["accent"] in (config/"dunst/dunstrc").read_text()
        assert palette["accent"][1:] in (config/"hypr/modules/theme.lua").read_text()
    assert colors[0]!=colors[1]
    subprocess.run(["bash",str(root/"tools/ghost-theme"),"--prepare",str(config),"reset"],check=True)
    assert not (config/"ghostos/wallpaper-palette.json").exists()
    # Exercise the display-sized cache against a fake monitor, not the live session.
    bin_dir=base/"monitor-bin"
    bin_dir.mkdir()
    monitor=bin_dir/"hyprctl"
    monitor.write_text('#!/bin/bash\nprintf "%s\\n" "$MONITORS"\n')
    monitor.chmod(0o755)
    large=base/"large.png"
    Image.new("RGB",(2400,1600),(30,80,180)).save(large)
    m={"width":800,"height":600,"transform":0,"disabled":False}
    cache_env=dict(os.environ,PATH=str(bin_dir)+":"+os.environ["PATH"],
                   XDG_CACHE_HOME=str(base/"cache"),HYPRLAND_INSTANCE_SIGNATURE="fixture",MONITORS=json.dumps([m]))
    def cached(**overrides):
        return Path(subprocess.check_output([str(root/"tools/ghost-wallpaper-cache"),str(large)],
                        env=dict(cache_env,**overrides),text=True).strip())
    first=cached()
    assert first!=large and first.is_file()
    with Image.open(first) as im:
        assert im.size==(800,600)
    stamp=first.stat().st_mtime_ns
    assert cached()==first and first.stat().st_mtime_ns==stamp
    assert cached(MONITORS=json.dumps([m,m]))==large
    assert cached(HYPRLAND_INSTANCE_SIGNATURE="")==large
    assert cached(MONITORS=json.dumps([dict(m,transform=1)]))!=first
    # Cache retention evicts derived images, never the active or original wallpaper.
    import time
    old=[]
    for n in range(18):
        item=first.parent/(f"{n:064x}"+".png")
        item.write_bytes(b"fixture")
        os.utime(item,(1+n,1+n))
        old.append(item)
    assert cached(GHOST_WALLPAPER_ACTIVE=str(old[0]))==first
    assert first.is_file() and large.is_file() and old[0].is_file()
    assert len(list(first.parent.glob("*.png")))<=13
    # Fake awww to verify no restart on an existing daemon and ordering.
    bin_dir=base/"bin"
    bin_dir.mkdir()
    log=base/"events"
    for name,body in {
        "awww": '#!/bin/bash\nprintf "awww %s\\n" "$*" >> "$EVENTS"\nif [[ "$1" == query ]]; then test -e "$READY" && { if [[ -n "${CURRENT_WALL:-}" ]]; then echo ": fixture: currently displaying: image: $CURRENT_WALL"; fi; }; elif [[ "$1" == img ]]; then test "${FAIL_IMG:-0}" = 0; fi\n',
        "awww-daemon": '#!/bin/bash\necho daemon >> "$EVENTS"\ntouch "$READY"\n',
    }.items():
        p=bin_dir/name
        p.write_text(body)
        p.chmod(0o755)
    env=dict(os.environ,PATH=str(bin_dir)+":"+os.environ["PATH"],WAYLAND_DISPLAY="fixture",XDG_RUNTIME_DIR=tmp,EVENTS=str(log),READY=str(base/"ready"))
    env.pop("HYPRLAND_INSTANCE_SIGNATURE",None)
    env["XDG_CONFIG_HOME"]=str(config)
    render=[str(root/"tools/ghost-render-wallpaper"),str(img)]
    # Stub the live renderer even when Quickshell is installed on the host.
    # Exercise the IPC priority without launching a real compositor client.
    qs = bin_dir / "qs"
    qs.write_text('#!/bin/bash\nprintf "qs %s\\n" "$*" >> "$EVENTS"\n[[ "$1" == ipc ]]\n')
    qs.chmod(0o755)
    live_config = config / "quickshell/luna-wallpaper"
    assert (live_config / "shell.qml").is_file()
    subprocess.run(render, env=env, check=True)
    requests = log.read_text().splitlines()
    expected = f"qs ipc -p {live_config} call wallpaper select {img}"
    assert requests and all(request == expected for request in requests), requests
    assert not (base / "ready").exists(), "Live IPC must not start the fallback daemon"
    # Disable live rendering only in this temporary config to exercise the
    # fallback independently of the installed host programs.
    (live_config / "shell.qml").unlink()
    log.write_text("")
    # A real disposable process with the expected comm name tests scoped retirement.
    sleeper=bin_dir/"swaybg"
    shutil.copy2(shutil.which("sleep"),sleeper)
    local=subprocess.Popen([str(sleeper),"60"],env=env)
    foreign=subprocess.Popen([str(sleeper),"60"],env=dict(env,WAYLAND_DISPLAY="foreign"))
    try:
        subprocess.run(render,env=env,check=True)
        assert local.wait(timeout=4)!=0 and foreign.poll() is None
    finally:
        for process in (local,foreign):
            if process.poll() is None:process.terminate();process.wait(timeout=4)
    lines=log.read_text().splitlines()
    assert "daemon" in lines
    assert any("--transition-type none" in s for s in lines)
    log.write_text("")
    subprocess.run(render,env=env,check=True)
    lines=log.read_text().splitlines()
    assert "daemon" not in lines
    assert any("--transition-type fade" in s and "--transition-duration 1.8" in s and "--transition-fps 45" in s for s in lines)
    for effect in ("wave","grow","outer","wipe","fade"):
        log.write_text("")
        subprocess.run(render,env=env,check=True)
        assert "--transition-type "+effect+" " in log.read_text()
        assert "daemon" not in log.read_text()
    log.write_text("")
    subprocess.run(render,env=dict(env,CURRENT_WALL=str(img)),check=True)
    assert not any(line.startswith("awww img ") for line in log.read_text().splitlines())
    (config/"ghostos/performance-mode").write_text("auto\n")
    (config/"ghostos/performance-effective").write_text("lightweight\n")
    (config/"ghostos/phantom-motion").write_text("auto\n")
    state=next(base.glob("ghost-wallpaper-effect-*"))
    before=state.read_bytes()
    log.write_text("")
    subprocess.run(render,env=env,check=True)
    assert "--transition-type none" in log.read_text()
    assert state.read_bytes()==before
    (config/"ghostos/phantom-motion").write_text("on\n")
    log.write_text("")
    subprocess.run(render,env=env,check=True)
    assert "--transition-fps 30" in log.read_text()
    assert "--transition-duration 1.15" in log.read_text()
    for mode,effect in (("mist","wave"),("portal","grow"),("shadow","outer"),("eclipse","wipe"),("dissolve","fade"),("off","none"),("invalid","fade")):
        (config/"ghostos/wallpaper-transition").write_text(mode+"\n")
        log.write_text("")
        subprocess.run(render,env=env,check=True)
        assert "--transition-type "+effect+" " in log.read_text()
    (config/"ghostos/performance-mode").write_text("balanced\n")
    (config/"ghostos/phantom-motion").write_text("off\n")
    (config/"ghostos/wallpaper-transition").write_text("eclipse\n")
    before=state.read_bytes()
    log.write_text("")
    subprocess.run(render,env=env,check=True)
    assert "--transition-type none" in log.read_text()
    assert state.read_bytes()==before
    (config/"ghostos/phantom-motion").write_text("auto\n")
    (config/"ghostos/wallpaper-transition").write_text("spectral\n")
    log.write_text("")
    local=subprocess.Popen([str(sleeper),"60"],env=env)
    try:
        result=subprocess.run(render,env=dict(env,FAIL_IMG="1"))
        assert result.returncode!=0 and local.poll() is None
    finally:
        if local.poll() is None:local.terminate();local.wait(timeout=4)
print("Dynamic palette contrast and animated renderer ordering passed.")
