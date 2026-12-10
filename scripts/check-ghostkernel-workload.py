#!/usr/bin/env python3
"""Offline parser regressions for the workload benchmark."""
import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location("workload",Path(__file__).with_name("ghostkernel-workload-benchmark.py"))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
release=m.PIN["ghost"][0]
marker=("GHOST_WORKLOAD release="+release+" ping_ns=60000 map_ns=123000\n").encode()
log=b"mem auto-init: stack:all(zero), heap alloc:on, heap free:on\n"
assert m.parse(marker,release)==(60000,123000)
assert m.parse(log+marker,release,True)==(60000,123000)
for data,wanted,hard in (
    (b"",release,False),(marker*2,release,False),(marker,m.PIN["stock"][0],False),
    (marker.replace(b"ping_ns=60000",b"ping_ns=0"),release,False),
    (marker.replace(b"map_ns=123000",b"map_ns=-1"),release,False),
    (marker,release,True),
):
    try:m.parse(data,wanted,hard)
    except ValueError:pass
    else:raise AssertionError("Invalid workload evidence accepted")
print("Workload parser fixtures passed: two valid and six rejected cases.")
