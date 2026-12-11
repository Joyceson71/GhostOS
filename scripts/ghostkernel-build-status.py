#!/usr/bin/env python3
"""Read-only status of a reviewed GhostKernel 1.3 build, not an acceptance test."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess

ROOT=Path(__file__).resolve().parents[1]
accept=runpy.run_path(str(ROOT/"scripts/ghostkernel-paired-acceptance.py"))
NAMES=("linux-ghostos","linux-ghostos-headers")
def classify(active,present,error,completed):
    if active:return "building"
    if error:return "build_error"
    if all(present):return "awaiting_acceptance" if completed else "pair_present_completion_unconfirmed"
    if any(present):return "partial_packages"
    return "interrupted_or_not_started"
def active_build(stage):
    result=subprocess.run(["/usr/bin/pgrep","-x","makepkg"],capture_output=True,text=True,timeout=5)
    if result.returncode==1:return []
    if result.returncode!=0:raise ValueError("Cannot determine build activity")
    pids=[]
    for line in result.stdout.splitlines():
        if not line.isascii() or not line.isdigit():raise ValueError("Invalid process identity")
        proc=Path("/proc")/line
        try:
            cwd=(proc/"cwd").resolve(strict=True)
            if cwd==stage or stage in cwd.parents:pids.append(int(line))
        except FileNotFoundError:continue
    return pids
def collect(stage):
    if stage.is_symlink():raise ValueError("Unexpected stage symlink")
    stage=stage.resolve(strict=True)
    if stage.parent!=ROOT/"work/ghostkernel" or not stage.name.startswith("prepare-headers."):
        raise ValueError("Expected private 1.3 stage")
    if (stage/"SOURCE-COMMIT").read_text().strip()!=accept["BUILD_COMMIT"] or accept["sha"](stage/"PKGBUILD")!=accept["RECIPE"]:
        raise ValueError("Unreviewed stage")
    directory=stage/"packages"
    if directory.is_symlink():raise ValueError("Unexpected package directory symlink")
    packages={}
    for base in NAMES:
        p=directory/(base+"-"+accept["VERSION"]+"-x86_64.pkg.tar.zst")
        if p.is_symlink() or (p.exists() and not p.is_file()):raise ValueError("Unexpected package member")
        packages[base]=p.stat().st_size if p.is_file() else 0
    log=stage/"resume.log"
    if not log.exists() and not log.is_symlink():log=stage/"build.log"
    if log.is_symlink() or not log.is_file():raise ValueError("Regular build log required")
    with log.open("rb") as f:
        raw=f.read(32*1024*1024+1)
    if len(raw)>32*1024*1024:raise ValueError("Build log exceeds inspection limit")
    lines=raw.decode(errors="replace").splitlines()
    error=any(line.startswith("==> ERROR:") for line in lines)
    completed=("Resumed development build completed; paired acceptance required." in lines if log.name=="resume.log" else
               "Unsigned experimental package built; verify contents and boot in a disposable VM." in lines)
    pids=active_build(stage)
    return {"release":accept["RELEASE"],"state":classify(bool(pids),list(packages.values()),error,completed),
            "stage_makepkg_pids":pids,"package_bytes":packages,"log":log.name,
            "log_error_marker":error,"wrapper_completion_marker":completed,
            "last_log_line":lines[-1] if lines else None,"release_ready":False,
            "scope":"Read-only local snapshot; package presence is not package acceptance or clean-build provenance."}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("stage",type=Path);a=p.parse_args()
    try:print(json.dumps(collect(a.stage),indent=2))
    except (OSError,ValueError,subprocess.SubprocessError) as exc:p.exit(1,"UNKNOWN: "+str(exc)+"\n")
if __name__=="__main__":main()
