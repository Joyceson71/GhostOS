#!/usr/bin/env python3
"""Heap sanitizer positive and negative tests in disposable guests."""
import hashlib, os, re, shutil, subprocess, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
BUILD=ROOT/"build/kasan"
FW=Path("/usr/share/edk2/x64")
CASES={"test":None,"kasanread":("read",1),"kasanwrite":("write",1),"kasanpage":("read",1),"kasanunder":("read",1),"kasanwide":("write",2)}
def boot(mode,case):
    image=BUILD/f"ghost-native-{case}.iso"
    before=hashlib.sha256(image.read_bytes()).digest()
    with tempfile.TemporaryDirectory(prefix="ghost-kasan-") as d:
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128","-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot","-device","isa-debug-exit,iobase=0xf4,iosize=4","-cdrom",str(image),"-boot","d"]
        if mode=="UEFI":
            var=Path(d)/"vars.fd";shutil.copyfile(FW/"OVMF_VARS.4m.fd",var)
            cmd+=["-drive",f"if=pflash,format=raw,readonly=on,file={FW/'OVMF_CODE.4m.fd'}","-drive",f"if=pflash,format=raw,file={var}"]
        r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=60)
        data=r.stdout
        assert b"GHOST_NATIVE_VM_OK" in data and b"GHOST_NATIVE_KASAN_ENABLED" in data,(mode,case,r.returncode,data[-3000:])
        match=re.search(rb"GHOST_NATIVE_KASAN (read|write) address=([0-9a-f]{16}) size=([0-9a-f]{16}) pc=([0-9a-f]{16})",data)
        expected=CASES[case]
        if expected is None:
            assert r.returncode==33 and not match and b"GHOST_NATIVE_BOOT_OK" in data,(mode,case,r.returncode,data[-2000:])
        else:
            assert r.returncode==35 and match and match[1].decode()==expected[0] and int(match[3],16)==expected[1] and b"GHOST_NATIVE_BOOT_OK" not in data,(mode,case,r.returncode,data[-2000:])
            assert 0x1000000<=int(match[2],16)<0x40000000 and int(match[4],16)>=0xffffffff80000000,match.groups()
        print(f"{mode}: {case} PASS",flush=True)
    assert hashlib.sha256(image.read_bytes()).digest()==before
def main():
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    subprocess.run(["make","-j2","KASAN=1","BUILD=build/kasan","test-iso",*[f"build/kasan/ghost-native-{c}.iso" for c in CASES if c!="test"]],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    for mode in ("BIOS","UEFI"):
        for case in CASES:boot(mode,case)
if __name__=="__main__":main()

