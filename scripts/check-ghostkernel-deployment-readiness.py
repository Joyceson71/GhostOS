#!/usr/bin/env python3
"""Offline deployment gate regression checks."""
from pathlib import Path
import runpy
from itertools import product
m=runpy.run_path(str(Path(__file__).with_name("ghostkernel-deployment-readiness.py")))
count=0
for state,signer,kvm,stock in product(("building","awaiting_acceptance","partial_packages","build_error","pair_present_completion_unconfirmed"),(True,False,None),(True,False),(True,False)):
    g=m["gates"](state,signer,kvm,stock)
    assert g["completed_package_pair"]==("observed" if state=="awaiting_acceptance" else "blocked")
    assert g["authorized_signer_metadata"]=={True:"observed",False:"blocked",None:"unknown"}[signer]
    assert g["kvm_access"]==("observed" if kvm else "blocked")
    assert g["stock_fallback_artifacts"]==("observed" if stock else "unconfirmed")
    assert g["authorized_1.3_package_signature_policy"]=="blocked"
    assert all(g[k]=="pending" for k in ("paired_development_acceptance","clean_build_provenance","trusted_external_module_load","installed_guest_and_recovery","physical_hardware","iso_release_validation"))
    count+=1
print(f"Deployment readiness fixtures passed: {count} gate combinations; no release promotion.")
