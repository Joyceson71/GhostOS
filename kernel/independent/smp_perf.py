#!/usr/bin/env python3
"""Compare AP dispatch workload, VM CPU consumption and wake diagnostics."""
import argparse, hashlib, os, re, select, shutil, statistics, subprocess, tempfile, time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
FW=Path("/usr/share/edk2/x64")
def trial(image,mode,cpus,candidate,batches=5):
    with tempfile.TemporaryDirectory(prefix="ghost-smp-perf-") as d:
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
        def pages():
            return int(re.search(rb"free pages: (\d+)",command(b"mem",b"free pages: "))[1])
        try:
            assert b"GHOST_NATIVE_BOOT_OK" in receive(b"ghost> ")
            command(b"smp start",b"\r\nok\r\n")
            before=pages()
            start=time.monotonic_ns();cpu_start=cpu_ticks()
            for i in range(1,batches+1):
                r=command(b"smp user",f"MP batches: {i}\r\n".encode())
                assert b"\r\nok\r\n" in r
            wall=time.monotonic_ns()-start;cpu=cpu_ticks()-cpu_start
            assert pages()==before
            if candidate:
                # AP-local address-space creation/destruction exercises frame reuse.
                for _ in range(3):command(b"smp run",f"SMP jobs completed: {cpus*4}\r\n".encode())
                assert pages()==before
                r=command(b"smp perf",b"frame-cache hits")
                rows=re.findall(rb"CPU (\d+) scheduler dispatches (\d+) empty-lock skips (\d+) idle halts (\d+) frame-cache hits (\d+) misses (\d+)",r)
                assert len(rows)==cpus-1,r
                totals=[sum(int(row[i]) for row in rows) for i in range(1,6)]
                assert all(totals[i]>0 for i in (0,2,3,4)),r
                if cpus>=4:assert totals[1]>0,r
                print(f"{mode} {cpus} CPUs: dispatch/skip/halt/cache-hit/miss {totals}",flush=True)
                r=command(b"smp latency",b"\r\nok\r\n")
                latency=re.findall(rb"CPU (\d+) IPI round-trip TSC min/avg/max (\d+)/(\d+)/(\d+)",r)
                assert len(latency)==cpus-1 and all(0<int(a)<=int(b)<=int(c) for _,a,b,c in latency),r
                print(f"{mode} {cpus} CPUs: IPI RTT ticks "+str([tuple(map(int,row)) for row in latency]),flush=True)
                command(b"smp tlb",b"TLB remap and unmap PASS")
                command(b"smp run",f"SMP jobs completed: {cpus*4}\r\n".encode())
                assert pages()==before
            p.stdin.write(b"halt\r");receive(b"GhostOS halted")
            return wall,cpu
        finally:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("baseline",type=Path);ap.add_argument("candidate",type=Path)
    ap.add_argument("--runs",type=int,default=5);args=ap.parse_args()
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    if not 3<=args.runs<=20:ap.error("runs must be 3..20")
    paths=[p.resolve(strict=True) for p in (args.baseline,args.candidate)]
    hashes=[hashlib.sha256(p.read_bytes()).digest() for p in paths];samples=[[],[]]
    for i in range(args.runs):
        for j in (0,1) if i%2==0 else (1,0):
            r=trial(paths[j],"BIOS",4,j==1);samples[j].append(r)
            print(f"{'baseline' if j==0 else 'candidate'} {i+1}: {r}",flush=True)
    for k,label in enumerate(("five SMP batches wall ns","QEMU process CPU clock ticks")):
        a,b=[statistics.median(r[k] for r in group) for group in samples]
        print(f"{label}: median {a:.0f} -> {b:.0f}, {(1-b/a)*100:.1f}% reduction",flush=True)
    for mode,cpus in (("UEFI",4),("BIOS",2),("BIOS",8)):
        trial(paths[1],mode,cpus,True)
        print(f"{mode} {cpus} CPUs: scheduler/idle/cache/latency PASS",flush=True)
    assert hashes==[hashlib.sha256(p.read_bytes()).digest() for p in paths]
if __name__=="__main__":main()

