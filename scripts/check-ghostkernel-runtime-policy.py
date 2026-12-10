#!/usr/bin/env python3
"""Offline runtime policy transcript fixtures."""
from pathlib import Path
import runpy
m=runpy.run_path(str(Path(__file__).with_name("ghostkernel-runtime-policy.py")))
for mode in ("BIOS","UEFI"):
    markers=[("GHOST_POLICY_"+name).encode() for name in m["MARKERS"]]
    markers.append(f"GHOST_POLICY_OK release={m['RELEASE']} mode={mode}".encode())
    good=b"\r\n".join(markers)+b"\r\n"
    assert m["validate"](0,good,mode)==markers
    assert m["validate"](0,b"\x1b[2J\x1b[001;001H"+good,mode)==markers
    for rc,output in ((1,good),(0,b""),(0,good+good),(0,good.replace(markers[0],b"")),(0,good.replace(mode.encode(),b"OTHER")),(0,b"x"*1048576+good),(0,b"\n".join(reversed(markers)))):
        try:m["validate"](rc,output,mode)
        except ValueError:pass
        else:raise AssertionError("Invalid runtime evidence accepted")
    for marker in markers:
        try:m["validate"](0,good.replace(marker+b"\r\n",b"",1),mode)
        except ValueError:pass
        else:raise AssertionError("Missing individual control accepted")
print("Runtime policy fixtures passed: four valid and forty-eight rejected transcripts.")
