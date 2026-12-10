#!/usr/bin/env python3
"""Read-only dual-kernel transition audit. Never changes the boot default."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import stat
import subprocess

BASES=("linux","linux-ghostos")

def regular(path):
    try:
        st=path.lstat()
        return stat.S_ISREG(st.st_mode) and st.st_size>0
    except OSError:return False

def read(path):
    if not regular(path):return None
    try:return path.read_text()
    except (OSError,UnicodeError):return None

def run(*args):
    try:
        return subprocess.run(args,capture_output=True,text=True,timeout=30,check=False)
    except (OSError,subprocess.TimeoutExpired):return None

def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def matching_images(a,b):
    if not regular(a) or not regular(b):return "MISSING_OR_UNSAFE"
    try:return "MATCH" if sha(a)==sha(b) else "MISMATCH"
    except OSError:return "UNKNOWN"

def preset_state(text,base):
    if text is None:return "UNKNOWN"
    required={
        "ALL_kver":"/boot/vmlinuz-"+base,
        "default_image":"/boot/initramfs-"+base+".img",
    }
    for key,value in required.items():
        matches=re.findall(r"^\s*"+key+r"=(.*?)\s*$",text,re.M)
        if len(matches)!=1 or matches[0] not in (value,'"'+value+'"',"'"+value+"'"):
            return "REVIEW"
    arrays=re.findall(r"^\s*PRESETS=\(([^\n()]*)\)\s*$",text,re.M)
    if len(arrays)!=1:return "REVIEW"
    tokens=arrays[0].split()
    if not tokens or any(t not in ("default","'default'",'"default"',"fallback","'fallback'",'"fallback"') for t in tokens):
        return "REVIEW"
    names=[t.strip("'\\\"") for t in tokens]
    if "default" not in names or len(set(names))!=len(names):return "REVIEW"
    return "MATCH"

def inspect_initramfs(path,release):
    if not regular(path):return "MISSING_OR_UNSAFE"
    result=run("/usr/bin/lsinitcpio","-a",str(path))
    if result is None or result.returncode:return "UNKNOWN"
    names=re.findall(r"^==> Kernel: (\S+)$",result.stdout,re.M)
    return "MATCH" if names==[release] else "REVIEW"

def kernel_state(base,modules,boot,presets):
    result=run("/usr/bin/pacman","-Q",base)
    installed=result is not None and result.returncode==0
    version=result.stdout.strip().split(maxsplit=1)[-1] if installed else None
    candidates=[]
    for directory in sorted(modules.iterdir()):
        if directory.is_symlink() or not directory.is_dir():continue
        if not re.fullmatch(r"[A-Za-z0-9._+-]+",directory.name):continue
        marker=read(directory/"pkgbase")
        if marker is not None and marker.strip()==base:candidates.append(directory)
    release=candidates[0].name if len(candidates)==1 else None
    image=boot/("vmlinuz-"+base)
    status={
        "package_version":version,
        "module_releases":[p.name for p in candidates],
        "boot_image":"PRESENT" if regular(image) else "MISSING_OR_UNSAFE",
        "image_match":matching_images(image,candidates[0]/"vmlinuz") if release else "UNKNOWN",
        "preset":preset_state(read(presets/(base+".preset")),base),
        "initramfs":inspect_initramfs(boot/("initramfs-"+base+".img"),release) if release else "UNKNOWN",
        "fallback_initramfs":inspect_initramfs(boot/("initramfs-"+base+"-fallback.img"),release) if release else "UNKNOWN",
    }
    status["artifact_checks_pass"]=bool(installed and release and all(status[k]=="MATCH" for k in ("image_match","preset","initramfs")))
    return status

def grub_pairs(text):
    """Conservative inspection of literal generated entries, not a GRUB interpreter."""
    wanted={"stock_default":("linux","default"),"stock_fallback":("linux","fallback"),
            "ghost_default":("linux-ghostos","default"),"ghost_fallback":("linux-ghostos","fallback")}
    if text is None:return {key:"UNKNOWN" for key in wanted}
    found=set()
    entry=None
    for line in text.splitlines():
        start=re.match(r"^(\s*)menuentry\s+.+\{\s*$",line)
        if start:
            entry=(start[1],[])
            continue
        if entry is None:continue
        indent,body=entry
        if line==indent+"}":
            entry=None
            commands=[]
            for raw in body:
                if re.match(r"^\s*(?:linux(?:efi|16)?|initrd(?:efi|16)?)\s",raw):
                    try:commands.append(shlex.split(raw,comments=True))
                    except ValueError:commands.append([])
            if any(not c for c in commands):continue
            kernels=[c for c in commands if c[0].startswith("linux")]
            ramdisks=[c for c in commands if c[0].startswith("initrd")]
            if len(kernels)!=1 or len(ramdisks)!=1 or len(kernels[0])<2:continue
            def literal(path):
                return bool(re.fullmatch(r"/(?:[A-Za-z0-9._+-]+/)*[A-Za-z0-9._+-]+",path)) and not any(x in (".","..") for x in path.split("/"))
            image=kernels[0][1]
            rams=ramdisks[0][1:]
            if not literal(image) or not rams or not all(literal(x) for x in rams):continue
            if any(Path(x).name not in {"amd-ucode.img","intel-ucode.img"} for x in rams[:-1]):continue
            for key,(base,profile) in wanted.items():
                suffix="-fallback" if profile=="fallback" else ""
                if Path(image).name=="vmlinuz-"+base and Path(rams[-1]).name=="initramfs-"+base+suffix+".img" and Path(image).parent==Path(rams[-1]).parent:
                    found.add(key)
        else:body.append(line)
    return {key:"MATCH" if key in found else "REVIEW" for key in wanted}

def collect():
    kernels={base:kernel_state(base,Path("/usr/lib/modules"),Path("/boot"),Path("/etc/mkinitcpio.d")) for base in BASES}
    config=Path("/boot/grub/grub.cfg")
    result=run("/usr/bin/grub-script-check",str(config)) if regular(config) else None
    syntax="PASS" if result is not None and result.returncode==0 else "UNKNOWN_OR_FAILED"
    text=read(config)
    # Presence is not proof that the kernel and initramfs share a valid entry.
    references={base:bool(re.search(r"(?m)^\s*linux(?:efi)?\s+\S*/vmlinuz-"+base+r"(?:\s|$)",text)) if text is not None else None for base in BASES}
    pairs=grub_pairs(text)
    return {"running_kernel":__import__("os").uname().release,
        "kernels":kernels,"grub_syntax":syntax,"grub_kernel_references":references,
        "grub_literal_pairs":pairs,
        "stock_and_ghost_default_pairs_present":pairs["stock_default"]==pairs["ghost_default"]=="MATCH",
        "ghost_local_recovery_pair_present":pairs["ghost_fallback"]=="MATCH",
        "dual_artifact_checks_pass":all(k["artifact_checks_pass"] for k in kernels.values()),
        "boot_runtime_verified":False,"default_changed":False,
        "note":"Read-only checks. Do not select GhostKernel until signed package, guest installation and recovery tests pass."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.parse_args()
    print(json.dumps(collect(),indent=2))

if __name__=="__main__":main()
