#!/usr/bin/env python3
"""Static trust-result regressions; no KVM, real keys or kernel packages."""
import importlib.util
from pathlib import Path

spec=importlib.util.spec_from_file_location("trust",Path(__file__).with_name("ghostkernel-module-trust-lab.py"))
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
markers=[
    b"GHOST_TRUST_UNSIGNED_REJECTED",
    b"GHOST_TRUST_INDEPENDENT_REJECTED",
    b"GHOST_TRUST_BUILTIN_ACCEPTED",
    b"GHOST_TRUST_OK release=7.3.7-arch1-1.1-ghostos",
]
valid=b"\n".join(markers)+b"\n"
assert mod.verify_guest_result(0,valid)==markers
assert mod.verify_guest_result(0,b"boot\r\n"+valid.replace(b"\n",b"\r\n"))==markers
invalid=[
    (1,valid),
    (0,b""),
    (0,b"\n".join(markers[1:])),
    (0,b"\n".join(markers[:1]+markers[2:])),
    (0,b"\n".join(markers[:2]+markers[3:])),
    (0,b"\n".join(markers[:3])),
    (0,b"\n".join(reversed(markers))),
    (0,valid+markers[0]+b"\n"),
    (0,valid+b"GHOST_TRUST_UNKNOWN\n"),
    (0,valid.replace(b"1.1-ghostos",b"1.2-ghostos")),
    (0,valid.replace(markers[0],markers[0]+b" unexpected")),
    (0,b"x"*(1024*1024)+b"\n"+valid),
]
for rc,output in invalid:
    try:
        mod.verify_guest_result(rc,output)
    except ValueError:
        continue
    raise AssertionError("Invalid trust result accepted")
print(f"Trust result fixtures passed: two valid and {len(invalid)} rejected cases.")

release,package,image=mod.candidate(True)
assert release=="7.3.7-arch1-1.2-ghostos"
assert package=="a192526ddfd7d26a203b535185a68adf300ab8123a14088ca7dd9477c840a83f"
assert image=="8605a05fd3a2ff85f9c2a16f8d0943aa0d1b8715e49d87e93e23cb70a7b5557b"
patched=valid.replace(b"1.1-ghostos",b"1.2-ghostos")
assert mod.verify_guest_result(0,patched,release)[-1]==b"GHOST_TRUST_OK release="+release.encode()
try:mod.verify_guest_result(0,valid,release)
except ValueError:pass
else:raise AssertionError("Old trust transcript accepted for patched candidate")
print("Patched candidate pins and cross-release trust controls passed.")
