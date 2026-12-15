#!/usr/bin/env python3
"""Exercise actual emulated VT-d DMA permissions, not software bounds checks."""
import argparse, hashlib, os, select, shutil, subprocess, tempfile, time, zlib
from pathlib import Path
FW=Path("/usr/share/edk2/x64")
class PreKernelTimeout(AssertionError):
    pass

def test(image,mode,with_iommu=True):
    for attempt in range(2):
        try:return test_once(image,mode,with_iommu)
        except PreKernelTimeout:
            if attempt:raise
            print(mode+": pre-kernel firmware timeout; retrying with fresh disposable media",flush=True)

def test_once(image,mode,with_iommu=True):
    with tempfile.TemporaryDirectory(prefix="ghost-vtd-") as d:
        root=Path(d);disk=root/"nvme.raw"
        payload=bytes(i%251 for i in range(512))
        with disk.open("xb") as f:f.write(payload);f.truncate(4*1024*1024)
        before=hashlib.sha256(disk.read_bytes()).digest()
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128",
            "-nodefaults","-device","VGA","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot",
            "-cdrom",str(image),"-boot","d","-drive",f"if=none,id=nv,format=raw,file={disk}","-device","nvme,drive=nv,serial=VTDMODE",
            "-device","qemu-xhci,id=xhci,p3=0,p2=2"]
        if with_iommu:cmd+=["-device","intel-iommu,intremap=off"]
        if mode=="UEFI":
            var=root/"vars.fd";shutil.copyfile(FW/"OVMF_VARS.4m.fd",var)
            cmd+=["-drive",f"if=pflash,format=raw,readonly=on,file={FW/'OVMF_CODE.4m.fd'}","-drive",f"if=pflash,format=raw,file={var}"]
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        buf=bytearray();boot_done=False
        def receive(marker):
            deadline=time.monotonic()+75
            while marker not in buf:
                left=deadline-time.monotonic()
                if left<=0 or not select.select([p.stdout],[],[],left)[0]:
                    exc=PreKernelTimeout if not boot_done and b"GHOST_NATIVE_" not in buf and b"GhostOS independent kernel" not in buf else AssertionError
                    raise exc((mode,bytes(buf[-4000:])))
                b=os.read(p.stdout.fileno(),4096)
                if not b:raise AssertionError((mode,bytes(buf[-4000:])))
                buf.extend(b)
                if len(buf)>2*1024*1024:raise AssertionError("log limit")
            end=buf.index(marker)+len(marker);r=bytes(buf[:end]);del buf[:end];return r
        def command(line,*expected):
            p.stdin.write(line+b"\r");r=receive(b"ghost> ")
            assert all(e in r for e in expected),(mode,line,r)
            return r
        try:
            boot=receive(b"ghost> ");assert b"GhostOS hardware lab: automatic DMA drivers and persistent root disabled" in boot
            boot_done=True
            command(b"iommu",f"VT-d single-unit candidate: {int(with_iommu)}".encode(),b"VT-d translation active: 0")
            if with_iommu:
                command(b"hw nvme-isolated confirm",b"\r\nok\r\n")
                command(b"iommu",b"DMA policy locked: 1",b"VT-d translation active: 1",b"NVMe mapped pages: 5")
                command(b"storage",b"nvme: 8192 sectors ro")
                command(b"sector nvme 0",f"sector CRC32: {zlib.crc32(payload)}".encode())
                command(b"hw usb confirm",b"error -19")
                command(b"hw dmafault confirm",b"ok\r\n")
                command(b"storage",b"nvme: 0 sectors ro")
                command(b"hw nvme-isolated confirm",b"error -19")
            else:
                command(b"hw nvme-isolated confirm",b"error -19")
                command(b"iommu",b"VT-d translation active: 0",b"NVMe mapped pages: 0")
                command(b"storage",b"nvme: 0 sectors ro")
            command(b"sync",b"volume unavailable or sync failed")
            p.stdin.write(b"halt\r");receive(b"GhostOS halted")
        finally:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
            assert before==hashlib.sha256(disk.read_bytes()).digest()
        print(mode+(": VT-d five-page domain, real DMA fault, unchanged sentinel, bus mastering revoked, unchanged disk PASS" if with_iommu else ": missing DMAR refuses isolation, unchanged disk PASS"),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("image",type=Path);a=p.parse_args()
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    for mode in ("BIOS","UEFI"):
        test(a.image.resolve(strict=True),mode);test(a.image.resolve(strict=True),mode,False)

