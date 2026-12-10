#!/usr/bin/env python3
"""Read-only DKMS readiness screen. Never creates keys or changes kernel trust."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

IMAGE_SHA="8605a05fd3a2ff85f9c2a16f8d0943aa0d1b8715e49d87e93e23cb70a7b5557b"
CONFIG_SHA="929fe7f6edf916f00b55f8cbe1fafc4ce1c9820919162b48308ee99e4f955035"
RELEASE="7.3.7-arch1-1.2-ghostos"
HEADERS_RELEASE="7.3.7-arch1-1.3-ghostos"
def digest(path):
    if not path.is_file() or path.is_symlink():raise ValueError("Expected regular artifact")
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def config_flags(text):
    result={}
    for line in text.splitlines():
        if line.startswith("CONFIG_") and "=" in line:
            name,value=line.split("=",1)
        elif line.startswith("# CONFIG_") and line.endswith(" is not set"):
            name,value=line[2:-11],"n"
        else:continue
        if name in result:raise ValueError("Duplicate configuration option")
        result[name]=value
    return result
def secure_boot(data):
    if len(data)!=5 or data[4] not in (0,1):return "UNKNOWN"
    return "ENABLED" if data[4] else "DISABLED"
def read(path):
    try:return path.read_text().strip()
    except OSError:return "UNKNOWN"
def readable_keyring(name):
    if not shutil.which("keyctl"):return False
    try:
        return subprocess.run(["/usr/bin/keyctl","show","%:"+name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5).returncode==0
    except (OSError,subprocess.SubprocessError):return False
def collect(image,config):
    if digest(image)!=IMAGE_SHA or digest(config)!=CONFIG_SHA:raise ValueError("Unreviewed candidate artifacts")
    flags=config_flags(config.read_text())
    options=("MODULE_SIG","MODULE_SIG_FORCE","MODULE_SIG_ALL","MODULE_SIG_SHA512","MODVERSIONS",
             "SYSTEM_TRUSTED_KEYRING","SECONDARY_TRUSTED_KEYRING","INTEGRITY_MACHINE_KEYRING",
             "INTEGRITY_PLATFORM_KEYRING","LOAD_UEFI_KEYS")
    efivar=Path("/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c")
    try:sb=secure_boot(efivar.read_bytes())
    except OSError:sb="UNKNOWN"
    running=read(Path("/proc/sys/kernel/osrelease"))
    tools={name:bool(shutil.which(name)) for name in ("dkms","mokutil","keyctl","openssl")}
    header=Path("/usr/lib/modules")/HEADERS_RELEASE/"build"
    installed_headers=header.is_dir() and (header/"Module.symvers").is_file() and (header/"include/config/kernel.release").is_file()
    blockers=["verified_1.3_kernel_headers_pair","authorized_external_signer","positive_authorized_signer_guest_test","dkms_install_remove_recovery_test","physical_hardware_acceptance"]
    if not tools["dkms"]:blockers.append("dkms_tool_missing")
    if not installed_headers:blockers.append("matched_installed_headers_missing")
    if running!=HEADERS_RELEASE:blockers.append("target_kernel_not_running")
    return {"candidate_release":RELEASE,"candidate_config":{k:flags.get("CONFIG_"+k,"UNKNOWN") for k in options},
            "host":{"running_release":running,"secure_boot":sb,"module_sig_enforce":read(Path("/sys/module/module/parameters/sig_enforce")),
                    "tools":tools,"1.3_headers_files_present":installed_headers,
                    "keyring_query_access":{k:readable_keyring(k) for k in (".builtin_trusted_keys",".secondary_trusted_keys",".machine",".platform")}},
            "blockers":blockers,"dkms_ready":False,
            "scope":"Read-only preflight. Kernel configuration and keyring visibility do not prove certificate trust; package OpenPGP signing is separate."}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("image",type=Path);p.add_argument("config",type=Path);a=p.parse_args()
    try:print(json.dumps(collect(a.image,a.config),indent=2))
    except (OSError,ValueError) as exc:p.exit(1,"FAIL: "+str(exc)+"\n")
if __name__=="__main__":main()
