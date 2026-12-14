#!/usr/bin/env python3
"""BSP continuous clock validation, including unsupported feature fallback."""
import argparse, hashlib, os, re, select, shutil, subprocess, tempfile, time
from pathlib import Path
FW=Path("/usr/share/edk2/x64")
def test(image,mode,cpu,required):
    with tempfile.TemporaryDirectory(prefix="ghost-clock-") as d:
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu",cpu,"-smp","1","-m","128","-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot","-cdrom",str(image),"-boot","d"]
        if mode=="UEFI":
            var=Path(d)/"vars.fd";shutil.copyfile(FW/"OVMF_VARS.4m.fd",var)
            cmd+=["-drive",f"if=pflash,format=raw,readonly=on,file={FW/'OVMF_CODE.4m.fd'}","-drive",f"if=pflash,format=raw,file={var}"]
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        buf=bytearray()
        def receive(marker):
            deadline=time.monotonic()+60
            while marker not in buf:
                left=deadline-time.monotonic()
                if left<=0 or not select.select([p.stdout],[],[],left)[0]:raise AssertionError((mode,bytes(buf[-3500:])))
                b=os.read(p.stdout.fileno(),4096)
                if not b:raise AssertionError((mode,bytes(buf[-3500:])))
                buf.extend(b)
                if len(buf)>1024*1024:raise AssertionError("log limit")
            end=buf.index(marker)+len(marker);r=bytes(buf[:end]);del buf[:end];return r
        def command(line):
            p.stdin.write(line+b"\r");return receive(b"ghost> ")
        def clock():
            r=command(b"clock")
            return tuple(map(int,re.search(rb"BSP invariant TSC Hz: (\d+)\r\nBSP monotonic ns: (\d+)",r).groups()))
        try:
            assert b"GHOST_NATIVE_BOOT_OK" in receive(b"ghost> ")
            a=clock()
            if required:assert a[0]>0,a
            else:assert a==(0,0),a
            if a[0]:
                ratios=[]
                for delay in (.1,.5,1.5):
                    start=time.monotonic_ns();time.sleep(delay);b=clock();elapsed=time.monotonic_ns()-start
                    assert a[0]==b[0] and b[1]>=a[1] and .85<=(b[1]-a[1])/elapsed<=1.15,(a,b,elapsed)
                    ratios.append(round((b[1]-a[1])/elapsed,4));a=b
                print(f"{mode}: calibrated {a[0]} Hz, idle elapsed ratios {ratios} PASS",flush=True)
            else:print(f"{mode}: unsupported invariant TSC fallback PASS",flush=True)
            assert b"exit 0" in command(b"run /bin/hello")
            b=clock();assert b[0]==a[0] and b[1]>=a[1]
            p.stdin.write(b"halt\r");receive(b"GhostOS halted")
        finally:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("image",type=Path)
    args=ap.parse_args();image=args.image.resolve(strict=True)
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    before=hashlib.sha256(image.read_bytes()).digest()
    for mode in ("BIOS","UEFI"):
        test(image,mode,"host,-invtsc",False);test(image,mode,"host,+invtsc,enforce",True)
    assert before==hashlib.sha256(image.read_bytes()).digest()

