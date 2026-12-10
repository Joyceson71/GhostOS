#!/usr/bin/env python3
"""Offline security policy regression fixtures."""
from pathlib import Path
import runpy
m=runpy.run_path(str(Path(__file__).with_name("ghostkernel-security-config.py")))
values=m["REQUIRED"]|m["DEFAULTS"]
assert m["verify_policy"](values)["reviewed_defaults"]["MODULE_SIG_FORCE"]=="n"
for key in values:
    for replacement in (None,"unexpected"):
        bad=dict(values)
        if replacement is None:del bad[key]
        else:bad[key]=replacement
        try:m["verify_policy"](bad)
        except ValueError:pass
        else:raise AssertionError("Unexpected policy accepted: "+key)
print(f"Security policy fixtures passed: {len(values)} expected settings, {2*len(values)} rejected mutations.")
