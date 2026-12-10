#!/usr/bin/env python3
"""Audit the exact reviewed GhostKernel configuration and explicit security defaults."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

ROOT=Path(__file__).resolve().parents[1]
profile=runpy.run_path(str(ROOT/"scripts/ghostkernel-profile.py"))
CONFIG_SHA="929fe7f6edf916f00b55f8cbe1fafc4ce1c9820919162b48308ee99e4f955035"
REQUIRED=dict.fromkeys((
    "MODULE_SIG","MODULE_SIG_ALL","MODULE_SIG_SHA512","SYSTEM_TRUSTED_KEYRING",
    "SECONDARY_TRUSTED_KEYRING","CPU_MITIGATIONS","RANDOMIZE_BASE",
    "RANDOMIZE_KSTACK_OFFSET_DEFAULT","STACKPROTECTOR_STRONG","VMAP_STACK",
    "STRICT_KERNEL_RWX","STRICT_MODULE_RWX","SLAB_FREELIST_RANDOM",
    "SLAB_FREELIST_HARDENED","HARDENED_USERCOPY","HARDENED_USERCOPY_DEFAULT_ON",
    "FORTIFY_SOURCE","INIT_STACK_ALL_ZERO","INIT_ON_ALLOC_DEFAULT_ON",
    "BPF_UNPRIV_DEFAULT_OFF","SECCOMP","SECCOMP_FILTER","SECURITY_LOCKDOWN_LSM",
    "SECURITY_LANDLOCK","SECURITY_YAMA","SECURITY_APPARMOR","SECURITY_SELINUX",
    "X86_KERNEL_IBT","DEBUG_WX","KFENCE"),"y")
DEFAULTS={"MODULE_SIG_FORCE":"n","MODVERSIONS":"n","INIT_ON_FREE_DEFAULT_ON":"n",
          "LOCK_DOWN_KERNEL_FORCE_NONE":"y","PAGE_TABLE_CHECK":"n",
          "LSM":'"landlock,lockdown,yama,integrity,bpf"'}
def verify_policy(values):
    for key,expected in (REQUIRED|DEFAULTS).items():
        if values.get(key)!=expected:raise ValueError("Unexpected security setting: "+key)
    return {"compiled_security_features":REQUIRED,"reviewed_defaults":DEFAULTS,
            "limitations":["Module signature enforcement and integrity lockdown are not forced by this configuration.",
                "Heap free initialization and page table checking are disabled by default.",
                "SELinux and AppArmor are compiled in but not in the default LSM list.",
                "Symbol version CRC support is disabled. Runtime policy and hardware protection require separate verification."]}
def collect(config,baseline):
    raw=config.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=CONFIG_SHA:raise ValueError("Unreviewed resolved configuration")
    if hashlib.sha256(baseline.read_bytes()).hexdigest()!=profile["INPUTS"]["config.x86_64"]:raise ValueError("Unreviewed stock baseline")
    original=profile["config_values"](baseline)
    final=profile["config_values"](config)
    delta={k:(original.get(k),final.get(k)) for k in original.keys()|final.keys() if original.get(k)!=final.get(k)}
    if delta!=profile["EXPECTED_CONFIG_DELTA"]:raise ValueError("Unexpected configuration delta")
    return {"configuration_sha256":CONFIG_SHA,"resolved_symbols":len(final),
            "disabled_symbols":sum(v=="n" for v in final.values()),"delta":delta,
            **verify_policy(final),"scope":"Static reviewed configuration only; not runtime enforcement or release qualification."}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("config",type=Path);p.add_argument("baseline",type=Path);a=p.parse_args()
    try:print(json.dumps(collect(a.config,a.baseline),indent=2,sort_keys=True))
    except (OSError,ValueError) as exc:p.exit(1,"FAIL: "+str(exc)+"\n")
if __name__=="__main__":main()
