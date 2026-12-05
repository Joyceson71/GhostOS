#!/usr/bin/env python3
"""Test the bundled haunted collection and selection in an isolated home."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from PIL import Image
root = Path(__file__).resolve().parents[1]
files = sorted((root/"branding/wallpapers/themes").glob("*.png")) + sorted((root/"branding/wallpapers/haunted").glob("*.png"))
assert len(files)==24
assert len({p.name for p in files})==24
assert len({hashlib.sha256(p.read_bytes()).digest() for p in files})==24
for p in files:
    with Image.open(p) as im:
        assert im.size==(1920,1080) and im.mode=="RGB",p
        im.verify()
with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)
    tools=base/"tools"
    tools.mkdir()
    for name in ("ghost-wallpaper","ghost-render-wallpaper"):
        shutil.copy2(root/"tools"/name,tools/name)
    library=base/"branding/wallpapers"
    for p in files:
        dst=library/p.parent.name/p.name
        dst.parent.mkdir(parents=True,exist_ok=True)
        dst.write_bytes(b"fixture")
    env=dict(os.environ,XDG_CONFIG_HOME=str(base/"config"),XDG_DATA_HOME=str(base/"data"))
    for key in ("WAYLAND_DISPLAY","XDG_RUNTIME_DIR"):
        env.pop(key,None)
    def run(*args,expected=0):
        r=subprocess.run(["bash",str(tools/"ghost-wallpaper"),*args],env=env,text=True,capture_output=True)
        assert r.returncode==expected,r.stdout+r.stderr
        return r.stdout.strip()
    assert set(run("list").splitlines())=={p.name for p in files}
    assert run("default","obsidian")==str(library/"themes/obsidian.png")
    run("default","../unknown",expected=1)
    run("resolve",expected=1)
    for p in files:
        run("set",p.name)
        assert run("resolve")==str(library/p.parent.name/p.name)
    before=run("resolve")
    run("set","../unknown.png",expected=1)
    assert run("resolve")==before
    for _ in range(12):
        before=run("resolve")
        run("random")
        assert run("resolve")!=before
    for p in files:
        (library/p.parent.name/p.name).unlink()
    run("random",expected=1)
    run("resolve",expected=1)
assert 'bindcmd("ALT + SHIFT + W", "ghost-wallpaper random")' in (root/"config/hypr/hyprland.lua").read_text()
print("24 original wallpaper assets, selection, random non-repeat, invalid names and shortcut verified.")
