#!/usr/bin/env python3
"""Benchmark marker parsing regression tests; no guest or root required."""
import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location("bench",Path(__file__).with_name("ghostkernel-benchmark.py"))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
release=m.EXPECTED["ghost"]
good=("GHOST_BENCH release="+release+" syscall_ns=20000000\r\n").encode()
assert m.parse(good,release)==20000000
for bad in (b"",good+good,good.replace(b"20000000",b"0"),good.replace(b"20000000",b"NaN"),
            good.replace(release.encode(),m.EXPECTED["stock"].encode())):
    try:m.parse(bad,release)
    except ValueError:pass
    else:raise AssertionError("Invalid benchmark marker accepted")
print("Benchmark parser fixtures passed: valid result and five rejected cases.")
