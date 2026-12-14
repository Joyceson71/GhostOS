#!/usr/bin/env python3
"""Scale independent Ring-3 jobs across every available AP; check cleanup."""
import argparse, hashlib, os, re, select, shutil, subprocess, tempfile, time
from pathlib import Path
FW=Path("/usr/share/edk2/x64")
def test(image,mode,cpus,batches=3,cpu_model="host",atomic=False):
    with tempfile.TemporaryDirectory(prefix="ghost-scale-") as d:
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu",cpu_model,"-smp",str(cpus),"-m","128","-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot","-cdrom",str(image),"-boot","d"]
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
        def command(line,expect):
            p.stdin.write(line+b"\r");r=receive(b"ghost> ")
            assert expect in r,(mode,line,r)
            return r
        def pages():return int(re.search(rb"free pages: (\d+)",command(b"mem",b"free pages: "))[1])
        try:
            assert b"GHOST_NATIVE_BOOT_OK" in receive(b"ghost> ")
            r=command(b"acpi power",b"AML static subset:")
            assert f"Atomic physical allocator: {int(atomic)}\r\n".encode() in r,r
            command(b"smp scale",b"error -19\r\n")
            command(b"smp start",b"\r\nok\r\n")
            if cpus==1:
                command(b"smp scale",b"error -19\r\n")
            else:
                before=pages();times=[];peaks=[]
                for _ in range(batches):
                    start=time.monotonic_ns()
                    r=command(b"smp scale",b"\r\nok\r\n")
                    times.append((time.monotonic_ns()-start)/1e6)
                    m=re.search(rb"MP scale tasks: 16 CPU mask: (\d+) peak: (\d+) PASS",r)
                    assert m and int(m[1])==(1<<cpus)-2 and 1<=int(m[2])<=cpus-1,r
                    peaks.append(int(m[2]))
                    rows=re.findall(rb"MP task (\d+) CPU (\d+) slices (\d+) migrations (\d+) status (\d+)",r)
                    assert len(rows)==16,r
                    for i,row in enumerate(rows):
                        assert int(row[0])==i and int(row[1])==1+i%(cpus-1) and int(row[2])>=3 and int(row[3])==0 and int(row[4])==0,r
                    assert pages()==before
                command(b"smp user",b"\r\nok\r\n")
                command(b"smp tlb",b"TLB remap and unmap PASS")
                assert pages()==before
                print(f"{mode} {cpus} CPUs: 16 isolated tasks, peaks {peaks}, wall ms {[round(t,2) for t in times]}, exact page accounting PASS",flush=True)
            p.stdin.write(b"halt\r");receive(b"GhostOS halted")
        finally:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("image",type=Path);ap.add_argument("--batches",type=int,default=3)
    ap.add_argument("--atomic",action="store_true")
    args=ap.parse_args()
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    if not 1<=args.batches<=20:ap.error("batches must be 1..20")
    image=args.image.resolve(strict=True);before=hashlib.sha256(image.read_bytes()).digest()
    for mode,cpus in (("BIOS",2),("BIOS",4),("BIOS",8),("UEFI",4),("UEFI",8)):
        test(image,mode,cpus,args.batches,atomic=args.atomic)
    assert before==hashlib.sha256(image.read_bytes()).digest()
if __name__=="__main__":main()

