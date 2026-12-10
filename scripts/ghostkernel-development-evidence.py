#!/usr/bin/env python3
"""Collect fresh, candidate-bound development smoke evidence, never release approval."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
RELEASE="7.3.7-arch1-1.2-ghostos"
PINS={
    "package":"a192526ddfd7d26a203b535185a68adf300ab8123a14088ca7dd9477c840a83f",
    "image":"8605a05fd3a2ff85f9c2a16f8d0943aa0d1b8715e49d87e93e23cb70a7b5557b",
    "default":"82f6e907650bfe038be99fbcf81aab053d6af3f6477905b51429cd0b7639839c",
    "recovery":"195bd533569be938b86af21435c45737ff16117b532a0af437c32a17e793c944",
}
MARKERS={
    "package":[f"GHOSTKERNEL_BOOT_OK release={RELEASE}","GHOSTKERNEL_UNSIGNED_MODULE_REJECTED name=loop","GHOSTKERNEL_SIGNED_MODULE_OK name=loop"]+
        [f"{mode}: GHOST_TICK_ABI release={RELEASE} value=250 mode=0444 write_denied=yes" for mode in ("BIOS","UEFI")],
    "hardening":[f"GHOST_HARDENING_OK release={RELEASE} mode={mode} lockdown=integrity sig_enforce=Y unprivileged_bpf_disabled=2" for mode in ("BIOS","UEFI")]+
        [f"{mode}: heap allocation/free initialization and kernel W+X check passed." for mode in ("BIOS","UEFI")],
    "nvme":[f"{profile}: GHOST_NVME_OK release={RELEASE} mode={mode} fs=ext4 sig_enforce=Y" for profile in ("default","recovery") for mode in ("BIOS","UEFI")],
}
PENDING=("authorized_package_signature","full_installed_system","physical_hardware","secure_boot_qualification","performance_comparison","iso_integration_and_release")
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def check_inputs(paths):
    for key,expected in PINS.items():
        p=paths[key]
        if p.is_symlink() or not p.is_file() or sha(p)!=expected:
            raise ValueError("Missing or unpinned artifact: "+key)
def validate(name,code,output):
    if code or len(output)>1024*1024:raise ValueError("Failed or oversized result: "+name)
    lines=output.decode("utf-8").splitlines()
    if any(lines.count(marker)!=1 for marker in MARKERS[name]):raise ValueError("Missing or duplicate evidence: "+name)
def collect(paths):
    check_inputs(paths)
    commit=subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],text=True).strip()
    if not re.fullmatch("[0-9a-f]{40}",commit):raise ValueError("Invalid checkout identity")
    if subprocess.check_output(["git","-C",str(ROOT),"status","--porcelain"],text=True).strip():
        raise ValueError("Use a clean reviewed checkout")
    lab=Path(tempfile.mkdtemp(prefix="development-evidence.",dir=ROOT/"work/ghostkernel"))
    print("Private evidence directory:",lab,flush=True)
    commands={
        "package":["python3","-B","scripts/ghostkernel-verify-boot.py","--patched",str(paths["package"])],
        "hardening":["bash","scripts/ghostkernel-hardening-smoke.sh","--patched",str(paths["image"])],
        "nvme":["bash","scripts/ghostkernel-nvme-smoke.sh","--patched",str(paths["image"]),str(paths["default"]),str(paths["recovery"])],
    }
    results={}
    for name,args in commands.items():
        log=lab/(name+".log")
        with log.open("xb") as stream:
            result=subprocess.run(args,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,timeout=240)
        if log.stat().st_size>1024*1024:raise ValueError("Oversized log: "+name)
        validate(name,result.returncode,log.read_bytes())
        results[name]={"status":"pass","log":log.name,"sha256":sha(log),"markers":MARKERS[name]}
        print(name+": PASS",flush=True)
    check_inputs(paths)
    if subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],text=True).strip()!=commit or subprocess.check_output(["git","-C",str(ROOT),"status","--porcelain"],text=True).strip():
        raise ValueError("Checkout changed during test")
    report={"schema":1,"source_commit":commit,"release":RELEASE,"artifact_sha256":PINS,
            "development_checks":results,"release_gates":dict.fromkeys(PENDING,"pending"),
            "release_ready":False,"scope":"Local development smoke results only; not release attestation."}
    with (lab/"report.json").open("x") as out:json.dump(report,out,indent=2);out.write("\n")
    print("Development evidence collected; release readiness remains false.")
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in PINS:p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    if os.geteuid()==0:p.error("Run as ordinary user")
    try:collect({k:getattr(a,k).absolute() for k in PINS})
    except (OSError,ValueError,subprocess.SubprocessError) as exc:p.exit(1,"BLOCKED: "+str(exc)+"\n")
if __name__=="__main__":main()
