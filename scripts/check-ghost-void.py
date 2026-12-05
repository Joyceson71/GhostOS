#!/usr/bin/env python3
"""Test reversible focus mode without changing a real notification daemon."""
from pathlib import Path
import runpy
import tempfile
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
m=runpy.run_path(str(root/"tools/ghost-void"))
err=m["VoidError"]
def reject(fn,*args):
    try:fn(*args)
    except err:pass
    else:raise AssertionError("Expected failure")
state={"pause":37,"shell":"off","unavailable":False,"reject_hide":False,"reject_pause":False}
def fake(args,**kwargs):
    from subprocess import CompletedProcess
    code=0;out=""
    if args[0]=="dunstctl":
        if args[1]=="get-pause-level":out=str(state["pause"])
        elif args[1]=="set-pause-level":
            if state["reject_pause"]:code=1
            else:state["pause"]=int(args[2])
        else:raise AssertionError(args)
    elif args[0]=="qs":
        if state["unavailable"]:code=1
        elif args[-1]=="voidState":out=state["shell"]
        elif args[-2]=="setVoid":
            if state["reject_hide"] and args[-1]=="on":out="refused"
            else:state["shell"]=args[-1];out="ok"
        else:raise AssertionError(args)
    else:raise AssertionError(args)
    return CompletedProcess(args,code,out,"")
with tempfile.TemporaryDirectory() as tmp,patch("subprocess.run",side_effect=fake):
    path=Path(tmp)/"ghost-void.json"
    assert m["previous"](path) is None
    m["enable"](path)
    assert state["pause"]==100 and state["shell"]=="on" and m["previous"](path)==37
    assert path.stat().st_mode&0o777==0o600
    m["enable"](path)
    assert m["previous"](path)==37
    m["disable"](path)
    assert state["pause"]==37 and state["shell"]=="off" and not path.exists()
    m["disable"](path)
    assert state["pause"]==37
    state["reject_hide"]=True
    reject(m["enable"],path)
    assert state["pause"]==37 and state["shell"]=="off" and not path.exists()
    state["reject_hide"]=False
    m["enable"](path)
    state["reject_pause"]=True
    reject(m["disable"],path)
    assert state["shell"]=="off" and m["previous"](path)==37
    state["reject_pause"]=False
    m["disable"](path)
    assert state["pause"]==37 and not path.exists()
    m["enable"](path)
    state["unavailable"]=True
    m["disable"](path)
    assert state["pause"]==37 and not path.exists()
    reject(m["enable"],path)
    assert state["pause"]==37 and not path.exists()
    state["unavailable"]=False
    state["shell"]="off"
    path.write_text('{"pause_level": 101}');path.chmod(0o600)
    reject(m["previous"],path)
    path.unlink()
    target=Path(tmp)/"target";target.write_text('{"pause_level": 0}');target.chmod(0o600)
    path.symlink_to(target)
    reject(m["previous"],path)
source=(root/"config/quickshell/ghostos/shell.qml").read_text()
assert 'visible: !shell.voidActive' in source
assert 'visible: !shell.voidActive && !!shell.player' in source
assert 'exclusiveZone: shell.voidActive ? 0 : 60' in source
assert 'function setVoid(mode: string)' in source
assert 'if (shell.voidActive) return "focus mode active"' in source
assert 'command: ["ghost-void","state"]' in source
hypr=(root/"config/hypr/hyprland.lua").read_text()
assert 'bindcmd("CTRL + ALT + Z", "ghost-void toggle")' in hypr
assert 'ghost-void off; ghost-shell fallback' in hypr
assert '("ghost-void","on")' in (root/"tools/ghost-command").read_text()
print("GhostVoid fixtures passed: exact pause restoration, idempotence, failure recovery, malformed/symlink state, hide bindings.")
