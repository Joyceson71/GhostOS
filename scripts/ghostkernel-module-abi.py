#!/usr/bin/env python3
"""Verify the simple external probe's ELF and imported-symbol contract."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

SYMBOL=re.compile(r"[A-Za-z_.$][A-Za-z0-9_.$]*")
CONFIG_SHA="929fe7f6edf916f00b55f8cbe1fafc4ce1c9820919162b48308ee99e4f955035"
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def exports(text):
    result={}
    for line in text.splitlines():
        row=line.split("\t")
        if len(row)!=5:raise ValueError("Malformed Module.symvers row")
        crc,name,owner,kind,namespace=row
        if not re.fullmatch(r"0x[0-9a-fA-F]{8}",crc) or not SYMBOL.fullmatch(name) or not owner or kind not in {"EXPORT_SYMBOL","EXPORT_SYMBOL_GPL"} or name in result:
            raise ValueError("Invalid or duplicate exported symbol")
        result[name]=(crc,owner,kind,namespace)
    if not result:raise ValueError("Empty export table")
    return result
def imports(text,table):
    result=[]
    for line in text.splitlines():
        row=line.split()
        if len(row)!=2 or row[1]!="U" or not SYMBOL.fullmatch(row[0]) or row[0] in result:
            raise ValueError("Unexpected undefined symbol record")
        name=row[0]
        if name not in table:raise ValueError("Unexported symbol: "+name)
        crc,owner,kind,namespace=table[name]
        # This intentionally tiny GPL probe needs no module dependencies or namespace imports.
        if owner!="vmlinux" or namespace:raise ValueError("Unexpected probe symbol provider: "+name)
        if crc!="0x00000000":raise ValueError("Unexpected version CRC in non-MODVERSIONS profile")
        result.append(name)
    if "_printk" not in result:raise ValueError("Missing expected printk import")
    return sorted(result)
def query(*args):
    return subprocess.check_output(args,text=True,timeout=20,env={"PATH":"/usr/bin","LC_ALL":"C"})
def elf_header(path):
    header=query("/usr/bin/readelf","-hW",str(path))
    for pattern in (r"Class:\s+ELF64\s*$",r"Data:\s+2's complement, little endian\s*$",r"Type:\s+REL\s+\(Relocatable file\)\s*$",r"Machine:\s+Advanced Micro Devices X86-64\s*$"):
        if not re.search(pattern,header,re.M):raise ValueError("Unexpected ELF identity")
def audit(module,headers):
    for path in (module,headers/".config",headers/"Module.symvers"):
        if not path.is_file() or path.is_symlink():raise ValueError("Expected regular module and header files")
    if sha(headers/".config")!=CONFIG_SHA:raise ValueError("Unreviewed configuration")
    config=(headers/".config").read_text().splitlines()
    if "# CONFIG_MODVERSIONS is not set" not in config or "CONFIG_DEBUG_INFO_BTF_MODULES=y" not in config:
        raise ValueError("Unsupported module ABI configuration")
    before=sha(module);symvers=sha(headers/"Module.symvers")
    elf_header(module)
    names=imports(query("/usr/bin/nm","-u","-P",str(module)),exports((headers/"Module.symvers").read_text()))
    sections=query("/usr/bin/readelf","-SW",str(module))
    for section in (".modinfo",".BTF"):
        if not re.search(r"\]\s+"+re.escape(section)+r"\s",sections):raise ValueError("Missing ELF section "+section)
    if re.search(r"\]\s+(?:__versions|__version_ext_crcs|__version_ext_names)\s",sections):
        raise ValueError("Unexpected symbol version section")
    if sha(module)!=before or sha(headers/"Module.symvers")!=symvers:raise ValueError("Artifact changed")
    return {"module_sha256":before,"symvers_sha256":symvers,"imports":names,"elf":"x86_64 relocatable","btf_present":True,"modversions_enabled":False,"scope":"Static probe contract only; not module load, cryptographic trust or DKMS qualification."}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("module",type=Path);p.add_argument("headers",type=Path);a=p.parse_args()
    try:print(json.dumps(audit(a.module,a.headers),indent=2))
    except (OSError,ValueError,subprocess.SubprocessError) as exc:p.exit(1,"FAIL: "+str(exc)+"\n")
if __name__=="__main__":main()
