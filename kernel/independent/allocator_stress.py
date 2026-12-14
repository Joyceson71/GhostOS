#!/usr/bin/env python3
"""Zone exhaustion, fragmentation and allocator invariant regression."""
from pathlib import Path
import os, hashlib, shutil, subprocess, tempfile
ROOT=Path(__file__).resolve().parent
FW=Path("/usr/share/edk2/x64")
def boot(image,mode):
    with tempfile.TemporaryDirectory(prefix="ghost-memstress-") as d:
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128","-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot","-device","isa-debug-exit,iobase=0xf4,iosize=4","-cdrom",str(image),"-boot","d"]
        if mode=="UEFI":
            var=Path(d)/"vars.fd";shutil.copyfile(FW/"OVMF_VARS.4m.fd",var)
            cmd+=["-drive",f"if=pflash,format=raw,readonly=on,file={FW/'OVMF_CODE.4m.fd'}","-drive",f"if=pflash,format=raw,file={var}"]
        r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=60)
        assert r.returncode==33 and b"GHOST_NATIVE_ALLOCATOR_STRESS_OK" in r.stdout,(mode,r.returncode,r.stdout[-2500:])
        print(f"{mode} {image.parent.name}: zone exhaustion, fallback, fragmentation and accounting PASS",flush=True)
if __name__=="__main__":
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    for build,kasan in (("build/optimized","0"),("build/kasan","1")):
        image=ROOT/build/"ghost-native-memstress.iso"
        subprocess.run(["make","-j2",f"BUILD={build}",f"KASAN={kasan}",str(image.relative_to(ROOT))],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
        before=hashlib.sha256(image.read_bytes()).digest()
        for mode in ("BIOS","UEFI"):boot(image,mode)
        assert hashlib.sha256(image.read_bytes()).digest()==before

