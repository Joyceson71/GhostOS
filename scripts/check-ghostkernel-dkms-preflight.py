#!/usr/bin/env python3
"""Offline preflight parser tests."""
from pathlib import Path
import runpy
m=runpy.run_path(str(Path(__file__).with_name("ghostkernel-dkms-preflight.py")))
assert m["config_flags"]('CONFIG_MODULE_SIG=y\n# CONFIG_MODULE_SIG_FORCE is not set\n')=={"CONFIG_MODULE_SIG":"y","CONFIG_MODULE_SIG_FORCE":"n"}
try:m["config_flags"]("CONFIG_MODULE_SIG=y\n# CONFIG_MODULE_SIG is not set")
except ValueError:pass
else:raise AssertionError("Duplicate configuration accepted")
for data,expected in ((b"\x07\0\0\0\x01","ENABLED"),(b"\x07\0\0\0\x00","DISABLED"),(b"","UNKNOWN"),(b"\x07\0\0\0\x02","UNKNOWN"),(b"\0"*6,"UNKNOWN")):
    assert m["secure_boot"](data)==expected
print("DKMS preflight configuration and Secure Boot fixtures passed.")
