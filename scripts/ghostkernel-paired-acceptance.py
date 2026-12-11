#!/usr/bin/env python3
"""Collect development evidence for finished, matched GhostKernel 1.3 artifacts."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
VERSION="7.3.7.arch1-1.3"
RELEASE="7.3.7-arch1-1.3-ghostos"
RECIPE="e9a6923bb95ea604f6fe4915feb2aff8a6912072643e6756a2a40498c7336fad"
BUILD_COMMIT="1e3d6b44234a221ea2437587419ec207987f67a8"
def sha(path):
    if not path.is_file() or path.is_symlink():raise ValueError("Regular artifact required")
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def idle():
    if subprocess.run(["/usr/bin/pgrep","-x","makepkg"],capture_output=True,timeout=5).returncode!=1:
        raise ValueError("Require completed build and no active makepkg")
def checkout():
    def git(*args):
        return subprocess.check_output(["/usr/bin/git","-C",str(ROOT),*args],text=True,timeout=10).strip()
    if git("status","--porcelain"):raise ValueError("Require clean reviewed checkout")
    return git("rev-parse","HEAD")
def expected_markers(kind,pins):
    if kind=="pair":
        return ["Headers archive passed: "+pins["headers"],
                "Package SHA-256: "+pins["kernel"],
                "GHOSTKERNEL_UNSIGNED_MODULE_REJECTED name=loop",
                "GHOSTKERNEL_SIGNED_MODULE_OK name=loop",
                "GHOSTKERNEL_BOOT_OK release="+RELEASE,
                *[mode+": GHOST_TICK_ABI release="+RELEASE+" value=250 mode=0444 write_denied=yes" for mode in ("BIOS","UEFI")]]
    if kind=="module":
        return ["Headers archive SHA-256: "+pins["headers"],
                "Full unsigned external module compiled; not loaded or authorized for installation.",
                "Local unsigned probe compilation only; no kernel installation, loading, DKMS enrollment or release approval."]
    raise ValueError("Unknown acceptance stage")
def validate(kind,code,output,pins):
    if code or len(output)>2*1024*1024:raise ValueError("Failed or oversized "+kind+" log")
    lines=output.decode("utf-8").splitlines()
    expected=expected_markers(kind,pins)
    prefixes=("Headers archive passed:","Package SHA-256:","GHOSTKERNEL_","BIOS: GHOST_TICK_ABI","UEFI: GHOST_TICK_ABI") if kind=="pair" else ("Headers archive SHA-256:","Full unsigned external module compiled;","Local unsigned probe compilation only;")
    if [line for line in lines if line.startswith(prefixes)]!=expected:
        raise ValueError("Missing, duplicate or out-of-order "+kind+" evidence")
    if kind=="pair":
        image=[line.split(": ",1)[1] for line in lines if line.startswith("Kernel image SHA-256: ")]
        if len(image)!=1 or not re.fullmatch("[0-9a-f]{64}",image[0]):raise ValueError("Missing image identity")
        abi=[line.split(": ",1)[1] for line in lines if line.startswith("Image SHA-256: ")]
        if abi!=image:raise ValueError("Tick ABI image identity mismatch")
        return image[0]
    return None
RESUME_MARKERS=(
    "    linux-7.3.7.tar ... Passed",
    "    linux-v7.3.7-arch1.patch.zst ... Passed",
    "Resuming reviewed 1.3 development tree; clean-build provenance not established.",
    "==> Starting build()...",
    "Resumed development build completed; paired acceptance required.",
)
def resume_evidence(raw):
    if len(raw)>32*1024*1024:raise ValueError("Oversized resume log")
    lines=raw.decode("utf-8",errors="replace").splitlines()
    if [line for line in lines if line in RESUME_MARKERS]!=list(RESUME_MARKERS):
        raise ValueError("Resume authentication or completion evidence missing or contradictory")
    if any(line.startswith("==> ERROR:") for line in lines):
        raise ValueError("Resume log contains build error")
    return {"mode":"incremental_resume","resume_log_sha256":hashlib.sha256(raw).hexdigest(),
            "clean_build_verified":False}
def build_history(stage):
    path=stage/"resume.log"
    if path.is_symlink():raise ValueError("Unexpected resume log symlink")
    if not path.exists():
        return {"mode":"unconfirmed","clean_build_verified":False}
    if not path.is_file():raise ValueError("Regular resume log required")
    with path.open("rb") as f:return resume_evidence(f.read(32*1024*1024+1))

def collect(stage):
    idle()
    commit=checkout()
    if stage.is_symlink():raise ValueError("Regular staging directory required")
    stage=stage.resolve(strict=True)
    if stage.parent!=ROOT/"work/ghostkernel" or not stage.name.startswith("prepare-headers."):
        raise ValueError("Expected private headers stage")
    if (stage/"SOURCE-COMMIT").read_text().strip()!=BUILD_COMMIT or sha(stage/"PKGBUILD")!=RECIPE:
        raise ValueError("Unreviewed stage identity")
    packages={k:stage/"packages"/f"{base}-{VERSION}-x86_64.pkg.tar.zst" for k,base in (("kernel","linux-ghostos"),("headers","linux-ghostos-headers"))}
    if (stage/"packages").is_symlink():raise ValueError("Regular package directory required")
    pins={k:sha(p) for k,p in packages.items()}
    history=build_history(stage)
    lab=Path(tempfile.mkdtemp(prefix="paired-acceptance.",dir=ROOT/"work/ghostkernel"))
    print("Private evidence:",lab,flush=True)
    commands={"pair":[sys.executable,"-B","scripts/ghostkernel-verify-boot.py","--paired-headers",str(packages["headers"]),str(packages["kernel"])],
              "module":[sys.executable,"-B","scripts/ghostkernel-headers-module-lab.py",str(packages["headers"])]}
    results={};image=None
    for name,cmd in commands.items():
        idle()
        if {k:sha(p) for k,p in packages.items()}!=pins:raise ValueError("Artifacts changed")
        log=lab/(name+".log")
        with log.open("xb") as f:
            proc=subprocess.run(cmd,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,timeout=300)
        if log.stat().st_size>2*1024*1024:raise ValueError("Oversized "+name+" log")
        value=validate(name,proc.returncode,log.read_bytes(),pins)
        if value:image=value
        results[name]={"status":"pass","log_sha256":sha(log)}
        print(name+": PASS",flush=True)
    idle()
    if checkout()!=commit or {k:sha(p) for k,p in packages.items()}!=pins or build_history(stage)!=history:
        raise ValueError("Checkout, build history or artifacts changed")
    report={"release":RELEASE,"build_source_commit":BUILD_COMMIT,"test_source_commit":commit,
            "recipe_sha256":RECIPE,"build_history":history,"artifact_sha256":dict(pins,image=image),"checks":results,
            "release_ready":False,"pending":["clean_build_provenance","authorized_signatures","trusted_external_module_load","dkms_runtime","installed_system","physical_hardware","iso_validation"],
            "scope":"Local unsigned development evidence; recorded context is not cryptographic same-build provenance."}
    with (lab/"report.json").open("x") as f:json.dump(report,f,indent=2);f.write("\n")
    print("Development acceptance passed; release readiness remains false.")
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("stage",type=Path);a=p.parse_args()
    if os.geteuid()==0:p.error("Run as ordinary user")
    os.umask(0o077)
    try:collect(a.stage)
    except (OSError,ValueError,subprocess.SubprocessError) as exc:p.exit(1,"BLOCKED: "+str(exc)+"\n")
if __name__=="__main__":main()
