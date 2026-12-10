#!/usr/bin/env python3
"""Offline firmware lookup regression fixtures."""
from pathlib import Path
import runpy
import tempfile

m=runpy.run_path(str(Path(__file__).with_name("ghostkernel-hardware-audit.py")))
present=m["firmware_present"]
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    (root/"gpu").mkdir()
    for name in ("raw.bin","compressed.bin.zst","legacy.bin.xz"):
        (root/"gpu"/name).write_bytes(b"fixture")
    assert present("gpu/raw.bin",root)
    assert present("gpu/compressed.bin",root)
    assert present("gpu/legacy.bin",root)
    assert present("gpu/*.bin",root)
    assert not present("gpu/absent.bin",root)
    assert not present("gpu",root)
    for name in ("","/etc/passwd","../outside","gpu/../../outside"):
        try:present(name,root)
        except ValueError:pass
        else:raise AssertionError("Unsafe firmware path accepted")
print("Firmware lookup fixtures passed: raw, compressed, wildcard, missing and unsafe paths.")
