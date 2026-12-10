#!/usr/bin/env python3
"""Offline integrity checks for the isolated experimental kernel patch queue."""
import hashlib
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
QUEUE=ROOT/"kernel/patches"
NAME="0001-ghostos-expose-configured-tick-hz.patch"
EXPECTED="015c49595602fb2bf8e398272e102e7791f2c3fb1ddad326f74a084618d11d16"

def verify(data):
    if hashlib.sha256(data).hexdigest()!=EXPECTED:
        raise ValueError("Unreviewed GhostKernel patch")
    files=subprocess.check_output(["git","apply","--numstat","-"],input=data,cwd=ROOT)
    paths={line.split(b"\t",2)[2] for line in files.splitlines()}
    if paths!={b"kernel/ksysfs.c",b"Documentation/ABI/testing/sysfs-kernel-ghostos"}:
        raise ValueError("Unexpected patch scope")

p=QUEUE/NAME
assert p.is_file() and not p.is_symlink()
assert {f.name for f in QUEUE.glob("*.patch")}=={NAME}
data=p.read_bytes()
verify(data)
for changed in (data+b"\n",data.replace(b"CONFIG_HZ",b"USER_HZ"),b""):
    try:verify(changed)
    except ValueError:pass
    else:raise AssertionError("Modified patch accepted")
assert EXPECTED in (ROOT/"scripts/ghostkernel-patch-lab.sh").read_text()
print("Experimental source patch: pinned digest, two-file scope and tamper rejection passed.")

# Exercise recipe transformation with a synthetic base to keep CI offline.
import importlib.util
from unittest.mock import patch
spec=importlib.util.spec_from_file_location("profile",ROOT/"scripts/ghostkernel-profile.py")
profile=importlib.util.module_from_spec(spec);spec.loader.exec_module(profile)
synthetic="""pkgrel=1.1
pkgdesc='GhostOS experimental Linux (250 Hz)'
source=(
  $url/releases/download/$_srctag/linux-$_srctag.patch.zst{,.sig}
)
b2sums=('a' 'SKIP')
sha256sums=('b' 'SKIP')
    patch -Np1 < "../$src"
[[ $(<version) == *-ghostos ]]
"""
with patch.object(profile,"transform",return_value=synthetic):
    recipe=profile.patched_recipe("fixture",data)
    assert "pkgrel=1.2" in recipe and NAME in recipe
    assert EXPECTED in recipe and hashlib.blake2b(data).hexdigest() in recipe
    assert "7.3.7-arch1-1.2-ghostos" in recipe and "--fuzz=0" in recipe
    assert recipe.count("'SKIP'")==2
    try:profile.patched_recipe("fixture",data+b"\n")
    except ValueError:pass
    else:raise AssertionError("Unreviewed patch accepted")
spec=importlib.util.spec_from_file_location("abi",ROOT/"scripts/ghostkernel-tick-abi-smoke.py")
abi=importlib.util.module_from_spec(spec);spec.loader.exec_module(abi)
for mode in abi.RELEASES:
    abi.validate(abi.marker(mode)+b"\r\n",mode)
    abi.validate(b"\x1b[2J\x1b[001;001H"+abi.marker(mode)+b"\r\n",mode)
    for invalid in (b"",abi.marker(mode)+b"\n"+abi.marker(mode),*(abi.marker(other) for other in abi.RELEASES if other!=mode)):
        try:abi.validate(invalid,mode)
        except ValueError:pass
        else:raise AssertionError("Invalid ABI evidence accepted")
print("Patched recipe and tick ABI evidence fixtures passed.")

# The headers variant must keep a distinct release and exact package dependency.
header_base="""pkgrel=1.2
[[ $(<version) == 7.3.7-arch1-1.2-ghostos ]]
pkgname=("$pkgbase")
  make -j2 all
  optdepends=(
    'linux-firmware: firmware images'
  )
  provides=(LINUX-HEADERS)
"""
with patch.object(profile,"patched_recipe",return_value=header_base):
    headers=profile.headers_recipe("fixture",data)
    assert "pkgrel=1.3" in headers and "7.3.7-arch1-1.3-ghostos" in headers
    assert 'pkgname=("$pkgbase" "$pkgbase-headers")' in headers
    assert 'depends+=("$pkgbase=$pkgver-$pkgrel")' in headers
    assert 'provides=(LINUX-HEADERS)' not in headers
    assert 'make -j2 -C tools/bpf/bpftool vmlinux.h feature-clang-bpf-co-re=1' in headers
    assert "$pkgbase-headers: headers and scripts" in headers
    assert "7.3.7-arch1-1.2-ghostos" not in headers
with patch.object(profile,"patched_recipe",return_value=header_base.replace("  make -j2 all\n","")):
    try:profile.headers_recipe("fixture",data)
    except ValueError:pass
    else:raise AssertionError("Missing build marker accepted")
print("Versioned headers recipe fixtures passed.")
