#!/usr/bin/env python3
"""Paired direct-kernel QEMU timing; not a desktop or hardware benchmark."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import tempfile
import time

INIT = r"""
#include <stdio.h>
#include <time.h>
#include <sys/utsname.h>
#include <sys/syscall.h>
#include <sys/reboot.h>
#include <unistd.h>
static long long ns(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) return -1;
    return (long long)t.tv_sec*1000000000LL+t.tv_nsec;
}
int main(void) {
    struct utsname u;
    if (uname(&u)) return 1;
    long long start=ns(), elapsed;
    if (start<0) return 2;
    for (int i=0;i<200000;i++) if (syscall(SYS_getpid)<=0) return 3;
    elapsed=ns()-start;
    if (elapsed<=0) return 4;
    printf("GHOST_BENCH release=%s syscall_ns=%lld\n",u.release,elapsed);
    fflush(stdout);
    sync();
    reboot(RB_POWER_OFF);
    return 5;
}
"""
EXPECTED={"stock":"7.3.7-arch1-1","ghost":"7.3.7-arch1-1.1-ghostos"}
HASHES={"stock":"5ea29028e71e13730053292d57e482d02512ef942f6504fc5db9ab89629f13f2",
        "ghost":"6d13cfe619398beaa74831d136cc57f4db51235d597d977f342c1e5ed3d18b5f"}
def image_pins(patched=False):
    releases=dict(EXPECTED)
    hashes=dict(HASHES)
    if patched:
        releases["ghost"]="7.3.7-arch1-1.2-ghostos"
        hashes["ghost"]="8605a05fd3a2ff85f9c2a16f8d0943aa0d1b8715e49d87e93e23cb70a7b5557b"
    return releases,hashes

def sha(path):
    with path.open("rb") as stream:return hashlib.file_digest(stream,"sha256").hexdigest()

def compiling():
    result=subprocess.run(["/usr/bin/pgrep","-x","makepkg"],capture_output=True,timeout=5)
    if result.returncode not in (0,1):raise ValueError("Cannot determine build state")
    return result.returncode==0

def parse(output,release):
    matches=re.findall(rb"^GHOST_BENCH release=([A-Za-z0-9._+-]+) syscall_ns=([0-9]{1,16})\r?$",output,re.M)
    if len(matches)!=1 or matches[0][0].decode()!=release or int(matches[0][1])<=0:
        raise ValueError("Missing or wrong guest benchmark marker")
    return int(matches[0][1])

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock",type=Path,required=True)
    parser.add_argument("--ghost",type=Path,required=True)
    parser.add_argument("--rounds",type=int,default=5,choices=range(3,11))
    parser.add_argument("--exploratory",action="store_true",help="Allow noisy measurements during a build")
    parser.add_argument("--patched",action="store_true",help="Use the exact verified 1.2 image instead of 1.1")
    args=parser.parse_args()
    expected,pins=image_pins(args.patched)
    if os.geteuid()==0:raise ValueError("Run as an ordinary user")
    if not os.access("/dev/kvm",os.R_OK|os.W_OK):raise ValueError("KVM required")
    active=compiling()
    if active and not args.exploratory:raise ValueError("makepkg is running; benchmark after build or explicitly use --exploratory")
    paths={key:getattr(args,key).absolute() for key in expected}
    for path in paths.values():
        if not path.is_file() or path.is_symlink() or not 4096<path.stat().st_size<=64*1024*1024:
            raise ValueError("Regular bounded kernel image required")
    hashes={key:sha(path) for key,path in paths.items()}
    if hashes!=pins:raise ValueError("Expected exact pinned kernel images")
    data={key:[] for key in expected}
    with tempfile.TemporaryDirectory(prefix="ghostkernel-benchmark-") as tmp:
        work=Path(tmp)
        (work/"init.c").write_text(INIT)
        subprocess.run(["/usr/bin/gcc","-static","-O2","-Wall","-Wextra","-o",str(work/"init"),str(work/"init.c")],check=True,timeout=30)
        archive=subprocess.run(["/usr/bin/cpio","--null","-o","-H","newc","--quiet"],input=b"init\0",cwd=work,check=True,capture_output=True,timeout=15).stdout
        ramfs=work/"initramfs.gz";ramfs.write_bytes(gzip.compress(archive,mtime=0))
        for round_number in range(args.rounds):
            order=("stock","ghost") if round_number%2==0 else ("ghost","stock")
            for key in order:
                if compiling() and not args.exploratory:raise ValueError("Build started during benchmark")
                start=time.monotonic_ns()
                result=subprocess.run(["/usr/bin/nice","-n","10","/usr/bin/qemu-system-x86_64",
                    "-accel","kvm","-cpu","host","-smp","1","-m","512","-nodefaults",
                    "-display","none","-serial","stdio","-monitor","none","-nic","none",
                    "-no-reboot","-kernel",str(paths[key]),"-initrd",str(ramfs),
                    "-append","console=ttyS0 rdinit=/init panic=1 quiet"],
                    capture_output=True,timeout=45)
                elapsed=time.monotonic_ns()-start
                if result.returncode or len(result.stdout)>1024*1024:raise ValueError("Guest run failed")
                syscall=parse(result.stdout,expected[key])
                data[key].append({"round":round_number+1,"vm_wall_ms":round(elapsed/1e6,3),"syscall_ns_per_call":round(syscall/200000,3)})
        ramfs_hash=sha(ramfs)
    if hashes!={key:sha(path) for key,path in paths.items()}:raise ValueError("Kernel image changed")
    active_end=compiling()
    if active_end and not args.exploratory:raise ValueError("Build started during benchmark")
    report={"scope":"Direct kernel + minimal initramfs; not full system boot, responsiveness, power or application performance.",
        "exploratory":args.exploratory,"build_active_at_start":active,"build_active_at_end":active_end,
        "releases":expected,"image_sha256":hashes,"initramfs_sha256":ramfs_hash,
        "qemu":subprocess.check_output(["/usr/bin/qemu-system-x86_64","--version"],text=True,timeout=5).splitlines()[0],
        "settings":{"accelerator":"kvm","vcpus":1,"ram_mib":512,"rounds":args.rounds,"syscalls_per_guest":200000,"alternating_order":True,"no_disk_or_network":True},
        "runs":data,"median":{key:{field:round(statistics.median(row[field] for row in rows),3)
            for field in ("vm_wall_ms","syscall_ns_per_call")} for key,rows in data.items()},
        "note":"VM wall time includes QEMU startup and shutdown. Host contention and guest scheduling affect both metrics. No performance claim from exploratory runs."}
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    main()
