#!/usr/bin/env python3
"""Exercise opt-in restrictions in disposable KVM guests with a read-only I/O fixture."""
import argparse
import gzip
import hashlib
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
IMAGE_SHA="8605a05fd3a2ff85f9c2a16f8d0943aa0d1b8715e49d87e93e23cb70a7b5557b"
RELEASE="7.3.7-arch1-1.2-ghostos"
MARKERS=("UTS_ISOLATED","PID_ISOLATED","MOUNT_ISOLATED","NET_ISOLATED","IPC_ISOLATED","USERNS_BOUNDARY","CGROUP_PIDS","CGROUP_CPU","CGROUP_MEMORY","CGROUP_IO","CGROUP_PRIVILEGE","CAPS_DROPPED","CROSS_UID_DENIED","UNPRIV_UTS_DENIED","SYSCTL_DENIED","BPF_DENIED","DMESG_DENIED","KPTR_MASKED","LANDLOCK_ISOLATED","SECCOMP_DENIED")
def sha(path):
    with path.open("rb") as stream:return hashlib.file_digest(stream,"sha256").hexdigest()
def validate(code,output,mode):
    expected=[("GHOST_POLICY_"+m).encode() for m in MARKERS]
    expected.append(f"GHOST_POLICY_OK release={RELEASE} mode={mode}".encode())
    if code or len(output)>1024*1024:raise ValueError("Guest exit or output limit failure")
    lines=[re.sub(rb"^(?:\x1b\[[0-?]*[ -/]*[@-~])+",b"",line) for line in output.splitlines()]
    if [l for l in lines if l.startswith(b"GHOST_POLICY_")]!=expected:
        raise ValueError("Guest runtime policy evidence failed")
    return expected
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("image",type=Path);a=p.parse_args()
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):p.error("Normal user and KVM required")
    if a.image.is_symlink() or not a.image.is_file() or sha(a.image)!=IMAGE_SHA:p.error("Expected pinned 1.2 kernel image")
    with tempfile.TemporaryDirectory(prefix="ghostkernel-policy-") as tmp:
        d=Path(tmp);image=d/"bzImage"
        shutil.copyfile(a.image,image)
        if sha(image)!=IMAGE_SHA:raise ValueError("Image changed")
        subprocess.run(["/usr/bin/gcc","-static","-O2","-Wall","-Wextra","-Werror","-o",str(d/"init"),str(ROOT/"kernel/tests/runtime-security/init.c")],check=True,timeout=30)
        raw=subprocess.run(["/usr/bin/cpio","--null","-o","-H","newc","--quiet"],input=b"init\0",cwd=d,check=True,capture_output=True,timeout=15).stdout
        (d/"initramfs.gz").write_bytes(gzip.compress(raw,mtime=0))
        disk=d/"io.raw"
        with disk.open("xb") as stream:stream.truncate(16*1024*1024)
        disk_sha=sha(disk)
        for mode in ("BIOS","UEFI"):
            extra=[]
            if mode=="UEFI":
                shutil.copyfile("/usr/share/edk2/x64/OVMF_VARS.4m.fd",d/"vars.fd")
                extra=["-drive","if=pflash,format=raw,readonly=on,file=/usr/share/edk2/x64/OVMF_CODE.4m.fd","-drive",f"if=pflash,format=raw,file={d/'vars.fd'}"]
            log=d/(mode+".log")
            with log.open("wb") as stream:
                result=subprocess.run(["/usr/bin/nice","-n","15","/usr/bin/qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","512","-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot",*extra,"-drive",f"if=none,id=fixture,format=raw,readonly=on,file={disk}","-device","virtio-blk-pci,drive=fixture","-kernel",str(image),"-initrd",str(d/"initramfs.gz"),"-append","console=ttyS0 rdinit=/init panic=1 quiet module.sig_enforce=1 lockdown=integrity"],stdout=stream,stderr=subprocess.STDOUT,timeout=45)
            try:
                if log.stat().st_size>1024*1024:raise ValueError("Oversized log")
                markers=validate(result.returncode,log.read_bytes(),mode)
            except ValueError:
                with log.open("rb") as stream:
                    stream.seek(max(0,log.stat().st_size-4096));print(stream.read().decode(errors="replace"))
                raise
            for m in markers:print(m.decode(),flush=True)
        if sha(disk)!=disk_sha:raise ValueError("I/O fixture changed")
        if sha(a.image)!=IMAGE_SHA or sha(image)!=IMAGE_SHA:raise ValueError("Image changed")
    print("Guest-only runtime restrictions passed; host state untouched.")
if __name__=="__main__":main()
