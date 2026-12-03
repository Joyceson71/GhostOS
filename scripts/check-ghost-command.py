#!/usr/bin/env python3
"""Verify delegation and argument preservation without invoking sudo."""
from pathlib import Path
import os
import subprocess
import tempfile

root=Path(__file__).resolve().parents[1]
source=(root/"tools/ghost").read_text()
assert source.splitlines()[0]=="#!/bin/sh"
assert [line for line in source.splitlines() if line and not line.startswith("#")]==['exec /usr/bin/sudo "$@"']
with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)
    fake=base/"sudo"
    fake.write_text('#!/bin/sh\nprintf "%s\\0" "$@"\nexit 37\n')
    fake.chmod(0o755)
    wrapper=base/"ghost"
    wrapper.write_text(source.replace("/usr/bin/sudo",str(fake)))
    for args in (["-u","root","printf","a b","","$HOME",";"],["-n","--","true"],["-k"],["-V"]):
        result=subprocess.run(["sh",str(wrapper),*args],capture_output=True)
        assert result.returncode==37
        assert result.stdout==b"".join(os.fsencode(arg)+b"\0" for arg in args)
print("Ghost delegates exact arguments and exit status to sudo; no privilege escalation in fixture.")
