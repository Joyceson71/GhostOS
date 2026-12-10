#!/usr/bin/env python3
"""Synthetic headers archive fixtures; never extract or execute archive content."""
import hashlib
import importlib.util
import io
from pathlib import Path
import tarfile
import tempfile
from unittest.mock import patch

spec=importlib.util.spec_from_file_location("audit",Path(__file__).with_name("ghostkernel-headers-audit.py"))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
config=b"CONFIG_HZ=250\n"
prefix=m.PREFIX+"/"
def reg(n,data=b"fixture"):return (n,tarfile.REGTYPE,data,"")
def link(n,target):return (n,tarfile.SYMTYPE,b"",target)
def directory(n):return (n,tarfile.DIRTYPE,b"","")
info=f"pkgname = linux-ghostos-headers\npkgbase = linux-ghostos\npkgver = {m.VERSION}\narch = x86_64\ndepend = linux-ghostos={m.VERSION}\n".encode()
build=f"pkgname = linux-ghostos-headers\npkgbase = linux-ghostos\npkgver = {m.VERSION}\npkgarch = x86_64\npkgbuild_sha256sum = {m.RECIPE}\n".encode()
entries=[reg(".PKGINFO",info),reg(".BUILDINFO",build),reg(".MTREE"),
         directory(m.PREFIX),link(m.LINK,"../lib/modules/"+m.RELEASE+"/build")]
values={".config":config,"version":(m.RELEASE+"\n").encode(),"include/config/kernel.release":(m.RELEASE+"\n").encode(),"include/generated/utsrelease.h":('#define UTS_RELEASE "'+m.RELEASE+'"\n').encode()}
entries += [reg(prefix+n,values.get(n,b"fixture")) for n in sorted(m.REQUIRED)]
entries += [reg(n) for n in sorted(m.VDSO_FILES)]
def change(name,data):
    return [reg(n,data) if n==name else (n,k,b,l) for n,k,b,l in entries]
def write(path,rows):
    with tarfile.open(path,"w:zst") as t:
        for n,k,b,l in rows:
            x=tarfile.TarInfo(n);x.type=k;x.size=len(b);x.linkname=l;t.addfile(x,io.BytesIO(b))
with tempfile.TemporaryDirectory() as tmp,patch.object(m,"CONFIG_SHA",hashlib.sha256(config).hexdigest()):
    path=Path(tmp)/"fixture.pkg.tar.zst"
    write(path,entries)
    public=m.audit(path)
    assert public["archive_checks"]=="pass" and "buildinfo" not in public
    internal=m.audit(path,include_buildinfo=True)
    assert internal["buildinfo"]==m.fields(build) and internal["sha256"]==public["sha256"]
    lab=Path(tmp)/"extracted";lab.mkdir()
    extracted,report=m.extract_build_tree(path,lab)
    assert extracted==lab/m.PREFIX and (extracted/".config").read_bytes()==config
    assert report["sha256"]==m.digest(path) and not (lab/"headers.pkg.tar.zst").exists()
    assert not (lab/".PKGINFO").exists() and not (lab/m.LINK).exists()
    badlab=Path(tmp)/"bad-extracted";badlab.mkdir()
    write(path,entries+[reg(prefix+"collision"),reg(prefix+"collision/child")])
    try:m.extract_build_tree(path,badlab)
    except ValueError:pass
    else:raise AssertionError("Non-directory parent accepted")
    assert not (badlab/m.PREFIX).exists()
    write(path,entries)
    invalid=(
        entries+[reg("../escape")],
        entries+[reg(prefix+"certs/signing_key.pem")],
        entries+[reg(prefix+"scripts/secret",b"-----BEGIN EC PRIVATE KEY-----\nfixture\n")],
        entries+[link(prefix+"escape","/etc/passwd")],
        entries+[link(prefix+"outside","../../../../../../etc/passwd")],
        entries+[link(prefix+"dangling","absent")],
        entries+[reg(prefix+"module.ko")],
        entries+[reg(".PKGINFO",info)],
        [r for r in entries if r[0]!=prefix+"Module.symvers"],
        [r for r in entries if r[0] not in m.VDSO_FILES],
        change(".PKGINFO",info.replace(m.VERSION.encode(),b"wrong")),
        change(".PKGINFO",info.replace(b"depend = linux-ghostos="+m.VERSION.encode(),b"depend = linux-ghostos")),
        change(".BUILDINFO",build.replace(m.RECIPE.encode(),b"0"*64)),
        change(prefix+"version",b"wrong\n"),
        change(prefix+".config",b"CONFIG_HZ=1000\n"),
        change(prefix+"Module.symvers",b""),
    )
    for rows in invalid:
        write(path,rows)
        try:m.audit(path)
        except ValueError:pass
        else:raise AssertionError("Invalid headers archive accepted")
print(f"Headers audit fixtures passed: one valid and {len(invalid)} rejected archives.")
