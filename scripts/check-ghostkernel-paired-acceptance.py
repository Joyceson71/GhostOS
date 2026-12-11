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
    if kind=="pair":good+=b"Kernel image SHA-256: "+b"c"*64+b"\nImage SHA-256: "+b"c"*64+b"\n"
    assert m["validate"](kind,0,good,pins)==("c"*64 if kind=="pair" else None)
    invalid=[(1,good),(0,good+good),(0,b""),(0,good.replace(b"b"*64,b"d"*64))]
    invalid.extend((0,good.replace(x.encode()+b"\n",b"",1)) for x in markers)
    if kind=="pair":
        invalid.extend([(0,good.replace(b"c"*64,b"invalid")),
                        (0,good.replace(b"c"*64,b"d"*64,1)),
                        (0,good+b"GHOSTKERNEL_BOOT_OK release=wrong\n"),
                        (0,good+b"Headers archive passed: "+b"d"*64+b"\n")])
    else:invalid.append((0,good+b"Headers archive SHA-256: "+b"d"*64+b"\n"))
    for code,output in invalid:
        try:m["validate"](kind,code,output,pins)
        except ValueError:count+=1
        else:raise AssertionError("Invalid acceptance evidence")
print(f"Paired acceptance fixtures passed: two valid, {count} rejected results.")

# Local resume logs are evidence only, never clean-build attestation.
markers=m["RESUME_MARKERS"]
raw=("\n".join(markers)+"\n").encode()
assert m["resume_evidence"](raw)["mode"]=="incremental_resume"
assert m["resume_evidence"](raw)["clean_build_verified"] is False
bad=[b"",raw+raw,raw+b"==> ERROR: fixture\n",b"\n".join(x.encode() for x in reversed(markers))]
bad.extend(raw.replace(x.encode()+b"\n",b"",1) for x in markers)
for output in bad:
    try:m["resume_evidence"](output)
    except ValueError:pass
    else:raise AssertionError("Incomplete resume evidence accepted")
import tempfile
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)
    assert m["build_history"](path)=={"mode":"unconfirmed","clean_build_verified":False}
    (path/"resume.log").write_bytes(raw)
    assert m["build_history"](path)==m["resume_evidence"](raw)
print("Resume history fixtures passed: completed, unknown and nine rejected logs.")
