#!/usr/bin/env python3
"""Compare boot-to-shell and committed snapshot timings in disposable guests."""
import argparse, hashlib, os, select, statistics, subprocess, tempfile, time
from pathlib import Path
from mkghostdisk import create
def trial(image):
    with tempfile.TemporaryDirectory(prefix="ghost-io-bench-") as work:
        disk=Path(work)/"disk.raw";create(disk)
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128","-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot","-cdrom",str(image),"-boot","d","-drive",f"if=none,id=d,format=raw,cache=writeback,file={disk}","-device","virtio-blk-pci,drive=d,disable-modern=on"]
        start=time.monotonic_ns()
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        buf=bytearray()
        def receive(marker):
            deadline=time.monotonic()+45
            while marker not in buf:
                left=deadline-time.monotonic()
                if left<=0 or not select.select([p.stdout],[],[],left)[0]:raise RuntimeError(bytes(buf[-2000:]))
                b=os.read(p.stdout.fileno(),4096)
                if not b:raise RuntimeError(bytes(buf[-2000:]))
                buf.extend(b)
                if len(buf)>1024*1024:raise RuntimeError("log limit")
            end=buf.index(marker)+len(marker);r=bytes(buf[:end]);del buf[:end];return r
        def command(line,expect):
            p.stdin.write(line+b"\r");r=receive(b"ghost> ")
            if expect not in r:raise RuntimeError(r)
        try:
            boot=receive(b"ghost> ")
            elapsed=time.monotonic_ns()-start
            assert b"GHOST_NATIVE_BOOT_OK" in boot and b"GhostFS prepared volume" in boot
            command(b"write /tmp/bench sample",b"\r\nok\r\n")
            start=time.monotonic_ns()
            for i in range(1,5):command(b"sync",f"saved generation {i}\r\n".encode())
            sync=time.monotonic_ns()-start
            p.stdin.write(b"halt\r");receive(b"GhostOS halted\r\n")
            return elapsed,sync
        finally:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("baseline",type=Path);ap.add_argument("candidate",type=Path)
    ap.add_argument("--runs",type=int,default=7);args=ap.parse_args()
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    if not 3<=args.runs<=30:ap.error("runs must be 3..30")
    paths=[p.resolve(strict=True) for p in (args.baseline,args.candidate)]
    before=[hashlib.sha256(p.read_bytes()).digest() for p in paths];samples=[[],[]]
    for i in range(args.runs):
        for j in (0,1) if i%2==0 else (1,0):
            result=trial(paths[j]);samples[j].append(result)
            print(f"{'baseline' if j==0 else 'candidate'} {i+1}: {result}",flush=True)
    for k,label in enumerate(("BIOS boot-to-shell","four snapshot commits")):
        a,b=[statistics.median(r[k] for r in group) for group in samples]
        print(f"{label}: median {a/1e6:.2f} -> {b/1e6:.2f} ms; {a/b:.2f}x; {(1-b/a)*100:.1f}% reduction",flush=True)
    assert before==[hashlib.sha256(p.read_bytes()).digest() for p in paths]
if __name__=="__main__":main()

