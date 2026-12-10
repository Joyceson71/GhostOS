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

releases,hashes=m.image_pins(True)
assert releases["ghost"]=="7.3.7-arch1-1.2-ghostos"
assert hashes["ghost"]=="8605a05fd3a2ff85f9c2a16f8d0943aa0d1b8715e49d87e93e23cb70a7b5557b"
assert hashes["stock"]==m.HASHES["stock"]
assert m.image_pins()==(m.EXPECTED,m.HASHES)
patched=good.replace(release.encode(),releases["ghost"].encode())
assert m.parse(patched,releases["ghost"])==20000000
try:m.parse(patched,release)
except ValueError:pass
else:raise AssertionError("Cross-version result accepted")
print("Pinned 1.2 syscall benchmark identity fixtures passed.")
