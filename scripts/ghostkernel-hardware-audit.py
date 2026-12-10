#!/usr/bin/env python3
"""Read-only loaded-module coverage and declared firmware audit for a private 1.2 tree."""
import argparse
from collections import Counter
import glob
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess

ROOT=Path(__file__).resolve().parents[1]
RELEASE="7.3.7-arch1-1.2-ghostos"
IMAGE_SHA="8605a05fd3a2ff85f9c2a16f8d0943aa0d1b8715e49d87e93e23cb70a7b5557b"
MODULE_NAME=re.compile(r"[A-Za-z0-9_]+")

def command(args):
    return subprocess.run(args,check=True,text=True,capture_output=True,timeout=15).stdout

def firmware_present(name,base):
    path=PurePosixPath(name)
    if not name or path.is_absolute() or ".." in path.parts:
        raise ValueError("Unsafe declared firmware path")
    # Drivers may declare a wildcard and distributions may compress firmware.
    return any(Path(p).is_file() for suffix in ("",".zst",".xz")
               for p in glob.iglob(str(base/name)+suffix))

def audit(root):
    root=root.resolve()
    if not root.is_relative_to(ROOT/"work/ghostkernel") or root.name!="root" or not root.parent.name.startswith("initramfs-patched."):
        raise ValueError("Expected a private candidate module root")
    tree=root/"usr/lib/modules"/RELEASE
    with (tree/"vmlinuz").open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=IMAGE_SHA:raise ValueError("Unexpected candidate image")
    names=sorted({line.split()[0] for line in Path("/proc/modules").read_text().splitlines() if line.split()})
    if not names or any(not MODULE_NAME.fullmatch(n) for n in names):raise ValueError("Invalid loaded module inventory")
    rows=[]
    for name in names:
        row={"module":name}
        try:
            args=["/usr/bin/modinfo","-b",str(root),"-k",RELEASE]
            # modinfo reports the module file, ABI and signer without loading it.
            filename=command(args+["-F","filename",name]).strip()
            if filename=="(builtin)":
                row["status"]="BUILTIN"
            else:
                path=Path(filename).resolve()
                if not path.is_relative_to(tree.resolve()) or not path.is_file():raise ValueError("Module outside candidate tree")
                if not command(args+["-F","vermagic",name]).strip().startswith(RELEASE+" "):raise ValueError("Wrong module ABI")
                if not command(args+["-F","signer",name]).strip():raise ValueError("Missing signer metadata")
                deps=command(["/usr/bin/modprobe","-C","/dev/null","-d",str(root),"-S",RELEASE,"--show-depends","--ignore-install",name])
                if not deps.strip():raise ValueError("Empty dependency resolution")
                for line in deps.splitlines():
                    if line.startswith("builtin "):continue
                    if not line.startswith("insmod "):raise ValueError("Unexpected dependency action")
                    dependency=Path(line.split()[1]).resolve()
                    if not dependency.is_relative_to(tree.resolve()) or not dependency.is_file():raise ValueError("Dependency outside candidate tree")
                row["status"]="METADATA_PASS"
            declared=sorted(set(command(args+["-F","firmware",name]).splitlines()))
            missing=[n for n in declared if not firmware_present(n,Path("/usr/lib/firmware"))]
            row.update(firmware_declared=len(declared),firmware_missing=missing)
        except (OSError,ValueError,subprocess.SubprocessError) as exc:
            row.update(status="FAIL",reason=str(exc))
        rows.append(row)
    return {"release":RELEASE,"running_release":Path("/proc/sys/kernel/osrelease").read_text().strip(),
            "counts":dict(Counter(row["status"] for row in rows)),
            "scope":"Loaded host module names, candidate metadata and dry-run dependency resolution; declared firmware checked against host files. Missing declarations may be for other hardware; presence is not proof of firmware or device operation.",
            "modules":rows}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    a=p.parse_args()
    result=audit(a.root)
    print(json.dumps(result,indent=2))
    return int(bool(result["counts"].get("FAIL")))
if __name__=="__main__":raise SystemExit(main())
