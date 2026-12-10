#!/usr/bin/env python3
"""Offline evidence order, identity and incomplete-build rejection."""
from pathlib import Path
import runpy
m=runpy.run_path(str(Path(__file__).with_name("ghostkernel-paired-acceptance.py")))
pins={"kernel":"a"*64,"headers":"b"*64}
count=0
for kind in ("pair","module"):
    markers=m["expected_markers"](kind,pins)
    good=("\n".join(markers)+"\n").encode()
    if kind=="pair":good+=b"Kernel image SHA-256: "+b"c"*64+b"\n"
    assert m["validate"](kind,0,good,pins)==("c"*64 if kind=="pair" else None)
    invalid=[(1,good),(0,good+good),(0,b""),(0,good.replace(b"b"*64,b"d"*64))]
    invalid.extend((0,good.replace(x.encode()+b"\n",b"",1)) for x in markers)
    if kind=="pair":invalid.append((0,good.replace(b"c"*64,b"invalid")))
    for code,output in invalid:
        try:m["validate"](kind,code,output,pins)
        except ValueError:count+=1
        else:raise AssertionError("Invalid acceptance evidence")
print(f"Paired acceptance fixtures passed: two valid, {count} rejected results.")
