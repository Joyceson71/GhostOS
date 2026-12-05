#!/usr/bin/env python3
"""Exercise desktop actions with fake clients, selection, capture and clipboard."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

root=Path(__file__).resolve().parents[1]
action=root/"config/ghostos/desktop-actions.sh"
with tempfile.TemporaryDirectory() as t:
    base=Path(t)
    bin_dir=base/"bin"
    bin_dir.mkdir()
    stub=bin_dir/"mock"
    stub.write_text('''#!/usr/bin/env python3
import json, os, pathlib, sys
name=pathlib.Path(sys.argv[0]).name
mode=os.environ.get("MODE","ok")
log=pathlib.Path(os.environ["MOCK_LOG"])
args=sys.argv[1:]
with log.open("a") as f: f.write(json.dumps([name,*args])+"\\n")
if name=="hyprctl" and args==["-j","clients"]:
 print(os.environ["CLIENTS"])
elif name=="rofi":
 sys.stdin.read()
 if mode=="cancel": sys.exit(1)
 print("1" if "-format" in args else "1 selected")
elif name=="slurp":
 if mode=="cancel": sys.exit(1)
 print("1,2 30x40")
elif name=="xdg-user-dir":
 print(os.environ["PICTURES"])
elif name=="grim":
 if mode=="fail": sys.exit(1)
 pathlib.Path(args[-1]).write_bytes(b"fixture")
elif name=="cliphist":
 if args==["list"]: print("1 selected")
 else: sys.stdin.read(); print("decoded")
elif name=="wl-copy": sys.stdin.read()
''')
    stub.chmod(0o755)
    for name in ("hyprctl","rofi","slurp","xdg-user-dir","grim","cliphist","wl-copy","notify-send","wpctl"):
        (bin_dir/name).symlink_to(stub)
    log=base/"calls.jsonl"
    clients=[{"mapped":True,"address":"0x111","workspace":{"name":"1"},"class":"Term","title":"First"},
             {"mapped":True,"address":"0xabc","workspace":{"name":"2"},"class":"Test","title":"Second\\nTitle"}]
    env=dict(os.environ,PATH=str(bin_dir)+":"+os.environ["PATH"],MOCK_LOG=str(log),PICTURES=str(base/"Pictures"),CLIENTS=json.dumps(clients))
    def run(which,mode="ok",expected=0,**extra):
        log.write_text("")
        p=subprocess.run(["bash",str(action),which],env=dict(env,MODE=mode,**extra),capture_output=True,text=True)
        assert p.returncode==expected,(which,p.stdout,p.stderr,p.returncode)
        return [json.loads(line) for line in log.read_text().splitlines()]
    calls=run("windows")
    assert ["hyprctl","dispatch","focuswindow","address:0xabc"] in calls
    assert not any(c[:2]==["hyprctl","dispatch"] for c in run("windows","cancel"))
    invalid=[*clients[:1],dict(clients[1],address="not-an-address")]
    assert not any(c[:2]==["hyprctl","dispatch"] for c in run("windows",CLIENTS=json.dumps(invalid)))
    assert not any(c[0]=="grim" for c in run("capture-save","cancel"))
    calls=run("capture-save")
    saved=list((base/"Pictures/Screenshots").glob("*.png"))
    assert len(saved)==1 and saved[0].stat().st_mode&0o777==0o600
    run("capture-save","fail",1)
    assert list((base/"Pictures/Screenshots").glob("*.png"))==saved
    assert not any(c[0]=="wl-copy" for c in run("clipboard","cancel"))
    assert any(c[0]=="wl-copy" for c in run("clipboard"))
    assert ["wpctl","set-mute","@DEFAULT_AUDIO_SOURCE@","toggle"] in run("mic-toggle")
print("Desktop actions passed: indexed window focus, cancel safety, screenshot permissions/cleanup, clipboard and microphone.")
