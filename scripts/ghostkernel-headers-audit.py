#!/usr/bin/env python3
"""Inspect a finished GhostKernel 1.3 headers archive without extracting it."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import sys
import tarfile

VERSION="7.3.7.arch1-1.3"
RELEASE="7.3.7-arch1-1.3-ghostos"
RECIPE="e9a6923bb95ea604f6fe4915feb2aff8a6912072643e6756a2a40498c7336fad"
PREFIX="usr/lib/modules/"+RELEASE+"/build"
VDSO="usr/lib/modules/"+RELEASE+"/vdso"
VDSO_FILES={VDSO+"/"+n for n in ("vdso64.so","vdsox32.so","vdso32.so")}
CONFIG_SHA="929fe7f6edf916f00b55f8cbe1fafc4ce1c9820919162b48308ee99e4f955035"
LINK="usr/src/linux-ghostos"
METADATA={".PKGINFO",".BUILDINFO",".MTREE"}
REQUIRED={".config","Makefile","Module.symvers","System.map","version","vmlinux",
          "vmlinux.h","include/config/kernel.release","include/generated/autoconf.h",
          "include/generated/utsrelease.h","scripts/mod/modpost","scripts/sign-file",
          "tools/objtool/objtool","tools/bpf/resolve_btfids/resolve_btfids"}
PRIVATE=re.compile(rb"(?m)^-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----\r?$")

def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def fields(data):
    result={}
    for line in data.decode().splitlines():
        if " = " in line and not line.startswith("#"):
            k,v=line.split(" = ",1);result.setdefault(k,[]).append(v)
    return result

def exact(info,wanted):
    for k,v in wanted.items():
        if info.get(k)!=[v]:raise ValueError("Metadata mismatch: "+k)

def member_path(name):
    name=name.rstrip("/")
    if not name or name.startswith("/") or any(x in ("",".","..") for x in name.split("/")):
        raise ValueError("Unsafe archive path")
    return name

def in_tree(name):
    return name==PREFIX or name.startswith(PREFIX+"/")

def private_name(name):
    leaf=PurePosixPath(name).name.lower()
    return leaf.endswith((".pem",".key",".p12",".pfx")) or leaf in {"signing_key","id_rsa","id_ed25519"}

def audit(path,include_buildinfo=False):
    if path.is_symlink() or not path.is_file():raise ValueError("Expected regular finished headers archive")
    before=digest(path)
    seen={};payload={};links={}
    dirs={"usr","usr/lib","usr/lib/modules","usr/lib/modules/"+RELEASE,"usr/src",VDSO}
    total=0
    with tarfile.open(path,"r|zst") as tar:
        for m in tar:
            name=member_path(m.name)
            if name in seen or len(seen)>=150000:raise ValueError("Duplicate or excessive archive members")
            seen[name]=m.type
            if m.mode&0o6000 or private_name(name):raise ValueError("Unsafe permissions or potential private key path: "+name)
            if m.isdir():
                if name not in dirs and not in_tree(name):raise ValueError("Unexpected directory: "+name)
                continue
            if m.issym():
                if not (in_tree(name) or name==LINK) or m.linkname.startswith("/"):
                    raise ValueError("Unexpected symlink")
                target=posixpath.normpath(posixpath.join(posixpath.dirname(name),m.linkname))
                if not in_tree(target) or (name==LINK and target!=PREFIX):
                    raise ValueError("Symlink escapes headers tree")
                links[name]=target
                continue
            if not m.isfile() or not (name in METADATA or (in_tree(name) and name!=PREFIX) or name in VDSO_FILES):
                raise ValueError("Unexpected archive member: "+name)
            if name.endswith((".ko",".ko.zst",".ko.xz",".ko.gz")):raise ValueError("Module binary in headers")
            if m.size>1024**3 or m.size<0:raise ValueError("Member size limit")
            total+=m.size
            if total>4*1024**3:raise ValueError("Archive expanded size limit")
            relative=name.removeprefix(PREFIX+"/")
            capture=name in {".PKGINFO",".BUILDINFO"} or relative in {"version","include/config/kernel.release","include/generated/utsrelease.h",".config"}
            if capture and m.size>4*1024*1024:raise ValueError("Metadata size limit")
            f=tar.extractfile(m);tail=b"";collected=bytearray()
            while chunk:=f.read(1024*1024):
                data=tail+chunk
                if PRIVATE.search(data):raise ValueError("Possible private key material in "+name)
                if capture:collected.extend(chunk)
                tail=data[-256:]
            if capture:payload[name]=bytes(collected)
            if relative in REQUIRED and m.size==0:raise ValueError("Empty required file: "+name)
    for name,target in links.items():
        if target not in seen:raise ValueError("Dangling symlink: "+name)
    for name in seen:
        parent=PurePosixPath(name).parent
        while str(parent)!=".":
            if str(parent) in seen and seen[str(parent)]!=tarfile.DIRTYPE:raise ValueError("Archive member nested beneath non-directory")
            parent=parent.parent
    if any(seen.get(n) not in (tarfile.REGTYPE,tarfile.AREGTYPE) for n in METADATA|VDSO_FILES) or links.get(LINK)!=PREFIX:raise ValueError("Missing package metadata or source link")
    if any(seen.get(PREFIX+"/"+n) not in (tarfile.REGTYPE,tarfile.AREGTYPE) for n in REQUIRED):
        raise ValueError("Missing required build files")
    info=fields(payload[".PKGINFO"]);build=fields(payload[".BUILDINFO"])
    exact(info,{"pkgname":"linux-ghostos-headers","pkgbase":"linux-ghostos","pkgver":VERSION,"arch":"x86_64"})
    exact(build,{"pkgname":"linux-ghostos-headers","pkgbase":"linux-ghostos","pkgver":VERSION,"pkgarch":"x86_64","pkgbuild_sha256sum":RECIPE})
    if [x for x in info.get("depend",[]) if x.startswith("linux-ghostos") ]!=["linux-ghostos="+VERSION]:
        raise ValueError("Missing exact kernel dependency")
    if info.get("replaces") or info.get("conflict") or "LINUX-HEADERS" in info.get("provides",[]):
        raise ValueError("Unexpected replacement/conflict/generic headers provider")
    if any(payload[PREFIX+"/"+n].decode().strip()!=RELEASE for n in ("version","include/config/kernel.release")):
        raise ValueError("Generated kernel release mismatch")
    if payload[PREFIX+"/include/generated/utsrelease.h"].decode().strip()!='#define UTS_RELEASE "'+RELEASE+'"':
        raise ValueError("UTS release mismatch")
    config=payload[PREFIX+"/.config"]
    if hashlib.sha256(config).hexdigest()!=CONFIG_SHA:
        raise ValueError("Unexpected resolved kernel configuration")
    if digest(path)!=before:raise ValueError("Headers package changed")
    result={"package":"linux-ghostos-headers","version":VERSION,"release":RELEASE,"sha256":before,
            "members":len(seen),"expanded_bytes":total,"archive_checks":"pass",
            "note":"Static archive inspection and heuristic private-key checks only; not signature verification, proof of no secrets, matched build provenance or external-module compatibility."}

    if include_buildinfo:result["buildinfo"]=build
    return result

def extract_build_tree(package,lab):
    """Audit a private snapshot, then extract only the build subtree with data filtering."""
    if package.is_symlink() or not package.is_file():
        raise ValueError("Expected trusted local headers archive")
    if not lab.is_dir() or lab.is_symlink() or any(lab.iterdir()):
        raise ValueError("Expected empty private lab")
    if not 0<package.stat().st_size<=4*1024**3:
        raise ValueError("Compressed archive size limit")
    original=digest(package)
    snapshot=lab/"headers.pkg.tar.zst"
    with package.open("rb") as src,snapshot.open("xb") as dst:
        shutil.copyfileobj(src,dst,1024*1024)
    if digest(snapshot)!=original or digest(package)!=original:
        raise ValueError("Headers archive changed during snapshot")
    result=audit(snapshot)
    # data_filter rejects escape paths, unsafe links and special files;
    # audit also excludes unexpected members, private key paths and hardlinks.
    with tarfile.open(snapshot,"r|zst") as tar:
        for member in tar:
            name=member_path(member.name)
            if in_tree(name):
                tar.extract(member,path=lab,filter="data")
    build=lab/PREFIX
    if not build.is_dir() or build.is_symlink() or digest(build/".config")!=CONFIG_SHA:
        raise ValueError("Extracted configuration mismatch")
    if digest(snapshot)!=original or digest(package)!=original:
        raise ValueError("Headers archive changed during extraction")
    snapshot.unlink()
    return build,result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("package",type=Path);a=p.parse_args()
    try:print(json.dumps(audit(a.package),indent=2))
    except (ValueError,OSError,KeyError,UnicodeError,tarfile.TarError) as exc:p.exit(1,"FAIL: "+str(exc)+"\n")
if __name__=="__main__":main()
