#!/usr/bin/env python3
"""Pinned stock/candidate NVMe ext4 direct-I/O microbenchmark in disposable KVM guests."""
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

PIN={
    "stock":("7.3.7-arch1-1","5ea29028e71e13730053292d57e482d02512ef942f6504fc5db9ab89629f13f2"),
    "ghost":("7.3.7-arch1-1.1-ghostos","6d13cfe619398beaa74831d136cc57f4db51235d597d977f342c1e5ed3d18b5f"),
}
SCHED=("none","mq-deadline","kyber","bfq")
MODULES=("nvme-auth","nvme-keyring","nvme-core","nvme")
INIT=r"""
#define _GNU_SOURCE
#include <stdio.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <time.h>
#include <sys/syscall.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/reboot.h>
#include <sys/utsname.h>
#include <sys/statfs.h>
#include <linux/magic.h>
#define BLOCK 4096
#define N 2048
static long long ns(void) {
    struct timespec t;
    if(clock_gettime(CLOCK_MONOTONIC,&t)) _exit(10);
    return (long long)t.tv_sec*1000000000LL+t.tv_nsec;
}
static int fail(const char *where) {perror(where);return 1;}
static int makedir(const char *p) {return mkdir(p,0755) && errno!=EEXIST;}
int main(int argc,char **argv) {
    struct utsname u;
    struct statfs fs;
    char *buf=NULL,*check=NULL;
    const char *schedpath="/sys/block/nvme0n1/queue/scheduler";
    if(argc!=5 || uname(&u) || makedir("/sys") || makedir("/dev") ||
       makedir("/data") || mount("sysfs","/sys","sysfs",0,NULL) ||
       mount("devtmpfs","/dev","devtmpfs",0,NULL)) return fail("mount");
    FILE *f=fopen("/sys/module/module/parameters/sig_enforce","r");
    if(!f || fgetc(f)!='Y') return 2;
    fclose(f);
    for(int i=0;i<4;i++) {
        char name[32];snprintf(name,sizeof(name),"/module%d.ko",i);
        int fd=open(name,O_RDONLY|O_CLOEXEC);
        if(fd<0 || syscall(SYS_finit_module,fd,"",0)) return fail("signed module");
        close(fd);
    }
    for(int i=0;i<50 && access("/dev/nvme0n1",F_OK);i++) usleep(100000);
    if(mount("/dev/nvme0n1","/data","ext4",0,NULL) ||
       statfs("/data",&fs) || fs.f_type!=EXT4_SUPER_MAGIC) return fail("ext4");
    if(posix_memalign((void**)&buf,BLOCK,BLOCK) || posix_memalign((void**)&check,BLOCK,BLOCK)) return 3;
    int dir=open("/data",O_RDONLY|O_DIRECTORY);
    if(dir<0) return fail("directory");
    for(int i=1;i<argc;i++) {
        const char *s=argv[i];
        if(strcmp(s,"none")&&strcmp(s,"mq-deadline")&&strcmp(s,"kyber")&&strcmp(s,"bfq")) return 4;
        int fd=open(schedpath,O_WRONLY|O_CLOEXEC);
        if(fd<0 || write(fd,s,strlen(s))!=(ssize_t)strlen(s)) return fail("scheduler");
        close(fd);
        char state[256]={0},wanted[32];
        fd=open(schedpath,O_RDONLY|O_CLOEXEC);
        if(fd<0 || read(fd,state,sizeof(state)-1)<=0) return fail("scheduler read");
        close(fd);
        snprintf(wanted,sizeof(wanted),"[%s]",s);
        if(!strstr(state,wanted)) return 5;
        fd=open("/data/workload",O_RDWR|O_CREAT|O_EXCL|O_DIRECT|O_CLOEXEC,0600);
        if(fd<0) return fail("open direct");
        memset(buf,0x5a,BLOCK);
        long long start=ns();
        for(int j=0;j<N;j++) {
            memcpy(buf,&j,sizeof(j));
            if(pwrite(fd,buf,BLOCK,(off_t)j*BLOCK)!=BLOCK) return fail("write");
        }
        if(fsync(fd)) return fail("fsync");
        long long wr=ns()-start;
        start=ns();
        for(int j=0;j<N;j++) {
            int block=(j*1031)%N;
            if(pread(fd,check,BLOCK,(off_t)block*BLOCK)!=BLOCK) return fail("read");
            int got;memcpy(&got,check,sizeof(got));
            if(got!=block || (unsigned char)check[BLOCK-1]!=0x5a) return 6;
        }
        long long rd=ns()-start;
        if(close(fd) || unlink("/data/workload") || fsync(dir)) return fail("cleanup");
        printf("GHOST_STORAGE release=%s scheduler=%s write_ns=%lld read_ns=%lld sig_enforce=Y\n",u.release,s,wr,rd);
        fflush(stdout);
    }
    close(dir);free(buf);free(check);
    if(umount("/data")) return fail("unmount");
    puts("GHOST_STORAGE_DONE");fflush(stdout);reboot(RB_POWER_OFF);return 7;
}
"""
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def idle():
    p=subprocess.run(["/usr/bin/pgrep","-x","makepkg"],capture_output=True,timeout=5)
    if p.returncode!=1:raise ValueError("No active makepkg allowed")
def parse(output,release):
    rows=re.findall(rb"^GHOST_STORAGE release=([A-Za-z0-9._+-]+) scheduler=([a-z-]+) write_ns=([0-9]{1,16}) read_ns=([0-9]{1,16}) sig_enforce=Y\r?$",output,re.M)
    if len(rows)!=4 or {r[1].decode() for r in rows}!=set(SCHED) or output.splitlines().count(b"GHOST_STORAGE_DONE")!=1:
        raise ValueError("Incomplete scheduler evidence")
    result={}
    for r,s,w,d in rows:
        if r.decode()!=release or min(int(w),int(d))<=0:raise ValueError("Invalid guest measurement")
        result[s.decode()]={"write_fsync_ms":round(int(w)/1e6,3),"read_ms":round(int(d)/1e6,3)}
    return result
def ramfs(work,base,root):
    d=work/base;d.mkdir()
    shutil.copyfile(work/"init",d/"init")
    (d/"init").chmod(0o755)
    module_dir=root/"usr/lib/modules"/PIN[base][0]
    hashes={}
    for i,name in enumerate(MODULES):
        paths=list(module_dir.glob("kernel/**/"+name+".ko.zst"))
        if len(paths)!=1 or not paths[0].is_file() or paths[0].is_symlink():raise ValueError("Missing unique module "+name)
        p=paths[0]
        hashes[name]=sha(p)
        with (d/f"module{i}.ko").open("xb") as out:
            subprocess.run(["/usr/bin/zstd","-dq","-c",str(p)],stdout=out,check=True,timeout=10)
    names=b"init\0module0.ko\0module1.ko\0module2.ko\0module3.ko\0"
    raw=subprocess.run(["/usr/bin/cpio","--null","-o","-H","newc","--quiet"],input=names,cwd=d,check=True,capture_output=True,timeout=15).stdout
    dest=d/"initramfs.gz";dest.write_bytes(gzip.compress(raw,mtime=0))
    return dest,hashes
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stock",type=Path,required=True)
    p.add_argument("--ghost",type=Path,required=True)
    p.add_argument("--ghost-root",type=Path,required=True,help="Private extracted verified candidate module root")
    p.add_argument("--rounds",type=int,choices=(4,8),default=4)
    a=p.parse_args()
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise ValueError("Normal user with KVM required")
    idle()
    images={k:getattr(a,k).absolute() for k in PIN}
    for k,path in images.items():
        if not path.is_file() or path.is_symlink() or not 4096<path.stat().st_size<=64*1024*1024 or sha(path)!=PIN[k][1]:
            raise ValueError("Pinned image required: "+k)
    data={k:[] for k in PIN}
    with tempfile.TemporaryDirectory(prefix="ghostkernel-storage-") as tmp:
        work=Path(tmp)
        (work/"init.c").write_text(INIT)
        subprocess.run(["/usr/bin/gcc","-static","-O2","-Wall","-Wextra","-o",str(work/"init"),str(work/"init.c")],check=True,timeout=30)
        roots={"stock":Path("/"),"ghost":a.ghost_root.resolve()}
        ram={k:ramfs(work,k,roots[k]) for k in PIN}
        for k,path in images.items():
            shutil.copyfile(path,work/k/"bzImage")
            if sha(work/k/"bzImage")!=PIN[k][1]:raise ValueError("Image copy changed")
        template=work/"template.ext4"
        with template.open("xb") as f:f.truncate(128*1024*1024)
        subprocess.run(["/usr/bin/mke2fs","-q","-F","-t","ext4",str(template)],check=True,timeout=30)
        template_hash=sha(template)
        for i in range(a.rounds):
            order=("stock","ghost") if i%2==0 else ("ghost","stock")
            schedules=SCHED[i%4:]+SCHED[:i%4]
            for k in order:
                idle()
                disk=work/"guest.ext4"
                shutil.copyfile(template,disk)
                result=subprocess.run(["/usr/bin/nice","-n","10","/usr/bin/qemu-system-x86_64",
                    "-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","512","-nodefaults",
                    "-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot",
                    "-kernel",str(work/k/"bzImage"),"-initrd",str(ram[k][0]),
                    "-drive",f"file={disk},if=none,format=raw,id=testdisk,cache=none",
                    "-device","nvme,drive=testdisk,serial=ghostfixture",
                    "-append","console=ttyS0 rdinit=/init panic=1 quiet module.sig_enforce=1 -- "+" ".join(schedules)],
                    capture_output=True,timeout=60)
                if result.returncode or len(result.stdout)>1024*1024:raise ValueError("Guest failed: "+repr(result.stdout[-1000:]))
                try:rows=parse(result.stdout,PIN[k][0])
                except ValueError as e:raise ValueError(str(e)+": "+repr(result.stdout[:2500]+result.stdout[-1000:])) from e
                data[k].append({"round":i+1,"scheduler_order":list(schedules),"results":rows})
                disk.unlink()
        if sha(template)!=template_hash or any(sha(images[k])!=PIN[k][1] or sha(work/k/"bzImage")!=PIN[k][1] for k in PIN):raise ValueError("Input changed")
        evidence={k:{"initramfs_sha256":sha(ram[k][0]),"compressed_module_sha256":ram[k][1]} for k in PIN}
    idle()
    print(json.dumps({"scope":"Single-process queue-depth-one O_DIRECT ext4 workload on emulated NVMe, host file backed; not physical SSD performance or concurrent I/O.","images":PIN,"settings":{"rounds":a.rounds,"vcpus":1,"ram_mib":512,"disk_mib":128,"block_bytes":4096,"blocks":2048,"write_fsync":True,"host_cache":"none","scheduler_order":"cyclic balanced","network":False},"evidence":evidence,"template_sha256":template_hash,"qemu":subprocess.check_output(["/usr/bin/qemu-system-x86_64","--version"],text=True,timeout=5).splitlines()[0],"runs":data,"median":{k:{s:{f:round(statistics.median(r["results"][s][f] for r in rows),3) for f in ("write_fsync_ms","read_ms")} for s in SCHED} for k,rows in data.items()}},indent=2))
if __name__=="__main__":main()
