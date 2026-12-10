#!/usr/bin/env python3
"""Offline candidate development evidence parser fixtures."""
from pathlib import Path
import runpy
m=runpy.run_path(str(Path(__file__).with_name("ghostkernel-development-evidence.py")))
for name,markers in m["MARKERS"].items():
    good=("\n".join(markers)+"\n").encode()
    m["validate"](name,0,good)
    for code,bad in ((1,good),(0,b""),(0,good+good),(0,good.replace(m["RELEASE"].encode(),b"wrong")),(0,good+b"x"*1048576)):
        try:m["validate"](name,code,bad)
        except ValueError:pass
        else:raise AssertionError("Invalid evidence accepted")
assert "authorized_package_signature" in m["PENDING"]
assert "full_installed_system" in m["PENDING"]
print("Development evidence fixtures passed: three valid and fifteen rejected transcripts.")
