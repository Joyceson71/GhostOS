#!/usr/bin/env python3
"""Validate conservative user-service resource policies and synchronized ISO units."""
from pathlib import Path
import configparser

ROOT=Path(__file__).resolve().parents[1]
LIMITS={"ghostos-luna":512,"ghostos-luna-ui":256,"ghostos-luna-wake":128}
def validate(text,limit):
    p=configparser.ConfigParser(interpolation=None,strict=True)
    p.optionxform=str
    p.read_string(text)
    service=p["Service"]
    for key,value in {"MemoryAccounting":"yes","TasksAccounting":"yes",
                      "TasksMax":str(limit),"NoNewPrivileges":"true","UMask":"0077"}.items():
        if service.get(key)!=value:raise ValueError("Unexpected service policy: "+key)
    for key in ("MemoryMax","MemoryHigh","MemorySwapMax","CPUQuota","CPUQuotaPeriodSec","IOReadBandwidthMax","IOWriteBandwidthMax","IOWeight"):
        if key in service:raise ValueError("Unmeasured quota: "+key)
for name,limit in LIMITS.items():
    source=ROOT/"installer/systemd/user"/(name+".service")
    overlay=ROOT/"iso/ghostos/airootfs/usr/lib/systemd/user"/source.name
    assert source.read_bytes()==overlay.read_bytes(),name
    text=source.read_text()
    validate(text,limit)
    for bad in (text.replace("TasksMax="+str(limit),"TasksMax=infinity"),
                text.replace("TasksMax="+str(limit),"TasksMax=1"),
                text.replace("MemoryAccounting=yes",""),
                text.replace("TasksAccounting=yes",""),
                text.replace("NoNewPrivileges=true","NoNewPrivileges=false"),
                text.replace("TasksMax="+str(limit),"TasksMax="+str(limit)+"\nMemoryMax=512M"),
                text.replace("TasksMax="+str(limit),"TasksMax="+str(limit)+"\nCPUQuota=20%")):
        try:validate(bad,limit)
        except ValueError:pass
        else:raise AssertionError("Unsafe resource policy accepted")
print("Luna resource policy fixtures passed: three service units and 21 rejected mutations.")
