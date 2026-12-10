#!/usr/bin/env python3
"""Offline validation of NVMe scheduler benchmark evidence."""
import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location("storage",Path(__file__).with_name("ghostkernel-storage-benchmark.py"))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
release=m.PIN["ghost"][0]
rows=[f"GHOST_STORAGE release={release} scheduler={s} write_ns=120000000 read_ns=100000000 sig_enforce=Y\n".encode() for s in m.SCHED]
good=b"".join(rows)+b"GHOST_STORAGE_DONE\n"
assert m.parse(good,release)["none"]=={"write_fsync_ms":120.0,"read_ms":100.0}
assert set(m.parse(good.replace(b"\n",b"\r\n"),release))==set(m.SCHED)
for invalid in (
    b"".join(rows[:-1])+b"GHOST_STORAGE_DONE\n",
    good.replace(b"scheduler=bfq",b"scheduler=none"),
    good.replace(b"scheduler=bfq",b"scheduler=unknown"),
    good.replace(b"sig_enforce=Y",b"sig_enforce=N",1),
    good.replace(b"read_ns=100000000",b"read_ns=0",1),
    good.replace(release.encode(),b"wrong-kernel",1),
    good.replace(b"GHOST_STORAGE_DONE\n",b""),
    good+b"GHOST_STORAGE_DONE\n",
):
    try:m.parse(invalid,release)
    except ValueError:pass
    else:raise AssertionError("Invalid storage evidence accepted")
print("Storage benchmark parser passed: two valid and eight invalid evidence fixtures.")
