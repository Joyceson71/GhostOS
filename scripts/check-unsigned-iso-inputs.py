#!/usr/bin/env python3
"""Read-only pre-signing inventory check. Never treats unsigned inputs as release-ready."""
from pathlib import Path
import hashlib
import subprocess
import sys
import re

ROOT=Path(__file__).resolve().parents[1]
def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()
def extract(package,name):
    return subprocess.check_output(["bsdtar","-xOf",str(package),name])
def fields(package,member):
    result={}
    for line in extract(package,member).decode().splitlines():
        if " = " in line:
            key,value=line.split(" = ",1)
            result.setdefault(key,[]).append(value)
    return result
def verify(directory):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Expected regular package directory")
    expected={"calamares":"x86_64","ghostctl":"any","ghostos-memory":"any","linux-ghostos":"x86_64"}
    packages={}
    for path in sorted(directory.glob("*.pkg.tar.zst")):
        if path.is_symlink() or not path.is_file():
            raise ValueError("Invalid package path")
        meta=fields(path,".PKGINFO")
        names=meta.get("pkgname",[])
        if len(names)!=1 or names[0] not in expected or names[0] in packages:
            raise ValueError("Unexpected or duplicate package: "+path.name)
        name=names[0]
        if name=="linux-ghostos":
            # This exact candidate has already passed the full development package tests.
            if path.name!="linux-ghostos-7.3.7.arch1-1.1-x86_64.pkg.tar.zst" or meta.get("pkgver")!=["7.3.7.arch1-1.1"] or meta.get("arch")!=["x86_64"] or digest(path)!="86258e4680666bd06c4a5d9554f660ce16047b48e3225fb21a3e57e31047cac8":
                raise ValueError("GhostKernel does not match the validated candidate")
            packages[name]=path
            continue
        recipe=ROOT/"pkgbuilds"/name/"PKGBUILD"
        source=recipe.read_text()
        version=re.search(r"^pkgver=([^\n]+)$",source,re.M)[1]+"-"+re.search(r"^pkgrel=([^\n]+)$",source,re.M)[1]
        if meta.get("pkgver")!=[version] or meta.get("arch")!=[expected[name]]:
            raise ValueError("Wrong version or architecture: "+name)
        if path.name!=f"{name}-{version}-{expected[name]}.pkg.tar.zst":
            raise ValueError("Wrong filename: "+path.name)
        if name=="calamares":
            build=fields(path,".BUILDINFO")
            if build.get("pkgbuild_sha256sum")!=[digest(recipe)]:
                raise ValueError("Calamares recipe hash mismatch")
        elif name=="ghostctl":
            for tool in ("ghostctl","ghost-fs","ghost-security","ghost-boot","ghost"):
                if extract(path,"usr/bin/"+tool)!=(ROOT/"tools"/tool).read_bytes():
                    raise ValueError("Stale package member: "+tool)
        else:
            if extract(path,"usr/lib/systemd/zram-generator.conf.d/50-ghostos.conf")!=(ROOT/"pkgbuilds/ghostos-memory/50-ghostos.conf").read_bytes():
                raise ValueError("Stale memory configuration")
        packages[name]=path
    if set(packages)!=set(expected):
        raise ValueError("Exactly four ISO input packages required, including the pinned GhostKernel")
    return packages
if __name__=="__main__":
    try:
        packages=verify(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/"repo/x86_64")
        for name,path in sorted(packages.items()):
            print("VERIFIED",name,digest(path),path.name)
        print("Unsigned input consistency passed. Project signatures, signed database and runtime testing still required.")
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as exc:
        print("BLOCKED:",exc,file=sys.stderr);sys.exit(1)
