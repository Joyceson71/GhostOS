#!/usr/bin/env python3
"""BSP console idle CPU usage and bounded input-latency regression."""
import argparse, hashlib, os, re, select, shutil, statistics, subprocess, tempfile, time
from pathlib import Path
FW=Path("/usr/share/edk2/x64")
def trial(image,mode,new,expect_magazine=False,cpus=1,require_pcid=False):
    with tempfile.TemporaryDirectory(prefix="ghost-idle-") as d:
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp",str(cpus),"-m","128","-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot","-cdrom",str(image),"-boot","d"]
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
        def cpu_ticks():
            fields=Path(f"/proc/{p.pid}/stat").read_text().rsplit(")",1)[1].split()
            return int(fields[11])+int(fields[12])
        def power():
            r=command(b"acpi power",b"Power control: read-only discovery; HLT idle only")
            supported,enabled=map(int,re.search(rb"PCID supported: (\d+)\r\nPCID enabled: (\d+)",r).groups())
            assert enabled<=supported
            events=int(re.search(rb"BSP idle timer wakeups: (\d+)",r)[1])
            ticks=int(re.search(rb"BSP scheduler ticks: (\d+)",r)[1])
            return events,ticks,supported,enabled
        try:
            assert b"GHOST_NATIVE_BOOT_OK" in receive(b"ghost> ")
            if new:before=power()
            start=cpu_ticks();time.sleep(2);idle=cpu_ticks()-start
            if new:
                after=power()
                assert after[0]>before[0] and after[1]==before[1],(before,after)
                if require_pcid:assert after[2:]==(1,1),after
                print(f"{mode}: one-shot wakes +{after[0]-before[0]}, scheduler ticks unchanged; PCID supported/enabled {after[2:]}",flush=True)
            times=[]
            for _ in range(12):
                time.sleep(.01);start=time.monotonic_ns()
                command(b"uname",b"GhostOS 0.0.41 x86_64")
                times.append(time.monotonic_ns()-start)
            value=b"x"*90
            command(b"write /tmp/long "+value,b"\r\nok\r\n")
            command(b"cat /tmp/long",value+b"\r\n")
            command(b"run /bin/hello",b"exit 0\r\n")
            if cpus>1:
                command(b"smp start",b"\r\nok\r\n")
                before_pages=int(re.search(rb"free pages: (\d+)",command(b"mem",b"free pages: "))[1])
                for _ in range(3):command(b"smp run",f"SMP jobs completed: {cpus*4}\r\n".encode())
                command(b"smp user",b"MP batches: 1\r\n")
                r=command(b"smp perf",b"table reserve/free/hits/misses")
                rows=[tuple(map(int,m)) for m in re.findall(rb"CPU (\d+) table reserve/free/hits/misses (\d+)/(\d+)/(\d+)/(\d+)",r)]
                assert len(rows)==cpus-1,r
                if expect_magazine:assert all(reserve==8 and free==reserve and hits>0 for _,reserve,free,hits,_ in rows),r
                else:assert all(reserve==free==hits==miss==0 for _,reserve,free,hits,miss in rows),r
                assert int(re.search(rb"free pages: (\d+)",command(b"mem",b"free pages: "))[1])==before_pages
                command(b"smp tlb",b"TLB remap and unmap PASS")
                print(f"{mode} {cpus} CPUs: table magazines {rows}",flush=True)
            p.stdin.write(b"halt\r");receive(b"GhostOS halted")
            return idle,statistics.median(times)
        finally:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("baseline",type=Path);ap.add_argument("candidate",type=Path)
    ap.add_argument("--magazine",type=Path);ap.add_argument("--runs",type=int,default=5)
    ap.add_argument("--require-pcid",action="store_true",help="Require actual PCID support and enablement in experimental image")
    args=ap.parse_args()
    if args.require_pcid and not args.magazine:ap.error("--require-pcid requires --magazine")
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    if not 3<=args.runs<=20:ap.error("runs must be 3..20")
    paths=[p.resolve(strict=True) for p in (args.baseline,args.candidate)]
    mag=args.magazine.resolve(strict=True) if args.magazine else None
    images=paths+([mag] if mag else [])
    before=[hashlib.sha256(p.read_bytes()).digest() for p in images];samples=[[],[]]
    for i in range(args.runs):
        for j in (0,1) if i%2==0 else (1,0):
            r=trial(paths[j],"BIOS",j==1);samples[j].append(r)
            print(f"{'baseline' if j==0 else 'candidate'} {i+1}: {r}",flush=True)
    for k,label in enumerate(("two-second idle CPU clock ticks","median command round-trip ns")):
        a,b=[statistics.median(r[k] for r in group) for group in samples]
        print(f"{label}: median {a:.0f} -> {b:.0f}, {(1-b/a)*100:.1f}% reduction",flush=True)
    trial(paths[1],"UEFI",True,cpus=4)
    if mag:
        for mode,cpus in (("BIOS",2),("BIOS",4),("UEFI",4),("BIOS",8)):
            trial(mag,mode,True,True,cpus,args.require_pcid)
    assert before==[hashlib.sha256(p.read_bytes()).digest() for p in images]
if __name__=="__main__":main()

