#!/usr/bin/env python3
"""Audit and privately extract locally built 1.3 headers, then compile an unsigned probe."""
import argparse
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
audit=runpy.run_path(str(ROOT/"scripts/ghostkernel-headers-audit.py"))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("package",type=Path)
    args=p.parse_args()
    if os.geteuid()==0:p.error("Run as ordinary user")
    state=subprocess.run(["/usr/bin/pgrep","-x","makepkg"],capture_output=True,timeout=5)
    if state.returncode!=1:p.error("Require no active makepkg")
    package=args.package.absolute()
    if package.name!="linux-ghostos-headers-"+audit["VERSION"]+"-x86_64.pkg.tar.zst":
        p.error("Expected exact 1.3 headers package filename")
    os.umask(0o077)
    lab=Path(tempfile.mkdtemp(prefix="headers-lab.",dir=ROOT/"work/ghostkernel"))
    print("Private headers lab:",lab,flush=True)
    try:
        build,report=audit["extract_build_tree"](package,lab)
        print("Headers archive SHA-256:",report["sha256"],flush=True)
        subprocess.run(["/usr/bin/bash",str(ROOT/"scripts/ghostkernel-external-module.sh"),"--headers",str(build)],
                       check=True,timeout=120)
        if audit["digest"](package)!=report["sha256"]:raise ValueError("Headers package changed")
    except (OSError,ValueError,subprocess.SubprocessError) as exc:p.exit(1,"BLOCKED: "+str(exc)+"\n")
    print("Local unsigned probe compilation only; no kernel installation, loading, DKMS enrollment or release approval.")
if __name__=="__main__":main()
