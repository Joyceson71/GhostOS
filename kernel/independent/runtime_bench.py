#!/usr/bin/env python3
"""Compare runtime microbenchmarks in identical disposable KVM guests."""
import argparse, hashlib, os, re, statistics, subprocess
from pathlib import Path
PATTERN=rb"RUNTIMEBENCH crc=([0-9a-f]{16}) tables=([0-9a-f]{16}) yield=([0-9a-f]{16})"
def boot(image):
    cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128","-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot","-device","isa-debug-exit,iobase=0xf4,iosize=4","-cdrom",str(image),"-boot","d"]
    r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=60)
    m=re.search(PATTERN,r.stdout)
    if r.returncode!=33 or not m:raise RuntimeError((r.returncode,r.stdout[-3000:]))
    return tuple(int(x,16) for x in m.groups())
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("baseline",type=Path);ap.add_argument("candidate",type=Path)
    ap.add_argument("--runs",type=int,default=7)
    args=ap.parse_args()
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    if not 3<=args.runs<=30:ap.error("runs must be 3..30")
    paths=[p.resolve(strict=True) for p in (args.baseline,args.candidate)]
    before=[hashlib.sha256(p.read_bytes()).digest() for p in paths]
    samples=[[],[]]
    for i in range(args.runs):
        for j in (0,1) if i%2==0 else (1,0):
            result=boot(paths[j]);samples[j].append(result)
            print(f"{'baseline' if j==0 else 'candidate'} {i+1}: {result}",flush=True)
    for k,label in enumerate(("CRC32 snapshots","page-table create/destroy","single-runnable yield")):
        a,b=[statistics.median(r[k] for r in group) for group in samples]
        print(f"{label}: median guest TSC ticks {a:.0f} -> {b:.0f}; {a/b:.2f}x; {(1-b/a)*100:.1f}% reduction",flush=True)
    assert before==[hashlib.sha256(p.read_bytes()).digest() for p in paths]
if __name__=="__main__":main()

