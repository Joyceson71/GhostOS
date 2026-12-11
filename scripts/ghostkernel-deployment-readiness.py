#!/usr/bin/env python3
"""Read-only 1.3 deployment blocker inventory; never authorizes installation."""
import argparse
import json
import os
from pathlib import Path
import runpy
import subprocess

ROOT=Path(__file__).resolve().parents[1]
build=runpy.run_path(str(ROOT/"scripts/ghostkernel-build-status.py"))
transition=runpy.run_path(str(ROOT/"scripts/ghostkernel-transition.py"))
KEY="EC8BD28334A48E3115C43FF2925C7CC07B4B013E"
def signer_available():
    # This queries key metadata only. No signing or trust mutation.
    try:
        p=subprocess.run(["/usr/bin/gpg","--batch","--no-auto-check-trustdb","--with-colons","--list-secret-keys",KEY],
                         capture_output=True,text=True,timeout=5)
    except (OSError,subprocess.SubprocessError):return None
    if p.returncode==2:return False
    if p.returncode:return None
    primary=False
    for line in p.stdout.splitlines():
        fields=line.split(":")
        if fields[0]=="sec":primary=True
        elif fields[0]=="ssb":primary=False
        elif fields[0]=="fpr" and primary:
            if len(fields)>9 and fields[9]==KEY:return True
            primary=False
    return False
def gates(state,signer,kvm,stock):
    return {
        "completed_package_pair":"observed" if state=="awaiting_acceptance" else "blocked",
        "paired_development_acceptance":"pending",
        "clean_build_provenance":"pending",
        "authorized_signer_metadata":"observed" if signer is True else "blocked" if signer is False else "unknown",
        "authorized_1.3_package_signature_policy":"blocked",
        "kvm_access":"observed" if kvm else "blocked",
        "stock_fallback_artifacts":"observed" if stock else "unconfirmed",
        "trusted_external_module_load":"pending",
        "installed_guest_and_recovery":"pending",
        "physical_hardware":"pending",
        "iso_release_validation":"pending",
    }
def collect(stage):
    status=build["collect"](stage)
    host=transition["collect"]()
    signer=signer_available()
    kvm=os.access("/dev/kvm",os.R_OK|os.W_OK)
    stock=host["kernels"]["linux"]["artifact_checks_pass"] and host["grub_literal_pairs"]["stock_default"]=="MATCH"
    return {"release":status["release"],"build_state":status["state"],"package_bytes":status["package_bytes"],
            "running_kernel":host["running_kernel"],"stock_kernel":host["kernels"]["linux"],
            "stock_grub_default_pair":host["grub_literal_pairs"]["stock_default"],
            "gates":gates(status["state"],signer,kvm,stock),"deployment_ready":False,
            "scope":"Local blocker inventory only. Key metadata is not signing capability. No package, boot or trust changes. Acceptance evidence must be reviewed separately."}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("stage",type=Path);a=p.parse_args()
    if os.geteuid()==0:p.error("Run as ordinary user")
    try:print(json.dumps(collect(a.stage),indent=2))
    except (OSError,ValueError,subprocess.SubprocessError) as exc:p.exit(1,"UNKNOWN: "+str(exc)+"\n")
if __name__=="__main__":main()
