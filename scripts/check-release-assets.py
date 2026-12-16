#!/usr/bin/env python3
"""Exercise reconstruction and reject damaged or ambiguous part inventories."""
import hashlib
from pathlib import Path
import runpy
import tempfile
ROOT=Path(__file__).resolve().parents[1]
verify=runpy.run_path(str(ROOT/"scripts/verify-split-iso.py"))["verify"]
sha=lambda b:hashlib.sha256(b).hexdigest()
with tempfile.TemporaryDirectory() as temp:
    d=Path(temp);iso="fixture.iso";data=[b"part one",b"part two"]
    paths=[d/f"{iso}.part-{i:02d}" for i in range(2)]
    for p,b in zip(paths,data):p.write_bytes(b)
    sums=d/"SHA256SUMS";parts=d/"SHA256PARTS"
    sums.write_text(f"{sha(b''.join(data))}  {iso}\n")
    good="".join(f"{sha(b)}  {p.name}\n" for p,b in zip(paths,data))
    parts.write_text(good)
    assert verify(d)==(len(b"".join(data)),sha(b"".join(data)))
    def reject():
        try:verify(d)
        except ValueError:pass
        else:raise AssertionError("Invalid assets accepted")
    paths[0].write_bytes(b"changed");reject();paths[0].write_bytes(data[0])
    parts.write_text("".join(reversed(good.splitlines(keepends=True))));reject();parts.write_text(good)
    extra=d/(iso+".part-02");extra.write_bytes(b"x");reject();extra.unlink()
    paths[1].unlink();paths[1].symlink_to(paths[0]);reject();paths[1].unlink();paths[1].write_bytes(data[1])
    sums.write_text(f"{'0'*64}  {iso}\n");reject()
    assert not list(d.glob(".reconstruct-*"))
print("Split ISO reconstruction, checksum tamper, missing/extra ordering and symlink fixtures passed.")
