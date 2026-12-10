#!/usr/bin/env python3
"""Offline workload protocol and active-build rejection fixtures."""
from pathlib import Path
import runpy
from unittest.mock import patch
m=runpy.run_path(str(Path(__file__).with_name("luna-workload-profile.py")))
status=m["status_workload"]
profile=m["profile"]
calls=[]
rows={n:{"state":"active","invocation":"a"*32,"cpu_ns":0,"memory_bytes":1024,"memory_peak_bytes":2048,"tasks":1,"installed_tasks_max":budget} for n,budget in profile["BUDGETS"].items()}
def sample():return len(calls)*1000000000,rows
def request(cmd):
    calls.append(cmd)
    return {"service":"ready","memory":"ready"}
report=status(request,sample)
assert calls==["status"]*5 and report["request_count"]==5 and report["performance_qualified"] is False
try:status(lambda _:{"service":"unavailable"},sample)
except ValueError:pass
else:raise AssertionError("Unready service accepted")
with patch.dict(m["inference_workload"].__globals__,{"build_idle":lambda:False}):
    try:m["inference_workload"]()
    except ValueError as exc:assert "Active kernel build" in str(exc)
    else:raise AssertionError("Build-contended benchmark accepted")
print("Luna workload fixtures passed: fixed read-only commands, readiness and active-build rejection.")
