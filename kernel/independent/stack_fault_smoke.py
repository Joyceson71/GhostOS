"""Verify stack guards, immutable IDT, compiler canary and double-fault IST."""
from pathlib import Path
import os,re,subprocess,tempfile,shutil,hashlib
ROOT=Path(__file__).resolve().parent
FW=Path("/usr/share/edk2/x64")
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    assert os.geteuid()!=0 and os.access("/dev/kvm",os.R_OK|os.W_OK)
    names=("guard","idt","canary","doublefault","layout","aliaswrite","aliasexec")
    images=[ROOT/"build/stack-fault"/f"ghost-native-{n}.iso" for n in names]
    subprocess.run(["make","BUILD=build/stack-fault",*[str(p.relative_to(ROOT)) for p in images]],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    before=[digest(p) for p in images]
    for mode in ("BIOS","UEFI"):
        for name,image in zip(names,images):
            with tempfile.TemporaryDirectory() as d:
                cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128","-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot","-device","isa-debug-exit,iobase=0xf4,iosize=4","-cdrom",str(image),"-boot","d"]
                if mode=="UEFI":
                    var=Path(d)/"vars.fd";shutil.copyfile(FW/"OVMF_VARS.4m.fd",var)
                    cmd+=["-drive",f"if=pflash,format=raw,readonly=on,file={FW/'OVMF_CODE.4m.fd'}","-drive",f"if=pflash,format=raw,file={var}"]
                r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=60)
                data=r.stdout
                assert r.returncode==35 and b"GHOST_NATIVE_VM_OK" in data,(mode,name,r.returncode,data[-2500:])
                if name=="canary":assert b"GHOST_NATIVE_STACK_CORRUPTION" in data,data[-1000:]
                elif name=="doublefault":assert b"GHOST_NATIVE_PANIC vector=0000000000000008 error=0000000000000000" in data,data[-1000:]
                else:
                    target=re.search(rb"GHOST_NATIVE_FAULT_TARGET address=([0-9a-f]{16})",data)
                    fault=re.search(rb"GHOST_NATIVE_PANIC vector=000000000000000e error=([0-9a-f]{16}) rip=[0-9a-f]{16} cr2=([0-9a-f]{16})",data)
                    assert target and fault and fault[2]==target[1] and int(fault[1],16)==(2 if name=="guard" else 17 if name=="aliasexec" else 3),data[-1000:]
                print(f"{mode}: {name} PASS",flush=True)
    assert [digest(p) for p in images]==before
if __name__=="__main__":main()
