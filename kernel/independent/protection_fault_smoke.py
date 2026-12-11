"""Deliberate supervisor-access faults in disposable guests, never on host."""
from pathlib import Path
import os,re,subprocess,tempfile,shutil,hashlib
ROOT=Path(__file__).resolve().parent
FIRMWARE=Path("/usr/share/edk2/x64")
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
if __name__=="__main__":
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    images=[ROOT/"build"/f"ghost-native-{test}.iso" for test in ("smep","smap")]
    subprocess.run(["make",*[str(p.relative_to(ROOT)) for p in images]],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    before=[digest(p) for p in images]
    for mode in ("BIOS","UEFI"):
        for test,image in zip(("smep","smap"),images):
            with tempfile.TemporaryDirectory(prefix="ghost-protection-") as d:
                cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128",
                    "-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot",
                    "-device","isa-debug-exit,iobase=0xf4,iosize=4","-cdrom",str(image),"-boot","d"]
                if mode=="UEFI":
                    var=Path(d)/"vars.fd";shutil.copyfile(FIRMWARE/"OVMF_VARS.4m.fd",var)
                    cmd+=["-drive",f"if=pflash,format=raw,readonly=on,file={FIRMWARE/'OVMF_CODE.4m.fd'}","-drive",f"if=pflash,format=raw,file={var}"]
                r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=60)
                data=r.stdout
                fault=re.search(rb"GHOST_NATIVE_PANIC vector=000000000000000e error=([0-9a-f]{16}) rip=([0-9a-f]{16}) cr2=([0-9a-f]{16})",data)
                assert r.returncode==35 and fault and b"GHOST_NATIVE_VM_OK" in data and b"GHOST_NATIVE_FAULT_TARGET address=0000000040000000" in data,(mode,test,r.returncode,data[-2000:])
                error,rip,address=[int(x,16) for x in fault.groups()]
                assert address==0x40000000 and error&1 and not error&2 and bool(error&16)==(test=="smep"),(mode,test,error,rip,address)
                assert (rip==address if test=="smep" else 0xffffffff80100000<=rip<0xffffffffa1000000),(mode,test,error,rip)
                print(f"{mode}: {test.upper()} supervisor fault error={error} PASS",flush=True)
    assert [digest(p) for p in images]==before
