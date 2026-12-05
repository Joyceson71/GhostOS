#!/usr/bin/env python3
"""Verify timeline bounds, fallback and navigation with mocked compositor calls."""
from pathlib import Path
import json
import runpy
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
m=runpy.run_path(str(root/"tools/ghost-trace"))
err=m["TraceError"]
def reject(fn,*args):
    try:fn(*args)
    except err:pass
    else:raise AssertionError("Expected refusal")
trail=[{"id":2,"at":1700000001000},{"id":1,"at":1700000000000},{"id":2,"at":1699999999000}]
assert m["parse_trail"](json.dumps(trail))==[(r["id"],r["at"]) for r in trail]
for bad in (None,{},[{"id":-1,"at":1}],[{"id":True,"at":1}],[{"id":1,"at":"bad"}],trail*14):
    reject(m["parse_trail"],json.dumps(bad))
spaces=[{"id":1,"name":"1"},{"id":2,"name":"2"},{"id":-99,"name":"special"}]
apps=[{"mapped":True,"class":"kitty","title":"private title","address":"0x12","workspace":{"id":1}},
      {"mapped":True,"class":"firefox","address":"0x34","workspace":{"id":2}},
      {"mapped":True,"class":"bad","address":"invalid","workspace":{"id":2}},
      {"mapped":False,"class":"hidden","address":"0x55","workspace":{"id":2}}]
calls=[]
def fake(args,**kwargs):
    calls.append(args)
    if args==["hyprctl","-j","workspaces"]:return json.dumps(spaces)
    if args==["hyprctl","-j","clients"]:return json.dumps(apps)
    if args[-1]=="traceHistory":return json.dumps(trail)
    if args[-1]=="clearTrace":return "ok\n"
    if args[:2]==["hyprctl","dispatch"]:return "ok\n"
    raise AssertionError(args)
with patch("subprocess.check_output",side_effect=fake):
    visits,ws,visible,recorded=m["snapshot"]()
    assert recorded and len(visits)==3 and ws=={1:"1",2:"2"}
    assert visible==[(1,"kitty","0x12"),(2,"firefox","0x34")]
    assert "private title" not in str(visible)
    m["activate_workspace"](1)
    assert calls[-1]==["hyprctl","dispatch","workspace","1"]
    reject(m["activate_workspace"],3)
    reject(m["activate_workspace"],"1; arbitrary")
    m["focus_app"](2,"0x34")
    assert calls[-1]==["hyprctl","dispatch","focuswindow","address:0x34"]
    reject(m["focus_app"],1,"0x34")
    reject(m["focus_app"],2,"0x34; arbitrary")
    m["clear"]()
    assert calls[-1][-1]=="clearTrace"
def fallback(args,**kwargs):
    if args[0]=="qs":raise OSError("not running")
    return fake(args,**kwargs)
with patch("subprocess.check_output",side_effect=fallback):
    visits,ws,visible,recorded=m["snapshot"]()
    assert not recorded and visits==[(1,None),(2,None)]
source=(root/"config/quickshell/ghostos/shell.qml").read_text()
assert "workspaceTrail[0].id !== w.id" in source
assert "concat(workspaceTrail).slice(0, 40)" in source
assert "function traceHistory()" in source and "function clearTrace()" in source
assert 'cmd: ["ghost-trace"]' in source
assert 'bindcmd("CTRL + ALT + J", "ghost-trace")' in (root/"config/hypr/hyprland.lua").read_text()
assert '("ghost-trace",)' in (root/"tools/ghost-command").read_text()
print("GhostTrace fixtures passed: ordered repeated visits, bounds, live fallback, private title exclusion, stale/invalid navigation refusal and integration.")
