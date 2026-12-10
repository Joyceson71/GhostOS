#!/usr/bin/env python3
"""Capture exact build inputs and the resolved package inventory in each ISO.

This is provenance, not a promise that rolling mirrors remain reproducible.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

root=Path(__file__).resolve().parents[1]
repo=root/"repo/x86_64"
def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()

def read_json(path):
    return json.loads(path.read_text())

def snapshot():
    files=[repo/"ghostos.db.tar.gz",repo/"ghostos.db.tar.gz.sig"]
    for path in sorted(repo.glob("*.pkg.tar.zst")):
        files.extend((path,Path(str(path)+".sig")))
    if len(files)!=10:
        raise ValueError("Required signed local packages are missing")
    return {
        "commit":subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip(),
        "profile_packages_sha256":sha(root/"iso/ghostos/packages.x86_64"),
        "custom_repository":{p.name:sha(p) for p in files},
        "builder_versions":subprocess.check_output(
            ["pacman","-Q","archiso","pacman","archlinux-keyring","libisoburn","grub","squashfs-tools"],text=True
        ).splitlines(),
    }

def inventory(iso):
    with tempfile.TemporaryDirectory() as tmp:
        target=Path(tmp)/"packages"
        subprocess.run(["xorriso","-osirrox","on","-indev",str(iso),"-extract",
                        "/arch/pkglist.x86_64.txt",str(target)],check=True,
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        packages={}
        for line in target.read_text().splitlines():
            name,version=line.split()
            if name in packages:
                raise ValueError(f"Duplicate ISO package: {name}")
            packages[name]=version
        if not {"linux","linux-ghostos","calamares","ghostctl","ghostos-memory","zram-generator","grub","hyprland"} <= packages.keys():
            raise ValueError("Incomplete ISO package inventory")
        if packages.get('linux-ghostos')!='7.3.7.arch1-1.1':
            raise ValueError('Wrong GhostKernel package version in ISO')
        return packages

def identity(iso):
    lines=Path(str(iso)+".sha256").read_text().splitlines()
    if len(lines)!=1:
        raise ValueError("Invalid ISO checksum manifest")
    digest,name=lines[0].split()
    if name!=iso.name or not re.fullmatch("[0-9a-f]{64}",digest):
        raise ValueError("Invalid ISO checksum identity")
    commit=Path(str(iso)+".commit").read_text().strip()
    if not re.fullmatch("[0-9a-f]{40}",commit):
        raise ValueError("Invalid ISO source commit")
    return digest,commit

def write_json(path,value):
    path.write_text(json.dumps(value,indent=2,sort_keys=True)+"\n")

def verify(iso):
    digest,commit=identity(iso)
    record=read_json(Path(str(iso)+".build.json"))
    if (record["schema"]!=1 or record["iso"]!=iso.name or
        record["sha256"]!=digest or record["inputs"]["commit"]!=commit):
        raise ValueError("Build provenance is not bound to this ISO and commit")
    if not {"linux","linux-ghostos","calamares","ghostctl","ghostos-memory","zram-generator","grub","hyprland"} <= record["packages"].keys():
        raise ValueError("Incomplete package inventory")
    if record["packages"].get("linux-ghostos")!="7.3.7.arch1-1.1":
        raise ValueError("Wrong GhostKernel package version in provenance")
    print(f"Build provenance matches {commit[:12]} ({len(record['packages'])} installed packages).")
    return record

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["snapshot","finish","verify"])
    parser.add_argument("path",type=Path)
    parser.add_argument("inputs",type=Path,nargs="?")
    args=parser.parse_args()
    try:
        if args.action=="snapshot":
            write_json(args.path,snapshot())
        elif args.action=="finish":
            if args.inputs is None:
                raise ValueError("Build input snapshot required")
            before=read_json(args.inputs)
            if before!=snapshot():
                raise ValueError("Build inputs changed during compilation")
            digest,commit=identity(args.path)
            if before["commit"]!=commit or sha(args.path)!=digest:
                raise ValueError("Compiled ISO identity mismatch")
            packages=inventory(args.path)
            write_json(Path(str(args.path)+".build.json"),{
                "schema":1,"iso":args.path.name,"sha256":digest,
                "recorded_utc":datetime.now(timezone.utc).isoformat(),
                "inputs":before,"packages":packages,
            })
            verify(args.path)
        else:
            verify(args.path)
    except (OSError,ValueError,KeyError,TypeError,subprocess.CalledProcessError) as err:
        parser.exit(1,f"Build provenance: {err}\n")

if __name__=="__main__":
    main()
