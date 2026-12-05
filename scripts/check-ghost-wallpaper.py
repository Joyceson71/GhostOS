#!/usr/bin/env python3
"""Test the bundled haunted collection and selection in an isolated home."""
import hashlib
import json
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
manifest=json.loads((root/"branding/wallpapers/credits.json").read_text())
entries=manifest["wallpapers"]
assert len(entries)==24
assert {e["file"] for e in entries}=={str(p.relative_to(root/"branding/wallpapers")) for p in files}
sources=manifest["sources"]
assert len(sources)>=12
for entry in entries:
    source=sources[entry["source"]]
    assert len(source["sha256"])==64 and source["author"] and source["license"]
    assert entry["changes"]
    if "repo_path" in source:
        assert hashlib.sha256((root/source["repo_path"]).read_bytes()).hexdigest()==source["sha256"]
    else:
        assert source["license"].startswith(("CC BY","CC0","Public domain"))
        assert source["page"].startswith("https://commons.wikimedia.org/")
        assert source["license_url"].startswith("https://creativecommons.org/")
assert (root/"branding/wallpapers/CREDITS.md").is_file()

for p in files:
    with Image.open(p) as im:
        assert im.size==(1920,1080) and im.mode=="RGB",p
        im.verify()
extra = root/"branding/wallpapers/apparitions"
if extra.exists():
    pack = json.loads((extra/"credits.json").read_text())
    additional = sorted(extra.glob("*.png"))
    assert len(additional)==10
    assert {p.name for p in additional}=={entry["file"] for entry in pack["wallpapers"]}
    for entry in pack["wallpapers"]:
        p=extra/entry["file"]
        assert hashlib.sha256(p.read_bytes()).hexdigest()==entry["sha256"]
        with Image.open(p) as im:
            assert im.size==(1920,1080) and im.mode=="RGB"
            im.verify()
    files += additional
    assert len({p.name for p in files})==len(files)
    assert len({hashlib.sha256(p.read_bytes()).digest() for p in files})==len(files)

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
    extra_fixture=library/"apparitions"/"fixture-apparition.png"
    extra_fixture.parent.mkdir(exist_ok=True)
    extra_fixture.write_bytes(b"fixture")
    assert extra_fixture.name in run("list").splitlines()
    run("set",extra_fixture.name)
    assert run("resolve")==str(extra_fixture)
    extra_fixture.unlink()
    run("set",files[0].name)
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
print(f"{len(files)} wallpaper assets and source credits, selection, random non-repeat, invalid names and shortcut verified.")
