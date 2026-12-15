#!/usr/bin/env python3
"""Exercise actual emulated AMD-Vi/VT-d DMA permissions."""
import argparse, re, hashlib, os, select, shutil, subprocess, tempfile, time, zlib
from pathlib import Path
FW=Path("/usr/share/edk2/x64")
class PreKernelTimeout(AssertionError):
    pass

def test(image,mode,with_iommu=True,amd=False):
    for attempt in range(2):
        try:return test_once(image,mode,with_iommu,amd)
        except PreKernelTimeout:
            if attempt:raise
            print(mode+": pre-kernel firmware timeout; retrying with fresh disposable media",flush=True)

def test_once(image,mode,with_iommu=True,amd=False):
    with tempfile.TemporaryDirectory(prefix="ghost-vtd-") as d:
        root=Path(d);disk=root/"nvme.raw"
        payload=bytes(i%251 for i in range(512))
        with disk.open("xb") as f:f.write(payload);f.truncate(4*1024*1024)
        before=hashlib.sha256(disk.read_bytes()).digest()
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128",
            "-nodefaults","-device","VGA","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot",
            "-cdrom",str(image),"-boot","d","-drive",f"if=none,id=nv,format=raw,file={disk}","-device","nvme,drive=nv,serial=VTDMODE",
            "-device","qemu-xhci,id=xhci,p3=0,p2=2"]
        trace=root/"amdvi.trace"
        if amd and with_iommu:cmd+=["-trace",f"enable=amdvi_page_fault,file={trace}"]
        if with_iommu:cmd+=["-device","amd-iommu,intremap=off,dma-remap=on" if amd else "intel-iommu,intremap=off"]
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
            name="AMD-Vi" if amd else "VT-d"
            command(b"iommu",f"{name} single-unit candidate: {int(with_iommu)}".encode(),f"{name} translation active: 0".encode())
            if with_iommu:
                command(b"hw nvme-isolated confirm",b"\r\nok\r\n")
                command(b"iommu",b"DMA policy locked: 1",f"{name} translation active: 1".encode(),b"NVMe mapped pages: 5")
                command(b"storage",b"nvme: 8192 sectors ro")
                command(b"sector nvme 0",f"sector CRC32: {zlib.crc32(payload)}".encode())
                command(b"hw usb confirm",b"error -19")
                r=command(b"hw dmafault confirm")
                if amd:
                    m=re.search(rb"exact match: (\d+)",r)
                    if m:
                        assert b"DMA denied; sentinel intact; device quarantined" in r and b"error -95" in r,r
                        expected=int(m[1])
                        assert re.search(r"\b0x"+format(expected,"x")+r"\b",trace.read_text(),re.I),trace.read_text()[:2000]
                        print(mode+": event address unavailable; emulator trace independently matched "+hex(expected),flush=True)
                    else:assert b"ok\r\n" in r,r
                else:assert b"ok\r\n" in r,r
                command(b"storage",b"nvme: 0 sectors ro")
                if amd:command(b"iommu",b"AMD-Vi commands/events: 262/")
                command(b"hw nvme-isolated confirm",b"error -19")
            else:
                command(b"hw nvme-isolated confirm",b"error -19")
                command(b"iommu",f"{name} translation active: 0".encode(),b"NVMe mapped pages: 0")
                command(b"storage",b"nvme: 0 sectors ro")
            command(b"sync",b"volume unavailable or sync failed")
            p.stdin.write(b"halt\r");receive(b"GhostOS halted")
        finally:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
            assert before==hashlib.sha256(disk.read_bytes()).digest()
        print(mode+(f": {name} five-page domain, real DMA fault, unchanged sentinel, bus mastering revoked, unchanged disk PASS" if with_iommu else ": missing IOMMU table refuses isolation, unchanged disk PASS"),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("image",type=Path);p.add_argument("--amd",action="store_true");a=p.parse_args()
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    for mode in ("BIOS","UEFI"):
        test(a.image.resolve(strict=True),mode,amd=a.amd);test(a.image.resolve(strict=True),mode,False,amd=a.amd)

