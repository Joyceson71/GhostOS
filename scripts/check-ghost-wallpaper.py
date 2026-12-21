#!/usr/bin/env python3
"""Verify the six canonical wallpapers and reject all obsolete selections."""
import hashlib,json,os,subprocess,tempfile
from pathlib import Path
from PIL import Image
root=Path(__file__).resolve().parents[1]
names=["luna-drift","faithful-witness","lesser-light","moonlit-refuge","night-of-praise","eternal-light"]
pack=root/"branding/wallpapers/concepts"
files=sorted((root/"branding/wallpapers").rglob("*.png"))
assert set(files)=={pack/(n+".png") for n in names}
assert len({hashlib.sha256(p.read_bytes()).digest() for p in files})==6
for p in files:
    with Image.open(p) as im:
        assert im.size==(2560,1440) and im.format=="PNG"
        im.verify()
with tempfile.TemporaryDirectory() as t:
    env=dict(os.environ,XDG_CONFIG_HOME=t)
    cfg=Path(t)/"ghostos";cfg.mkdir()
    def run(*args,expected=0):
        p=subprocess.run([str(root/"tools/ghost-wallpaper"),*args],env=env,text=True,capture_output=True)
        assert p.returncode==expected,(args,p.stdout,p.stderr)
        return p.stdout.strip()
    assert run("list").splitlines()==[n+".png" for n in names]
    for n in names:
        assert run("default-name",n)==n+".png"
        assert run("default",n)==str(pack/(n+".png"))
        (cfg/"active-theme").write_text(n+"\n")
        assert run("resolve")==str(pack/(n+".png"))
    for n in ("void","obsidian","obsidian-ritual","obsidian-mist","phantom","apparition-07","../unknown"):
        run("default",n,expected=1)
    run("set","apparition-07.png",expected=1)
    assert run("transition")=="spectral"
    for mode in ("mist","portal","shadow","dissolve","eclipse","off","spectral"):
        run("transition",mode);assert run("transition")==mode
    run("transition","invalid",expected=2)
qml=(root/"config/quickshell/ghost-sidebar/shell.qml").read_text()
assert "ghost-dashboard" not in qml and qml.count("PanelWindow {")==1
import runpy
native=runpy.run_path(str(root/"config/ghostos/sidebar.py"))
assert len(native["ACTIONS"])==7
assert all(isinstance(a[2],list) and a[2] for a in native["ACTIONS"])
assert native["DEFAULT"]["key"]=="luna-drift"
source=(root/"config/ghostos/sidebar.py").read_text()
assert 'monitor_directory' in source and 'input_shape_combine_region' in source
assert 'ghost-dashboard' not in source and 'repeat:true' not in source
print("Exactly six matching wallpapers; legacy selections rejected; event-driven sidebar only.")
