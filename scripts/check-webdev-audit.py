#!/usr/bin/env python3
"""Offline validation of npm advisory decisions; no registry access."""
import json
from pathlib import Path
import runpy
root=Path(__file__).resolve().parents[1]
assess=runpy.run_path(str(root/"scripts/audit-webdev.py"))["assess"]
def fixture(severity=None):
    levels={k:0 for k in ("info","low","moderate","high","critical","total")}
    if severity:levels[severity]=1;levels["total"]=1
    return {"metadata":{"vulnerabilities":levels},"vulnerabilities":{"fixture":{"severity":severity}} if severity else {}}
def reject(data,code):
    try:assess(json.dumps(data).encode(),code)
    except (ValueError,KeyError,TypeError):return
    raise AssertionError("Invalid audit response accepted")
for level in (None,"low","moderate","high","critical"):
    blocked=level in ("high","critical")
    report=assess(json.dumps(fixture(level)).encode(),int(blocked))
    assert report["status"]==("blocked" if blocked else "pass")
    reject(fixture(level),int(not blocked))
bad=fixture("high");bad["metadata"]["vulnerabilities"]["high"]=0
reject(bad,0)
bad=fixture("high");bad["vulnerabilities"]={}
reject(bad,1)
reject({"error":{"code":"fixture"}},1)
reject({},0)
print("Web toolkit advisory decision fixtures passed; no online request.")
