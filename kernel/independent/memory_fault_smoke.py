#!/usr/bin/env python3
"""Disposable guests: heap corruption, stale writes and emergency IST entry."""
from pathlib import Path
import os, re, subprocess, tempfile, shutil, hashlib

ROOT=Path(__file__).resolve().parent
FW=Path("/usr/share/edk2/x64")
CASES={"redhead":b"redzone","redtail":b"redzone","slabuaf":b"slab-poison",
       "pageuaf":b"page-poison","nmistack":2,"mcstack":18}

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    images=[ROOT/"build/memory-fault"/f"ghost-native-{case}.iso" for case in CASES]
    subprocess.run(["make","-j2","BUILD=build/memory-fault",*[str(p.relative_to(ROOT)) for p in images]],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    before=[digest(p) for p in images]
    for mode in ("BIOS","UEFI"):
        for (case,expected),image in zip(CASES.items(),images):
            with tempfile.TemporaryDirectory(prefix="ghost-memory-fault-") as d:
                cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128",
                     "-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot",
                     "-device","isa-debug-exit,iobase=0xf4,iosize=4","-cdrom",str(image),"-boot","d"]
                if mode=="UEFI":
                    var=Path(d)/"vars.fd";shutil.copyfile(FW/"OVMF_VARS.4m.fd",var)
                    cmd+=["-drive",f"if=pflash,format=raw,readonly=on,file={FW/'OVMF_CODE.4m.fd'}","-drive",f"if=pflash,format=raw,file={var}"]
                r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=60)
                data=r.stdout
                assert r.returncode==35 and b"GHOST_NATIVE_VM_OK" in data and b"GHOST_NATIVE_BOOT_OK" not in data,(mode,case,r.returncode,data[-2500:])
                if isinstance(expected,int):
                    assert b"Emergency IST verified" in data and f"GHOST_NATIVE_PANIC vector={expected:016x} error=0000000000000000".encode() in data,data[-1500:]
                else:
                    assert b"GHOST_NATIVE_MEMORY_CORRUPTION "+expected+b"\r\n" in data,data[-1500:]
                print(f"{mode}: {case} PASS",flush=True)
    assert [digest(p) for p in images]==before
if __name__=="__main__":main()

