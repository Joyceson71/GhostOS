#!/usr/bin/env python3
"""Test trusted versus independently signed modules in a diskless guest."""
import gzip
import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
from compression import zstd
import tarfile

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("verifier",ROOT/"scripts/ghostkernel-verify-boot.py")
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
PACKAGE_SHA="86258e4680666bd06c4a5d9554f660ce16047b48e3225fb21a3e57e31047cac8"
IMAGE_SHA="6d13cfe619398beaa74831d136cc57f4db51235d597d977f342c1e5ed3d18b5f"
RELEASE="7.3.7-arch1-1.1-ghostos"
PATCHED=("7.3.7-arch1-1.2-ghostos","a192526ddfd7d26a203b535185a68adf300ab8123a14088ca7dd9477c840a83f","8605a05fd3a2ff85f9c2a16f8d0943aa0d1b8715e49d87e93e23cb70a7b5557b")
def candidate(patched=False):
    return PATCHED if patched else (RELEASE,PACKAGE_SHA,IMAGE_SHA)
INIT=r"""
#include <stdio.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/syscall.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#include <sys/reboot.h>
#include <string.h>
static int load(const char *path,int trusted) {
    int fd=open(path,O_RDONLY|O_CLOEXEC);
    if(fd<0)return 0;
    int r=syscall(SYS_finit_module,fd,"",0),e=errno;
    close(fd);
    if(trusted)return r==0;
    if(r!=-1 || (e!=ENOKEY && e!=EKEYREJECTED)) {
        fprintf(stderr,"Unexpected load result %s: %d errno=%d\n",path,r,e);return 0;
    }
    return 1;
}
int main(void) {
    struct utsname u;
    if(uname(&u) || strcmp(u.release,EXPECTED_RELEASE) ||
       mkdir("/sys",0755) || mount("sysfs","/sys","sysfs",0,NULL))return 1;
    FILE *f=fopen("/sys/module/module/parameters/sig_enforce","r");
    if(!f || fgetc(f)!='Y')return 2;
    fclose(f);
    if(!load("/unsigned.ko",0))return 3;
    puts("GHOST_TRUST_UNSIGNED_REJECTED");
    if(!load("/independent.ko",0))return 4;
    puts("GHOST_TRUST_INDEPENDENT_REJECTED");
    if(!load("/original.ko",1))return 5;
    puts("GHOST_TRUST_BUILTIN_ACCEPTED");
    printf("GHOST_TRUST_OK release=%s\n",u.release);
    fflush(stdout);reboot(RB_POWER_OFF);return 6;
}
"""
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def run(args,**kw):
    return subprocess.run(args,check=True,timeout=30,**kw)
def verify_guest_result(returncode, output, release=RELEASE):
    """Require all trust controls, in order, for the exact candidate."""
    expected=[b"GHOST_TRUST_UNSIGNED_REJECTED",b"GHOST_TRUST_INDEPENDENT_REJECTED",
              b"GHOST_TRUST_BUILTIN_ACCEPTED",("GHOST_TRUST_OK release="+release).encode()]
    if returncode or len(output)>1024*1024:
        raise ValueError("Guest exit or output limit failure")
    if [line for line in output.splitlines() if line.startswith(b"GHOST_TRUST_")]!=expected:
        raise ValueError("Guest trust markers missing, unexpected or out of order")
    return expected

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("package",type=Path)
    p.add_argument("sign_file",type=Path,help="Trusted locally compiled Kbuild sign-file utility")
    p.add_argument("--patched",action="store_true",help="Test the exact verified 1.2 package")
    a=p.parse_args()
    release,package_sha,image_sha=candidate(a.patched)
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise ValueError("Normal user and KVM required")
    if a.package.is_symlink() or not a.package.is_file() or sha(a.package)!=package_sha:raise ValueError("Exact selected development package required")
    sign=a.sign_file.resolve()
    if not sign.is_file() or not sign.is_relative_to(ROOT/"work/ghostkernel") or sign.name!="sign-file":raise ValueError("Expected local build lab sign-file")
    with tempfile.TemporaryDirectory(prefix="ghostkernel-module-trust-") as tmp:
        d=Path(tmp)
        prefix="usr/lib/modules/"+release+"/"
        with tarfile.open(a.package,"r|zst") as t:
            for m in t:
                if m.name in (prefix+"vmlinuz",prefix+"kernel/drivers/block/loop.ko.zst"):
                    if not m.isfile() or not 0<m.size<64*1024*1024:raise ValueError("Invalid member")
                    (d/Path(m.name).name).write_bytes(t.extractfile(m).read())
        if sha(d/"vmlinuz")!=image_sha:raise ValueError("Image mismatch")
        with zstd.open(d/"loop.ko.zst","rb") as f:raw=f.read(32*1024*1024+1)
        if len(raw)>32*1024*1024 or not raw.startswith(b"\x7fELF"):raise ValueError("Invalid module")
        unsigned=v.unsigned_fixture(raw)
        (d/"original.ko").write_bytes(raw)
        (d/"unsigned.ko").write_bytes(unsigned)
        (d/"independent.ko").write_bytes(unsigned)
        key=d/"lab.key";cert=d/"lab.crt"
        run(["/usr/bin/openssl","req","-new","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=GhostOS disposable untrusted module fixture/","-keyout",str(key),"-out",str(cert)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        key.chmod(0o600)
        run([str(sign),"sha512",str(key),str(cert),str(d/"independent.ko")])
        signed=(d/"independent.ko").read_bytes()
        if v.unsigned_fixture(signed)!=unsigned:raise ValueError("Signed module payload changed")
        trailer=len(signed)-len(v.SIGNATURE_MARKER)-12
        size=int.from_bytes(signed[trailer+8:trailer+12],"big")
        (d/"signature.der").write_bytes(signed[trailer-size:trailer])
        run(["/usr/bin/openssl","cms","-verify","-binary","-inform","DER","-in",str(d/"signature.der"),"-content",str(d/"unsigned.ko"),"-certfile",str(cert),"-noverify","-out",os.devnull],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        key.unlink()
        print("Independent signature cryptographically valid; temporary key removed before guest boot.",flush=True)
        (d/"init.c").write_text(INIT)
        run(["/usr/bin/gcc","-static","-O2","-Wall","-Wextra",'-DEXPECTED_RELEASE="'+release+'"',"-o",str(d/"init"),str(d/"init.c")])
        archive=run(["/usr/bin/cpio","--null","-o","-H","newc","--quiet"],input=b"init\0unsigned.ko\0independent.ko\0original.ko\0",cwd=d,capture_output=True).stdout
        (d/"initramfs.gz").write_bytes(gzip.compress(archive,mtime=0))
        result=subprocess.run(["/usr/bin/nice","-n","15","/usr/bin/qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","512","-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot","-kernel",str(d/"vmlinuz"),"-initrd",str(d/"initramfs.gz"),"-append","console=ttyS0 rdinit=/init panic=1 loglevel=0 module.sig_enforce=1"],capture_output=True,timeout=45)
        expected=verify_guest_result(result.returncode,result.stdout,release)
        for line in expected:print(line.decode(),flush=True)
        if sha(a.package)!=package_sha:raise ValueError("Package changed")
    print("No host module loaded or key enrolled; test key and guest files discarded.")
if __name__=="__main__":main()
