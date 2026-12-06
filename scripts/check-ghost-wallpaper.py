#!/usr/bin/env python3
"""Validate the ten-image pack and exercise selection in an isolated home."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from PIL import Image

root = Path(__file__).resolve().parents[1]
library_root = root/"branding/wallpapers"
pack = library_root/"apparitions"
files = sorted(pack.glob("*.png"))
assert len(files)==10
assert {p.name for p in files}=={f"apparition-{n:02}.png" for n in range(1,11)}
assert set(library_root.rglob("*.png"))==set(files), "Unexpected wallpaper assets"
assert len({hashlib.sha256(p.read_bytes()).digest() for p in files})==10
manifest=json.loads((pack/"credits.json").read_text())
entries=manifest["wallpapers"]
assert len(entries)==10 and {e["file"] for e in entries}=={p.name for p in files}
spec=importlib.util.spec_from_file_location("importer",root/"scripts/import-apparitions.py")
importer=importlib.util.module_from_spec(spec)
spec.loader.exec_module(importer)
signatures=[]
for entry in entries:
    p=pack/entry["file"]
    assert hashlib.sha256(p.read_bytes()).hexdigest()==entry["sha256"]
    assert len(entry["source_sha256"])==64
    with Image.open(p) as im:
        assert im.size==(1920,1080) and im.mode=="RGB"
        sig=importer.signature(im)
        assert all((sig^other).bit_count()>=22 for other in signatures)
        signatures.append(sig)
    with Image.open(p) as im:
        im.verify()

with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)
    tools=base/"tools"
    tools.mkdir()
    for name in ("ghost-wallpaper","ghost-render-wallpaper"):
        shutil.copy2(root/"tools"/name,tools/name)
    library=base/"branding/wallpapers"
    for p in files:
        dst=library/"apparitions"/p.name
        dst.parent.mkdir(parents=True,exist_ok=True)
        dst.write_bytes(b"fixture")
    # An old on-disk library must not enter rotation.
    for folder in ("themes","haunted"):
        (library/folder).mkdir()
        (library/folder/"obsolete.png").write_bytes(b"old")
    env=dict(os.environ,XDG_CONFIG_HOME=str(base/"config"),XDG_DATA_HOME=str(base/"data"))
    for key in ("WAYLAND_DISPLAY","XDG_RUNTIME_DIR"):
        env.pop(key,None)
    def run(*args,expected=0):
        r=subprocess.run(["bash",str(tools/"ghost-wallpaper"),*args],env=env,text=True,capture_output=True)
        assert r.returncode==expected,r.stdout+r.stderr
        return r.stdout.strip()
    assert run("transition")=="spectral"
    for mode in ("mist","portal","shadow","dissolve","off","spectral"):
        run("transition",mode)
        assert run("transition")==mode
    run("transition","invalid",expected=2)
    assert run("transition")=="spectral"
    assert set(run("list").splitlines())=={p.name for p in files}
    assert run("default","void")==str(library/"apparitions/apparition-07.png")
    assert run("default","spectre-core")==str(library/"apparitions/apparition-02.png")
    assert run("default","obsidian-ritual")==str(library/"apparitions/apparition-01.png")
    assert run("default","luna-drift")==str(library/"apparitions/apparition-05.png")
    assert run("default","corpsefield")==str(library/"apparitions/apparition-08.png")
    assert run("default","celestial-phantom")==str(library/"apparitions/apparition-03.png")
    assert run("default","obsidian")==str(library/"apparitions/apparition-03.png")
    run("default","../unknown",expected=1)
    run("resolve",expected=1)
    for p in files:
        run("set",p.name)
        assert run("resolve")==str(library/"apparitions"/p.name)
    before=run("resolve")
    for invalid in ("../unknown.png","obsolete.png","apparition-11.png"):
        run("set",invalid,expected=1)
    assert run("resolve")==before
    for _ in range(12):
        before=run("resolve")
        run("random")
        assert run("resolve")!=before
    pref=base/"config/ghostos/wallpaper-override"
    pref.write_text("obsolete.png\n")
    run("resolve",expected=1)
    run("random")
    assert Path(run("resolve")).name!="apparition-07.png"
    for p in files:
        (library/"apparitions"/p.name).unlink()
    run("random",expected=1)
    run("resolve",expected=1)
assert 'bindcmd("ALT + SHIFT + W", "ghost-wallpaper random")' in (root/"config/hypr/hyprland.lua").read_text()
print("Exactly ten distinct Apparitions wallpapers, manifest, selection, stale-library exclusion and shortcut verified.")
