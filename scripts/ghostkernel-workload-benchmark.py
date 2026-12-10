#!/usr/bin/env python3
"""Compare pinned stock, GhostKernel and optional hardened GhostKernel in KVM."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import tempfile
import time

INIT = r"""
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <time.h>
#include <sys/utsname.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <sys/reboot.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <string.h>
#define ROUNDS 20000
#define BYTES (16UL*1024*1024)
#define MAPS 32
static long long ns(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) _exit(11);
    return (long long)t.tv_sec*1000000000LL+t.tv_nsec;
}
static void transfer(int fd,char *c,int write_mode) {
    if ((write_mode?write(fd,c,1):read(fd,c,1))!=1) _exit(12);
}
int main(void) {
    struct utsname u;
    int a[2],b[2],status;
    char c='x';
    if (uname(&u) || pipe(a) || pipe(b)) return 1;
    pid_t child=fork();
    if (child<0) return 2;
    if (child==0) {
        close(a[1]);close(b[0]);
        for (int i=0;i<ROUNDS;i++) {transfer(a[0],&c,0);transfer(b[1],&c,1);}
        _exit(0);
    }
    close(a[0]);close(b[1]);
    long long start=ns();
    for (int i=0;i<ROUNDS;i++) {transfer(a[1],&c,1);transfer(b[0],&c,0);}
    long long ping=ns()-start;
    close(a[1]);close(b[0]);
    if (waitpid(child,&status,0)!=child || !WIFEXITED(status) || WEXITSTATUS(status)) return 3;
    start=ns();
    for (int i=0;i<MAPS;i++) {
        volatile unsigned char *mem=mmap(NULL,BYTES,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
        if (mem==MAP_FAILED) return 4;
        if (madvise((void*)mem,BYTES,MADV_NOHUGEPAGE)) return 5;
        for (size_t j=0;j<BYTES;j+=4096) mem[j]=(unsigned char)i;
        if (munmap((void*)mem,BYTES)) return 6;
    }
    long long memory=ns()-start;
    printf("GHOST_WORKLOAD release=%s ping_ns=%lld map_ns=%lld\n",u.release,ping,memory);
    fflush(stdout);reboot(RB_POWER_OFF);return 7;
}
"""
PIN={
    "stock":("7.3.7-arch1-1","5ea29028e71e13730053292d57e482d02512ef942f6504fc5db9ab89629f13f2"),
    "ghost":("7.3.7-arch1-1.1-ghostos","6d13cfe619398beaa74831d136cc57f4db51235d597d977f342c1e5ed3d18b5f"),
}
PATCHED=("7.3.7-arch1-1.2-ghostos","8605a05fd3a2ff85f9c2a16f8d0943aa0d1b8715e49d87e93e23cb70a7b5557b")
def image_pins(patched=False):
    return dict(PIN,ghost=PATCHED) if patched else dict(PIN)
MODES=("stock","ghost","hardened")
HARDENING="lockdown=integrity module.sig_enforce=1 init_on_alloc=1 init_on_free=1"
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def idle():
    p=subprocess.run(["/usr/bin/pgrep","-x","makepkg"],capture_output=True,timeout=5)
    if p.returncode!=1:raise ValueError("Benchmark requires no active makepkg")
def parse(output,release,hardened=False):
    matches=re.findall(rb"^GHOST_WORKLOAD release=([A-Za-z0-9._+-]+) ping_ns=([0-9]{1,16}) map_ns=([0-9]{1,16})\r?$",output,re.M)
    if len(matches)!=1 or matches[0][0].decode()!=release or min(map(int,matches[0][1:]))<=0:
        raise ValueError("Invalid guest workload result")
    if hardened and b"heap alloc:on, heap free:on" not in output:
        raise ValueError("Requested memory initialization not confirmed")
    return tuple(map(int,matches[0][1:]))
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock",type=Path,required=True)
    parser.add_argument("--ghost",type=Path,required=True)
    parser.add_argument("--rounds",type=int,choices=(3,6,9),default=6)
    parser.add_argument("--patched",action="store_true",help="Use the exact verified 1.2 image instead of 1.1")
    args=parser.parse_args()
    pins=image_pins(args.patched)
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise ValueError("Normal user and KVM required")
    idle()
    paths={k:getattr(args,k).absolute() for k in pins}
    for k,p in paths.items():
        if not p.is_file() or p.is_symlink() or not 4096<p.stat().st_size<=64*1024*1024 or sha(p)!=pins[k][1]:
            raise ValueError("Expected exact pinned kernel: "+k)
    data={k:[] for k in MODES}
    with tempfile.TemporaryDirectory(prefix="ghostkernel-workload-") as tmp:
        work=Path(tmp)
        for k,p in paths.items():
            shutil.copyfile(p,work/k)
            if sha(work/k)!=pins[k][1]:raise ValueError("Image copy changed")
        (work/"init.c").write_text(INIT)
        subprocess.run(["/usr/bin/gcc","-static","-O2","-Wall","-Wextra","-o",str(work/"init"),str(work/"init.c")],check=True,timeout=30)
        raw=subprocess.run(["/usr/bin/cpio","--null","-o","-H","newc","--quiet"],input=b"init\0",cwd=work,check=True,capture_output=True,timeout=15).stdout
        ramfs=work/"initramfs.gz";ramfs.write_bytes(gzip.compress(raw,mtime=0))
        for i in range(args.rounds):
            # Balanced order; each mode occupies each position once per 3 rounds.
            for mode in MODES[i%3:]+MODES[:i%3]:
                idle()
                base="stock" if mode=="stock" else "ghost"
                params="console=ttyS0 rdinit=/init panic=1 loglevel=7"
                if mode=="hardened":params+=" "+HARDENING
                start=time.monotonic_ns()
                result=subprocess.run(["/usr/bin/nice","-n","10","/usr/bin/qemu-system-x86_64",
                    "-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","512","-nodefaults",
                    "-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot",
                    "-kernel",str(work/base),"-initrd",str(ramfs),"-append",params],capture_output=True,timeout=45)
                wall=time.monotonic_ns()-start
                if result.returncode or len(result.stdout)>1024*1024:raise ValueError("Guest workload failed")
                ping,memory=parse(result.stdout,pins[base][0],mode=="hardened")
                data[mode].append({"round":i+1,"pipe_roundtrip_us":round(ping/20000/1000,3),"map_touch_unmap_ms":round(memory/1e6,3),"vm_wall_ms":round(wall/1e6,3)})
        ramfs_hash=sha(ramfs)
        for k,p in paths.items():
            if sha(p)!=pins[k][1] or sha(work/k)!=pins[k][1]:raise ValueError("Image changed")
    idle()
    report={"scope":"Single-vCPU KVM microbenchmarks; not desktop scheduling, real power, storage or application performance.",
        "settings":{"rounds":args.rounds,"vcpus":1,"ram_mib":512,"pipe_roundtrips":20000,"maps":32,"map_mib":16,"touch_stride_bytes":4096,"transparent_hugepages_disabled_for_mapping":True,"order":"cyclic balanced","hardened_cmdline":HARDENING,"no_disk_or_network":True},
        "images":{k:{"release":v[0],"sha256":v[1]} for k,v in pins.items()},
        "initramfs_sha256":ramfs_hash,"qemu":subprocess.check_output(["/usr/bin/qemu-system-x86_64","--version"],text=True,timeout=5).splitlines()[0],
        "runs":data,"median":{k:{f:round(statistics.median(x[f] for x in rows),3) for f in ("pipe_roundtrip_us","map_touch_unmap_ms","vm_wall_ms")} for k,rows in data.items()}}
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
