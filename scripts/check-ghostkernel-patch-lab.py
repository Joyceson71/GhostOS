#!/usr/bin/env python3
"""Offline integrity checks for the isolated experimental kernel patch queue."""
import hashlib
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
QUEUE=ROOT/"kernel/patches"
NAME="0001-ghostos-expose-configured-tick-hz.patch"
EXPECTED="015c49595602fb2bf8e398272e102e7791f2c3fb1ddad326f74a084618d11d16"

def verify(data):
    if hashlib.sha256(data).hexdigest()!=EXPECTED:
        raise ValueError("Unreviewed GhostKernel patch")
    files=subprocess.check_output(["git","apply","--numstat","-"],input=data,cwd=ROOT)
    paths={line.split(b"\t",2)[2] for line in files.splitlines()}
    if paths!={b"kernel/ksysfs.c",b"Documentation/ABI/testing/sysfs-kernel-ghostos"}:
        raise ValueError("Unexpected patch scope")

p=QUEUE/NAME
assert p.is_file() and not p.is_symlink()
assert {f.name for f in QUEUE.glob("*.patch")}=={NAME}
data=p.read_bytes()
verify(data)
for changed in (data+b"\n",data.replace(b"CONFIG_HZ",b"USER_HZ"),b""):
    try:verify(changed)
    except ValueError:pass
    else:raise AssertionError("Modified patch accepted")
assert EXPECTED in (ROOT/"scripts/ghostkernel-patch-lab.sh").read_text()
print("Experimental source patch: pinned digest, two-file scope and tamper rejection passed.")
