#!/usr/bin/env python3
"""Diskless KVM check of the GhostKernel 1.2/1.3 tick ABI and old-image controls."""
import argparse
import gzip
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

RELEASES={"patched":"7.3.7-arch1-1.2-ghostos","old":"7.3.7-arch1-1.1-ghostos","headers":"7.3.7-arch1-1.3-ghostos"}
OLD_SHA="6d13cfe619398beaa74831d136cc57f4db51235d597d977f342c1e5ed3d18b5f"
INIT=r"""
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#include <sys/reboot.h>
int main(int argc,char **argv) {
    const char *path="/sys/kernel/ghostos_tick_hz";
    struct utsname u;
    struct stat s;
    char buf[16]={0};
    if(argc!=2 || uname(&u) || mkdir("/sys",0755) ||
        mount("sysfs","/sys","sysfs",0,NULL)) return 1;
    if(!strcmp(argv[1],"old")) {
        if(stat(path,&s)!=-1 || errno!=ENOENT) return 2;
        printf("GHOST_TICK_ABI release=%s absent=yes\n",u.release);
    } else if(!strcmp(argv[1],"patched")) {
        if(stat(path,&s) || !S_ISREG(s.st_mode) || (s.st_mode&0777)!=0444) return 3;
        int fd=open(path,O_RDONLY|O_CLOEXEC);
        if(fd<0 || read(fd,buf,sizeof(buf)-1)!=4 || strcmp(buf,"250\n") ||
            read(fd,buf,sizeof(buf))!=0) return 4;
        close(fd);
        fd=open(path,O_WRONLY|O_CLOEXEC);
        if(fd>=0) {close(fd);return 5;}
        if(errno!=EACCES && errno!=EPERM && errno!=EROFS) return 6;
        printf("GHOST_TICK_ABI release=%s value=250 mode=0444 write_denied=yes\n",u.release);
    } else return 7;
    fflush(stdout);reboot(RB_POWER_OFF);return 8;
}
"""
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def marker(mode):
    return ("GHOST_TICK_ABI release="+RELEASES[mode]+(" absent=yes" if mode=="old" else " value=250 mode=0444 write_denied=yes")).encode()
def validate(output,mode):
    # OVMF can emit CSI terminal setup sequences before the first guest line.
    clean=[re.sub(rb"^(?:\x1b\[[0-?]*[ -/]*[@-~])+",b"",x) for x in output.splitlines()]
    lines=[x for x in clean if x.startswith(b"GHOST_TICK_ABI ")]
    if lines!=[marker(mode)]:raise ValueError("Missing, duplicate or unexpected guest ABI evidence")
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("image",type=Path)
    modes=p.add_mutually_exclusive_group()
    modes.add_argument("--old-control",action="store_true")
    modes.add_argument("--headers-candidate",action="store_true")
    a=p.parse_args()
    mode="old" if a.old_control else ("headers" if a.headers_candidate else "patched")
    guest_mode="old" if mode=="old" else "patched"
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise ValueError("Normal user and KVM required")
    if a.image.is_symlink() or not a.image.is_file() or not 4096<a.image.stat().st_size<=64*1024*1024:raise ValueError("Expected regular bounded image")
    digest=sha(a.image)
    if mode=="old" and digest!=OLD_SHA:raise ValueError("Unexpected old control image")
    with tempfile.TemporaryDirectory(prefix="ghostkernel-tick-abi-") as tmp:
        work=Path(tmp);image=work/"bzImage";shutil.copyfile(a.image,image)
        if sha(image)!=digest:raise ValueError("Image changed")
        (work/"init.c").write_text(INIT)
        subprocess.run(["/usr/bin/gcc","-static","-O2","-Wall","-Wextra","-o",str(work/"init"),str(work/"init.c")],check=True,timeout=30)
        raw=subprocess.run(["/usr/bin/cpio","--null","-o","-H","newc","--quiet"],input=b"init\0",cwd=work,check=True,capture_output=True,timeout=15).stdout
        ram=work/"initramfs.gz";ram.write_bytes(gzip.compress(raw,mtime=0))
        for firmware in ("BIOS","UEFI"):
            extra=[]
            if firmware=="UEFI":
                code=Path("/usr/share/edk2/x64/OVMF_CODE.4m.fd")
                var=work/"vars.fd";shutil.copyfile("/usr/share/edk2/x64/OVMF_VARS.4m.fd",var)
                extra=["-drive",f"if=pflash,format=raw,readonly=on,file={code}","-drive",f"if=pflash,format=raw,file={var}"]
            result=subprocess.run(["/usr/bin/nice","-n","10","/usr/bin/qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","512","-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot",*extra,"-kernel",str(image),"-initrd",str(ram),"-append","console=ttyS0 rdinit=/init panic=1 loglevel=0 -- "+guest_mode],capture_output=True,timeout=45)
            if result.returncode or len(result.stdout)>1048576:raise ValueError("Guest failed")
            try:validate(result.stdout,mode)
            except ValueError as exc:raise ValueError(str(exc)+": "+repr(result.stdout[-3000:])) from exc
            print(firmware+": "+marker(mode).decode(),flush=True)
        if sha(image)!=digest or sha(a.image)!=digest:raise ValueError("Image changed during test")
    print("Image SHA-256:",digest)
    print("Minimal ABI smoke test only; no signed package or installed-system validation.")
if __name__=="__main__":main()
