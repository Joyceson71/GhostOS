#!/usr/bin/env python3
"""Verify higher-half execution, real per-boot relocation, and zero-entropy fallback."""
from pathlib import Path
import hashlib, os, re, shutil, subprocess, tempfile

ROOT=Path(__file__).resolve().parent
FW=Path("/usr/share/edk2/x64")
BASE=0xffffffff80000000
IMAGE=ROOT/"build/ghost-native-test.iso"

def boot(mode, random):
    with tempfile.TemporaryDirectory(prefix="ghost-layout-") as d:
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host"+("" if random else ",-rdrand"),
             "-smp","1","-m","128","-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none",
             "-no-reboot","-device","isa-debug-exit,iobase=0xf4,iosize=4","-cdrom",str(IMAGE),"-boot","d"]
        if mode=="UEFI":
            var=Path(d)/"vars.fd";shutil.copyfile(FW/"OVMF_VARS.4m.fd",var)
            cmd+=["-drive",f"if=pflash,format=raw,readonly=on,file={FW/'OVMF_CODE.4m.fd'}",
                  "-drive",f"if=pflash,format=raw,file={var}"]
        r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=60)
        match=re.search(rb"Kernel layout base=([0-9a-f]{16}) rip=([0-9a-f]{16}) entropy=(rdrand|none)",r.stdout)
        assert r.returncode==33 and match and b"GHOST_NATIVE_VM_OK" in r.stdout and b"GHOST_NATIVE_BOOT_OK" in r.stdout,(mode,r.returncode,r.stdout[-2500:])
        base,rip=[int(x,16) for x in match.groups()[:2]]
        assert BASE<=base<=BASE+(255<<21) and (base-BASE)%0x200000==0
        assert base+0x100000<=rip<base+0x1000000
        assert (match[3]==b"rdrand") if random else (match[3]==b"none" and base==BASE)
        print(f"{mode}: base={base:#018x} high RIP={rip:#018x} entropy={match[3].decode()} PASS",flush=True)
        return base,rip-base

if __name__=="__main__":
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    subprocess.run(["make","test-iso"],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    before=hashlib.sha256(IMAGE.read_bytes()).digest()
    results=[]
    for mode in ("BIOS","UEFI"):
        results.extend(boot(mode,True) for _ in range(3))
        results.append(boot(mode,False))
    assert len({b for b,_ in results})>=3 and len({r for _,r in results})==1,results
    assert hashlib.sha256(IMAGE.read_bytes()).digest()==before
    print("KASLR relocation, higher-half execution and deterministic fallback PASS")

