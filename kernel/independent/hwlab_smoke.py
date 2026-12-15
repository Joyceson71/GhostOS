#!/usr/bin/env python3
"""Manual hardware-lab probes on disposable emulated devices, never passthrough."""
import os, select, shutil, subprocess, tempfile, time, zlib
from pathlib import Path
from removable_smoke import make_disk,digest,MESSAGE
FW=Path("/usr/share/edk2/x64")
def test(image,mode,amd=False):
    with tempfile.TemporaryDirectory(prefix="ghost-hwlab-") as d:
        root=Path(d);nv=root/"nvme.raw";usb=root/"usb.raw"
        payload=bytes(i%251 for i in range(512))
        with nv.open("xb") as f:f.write(payload);f.truncate(4*1024*1024)
        make_disk(usb)
        before=[digest(p) for p in (nv,usb)]
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128",
            "-nodefaults","-device","VGA","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot",
            "-cdrom",str(image),"-boot","d","-drive",f"if=none,id=nv,format=raw,file={nv}","-device","nvme,drive=nv,serial=LAB",
            "-device","qemu-xhci,id=xhci,p3=0,p2=4","-device","usb-kbd,bus=xhci.0,port=1","-device","usb-mouse,bus=xhci.0,port=2",
            "-drive",f"if=none,id=usb,format=raw,file={usb}","-device","usb-storage,bus=xhci.0,port=3,drive=usb"]
        if amd:cmd+=["-device","amd-iommu,intremap=off,dma-remap=on"]
        if mode=="UEFI":
            var=root/"vars.fd";shutil.copyfile(FW/"OVMF_VARS.4m.fd",var)
            cmd+=["-drive",f"if=pflash,format=raw,readonly=on,file={FW/'OVMF_CODE.4m.fd'}","-drive",f"if=pflash,format=raw,file={var}"]
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        buf=bytearray()
        def receive(marker):
            deadline=time.monotonic()+75
            while marker not in buf:
                left=deadline-time.monotonic()
                if left<=0 or not select.select([p.stdout],[],[],left)[0]:raise AssertionError((mode,bytes(buf[-3500:])))
                b=os.read(p.stdout.fileno(),4096)
                if not b:raise AssertionError((mode,bytes(buf[-3500:])))
                buf.extend(b)
                if len(buf)>2*1024*1024:raise AssertionError("log limit")
            end=buf.index(marker)+len(marker);r=bytes(buf[:end]);del buf[:end];return r
        def command(line,*expected):
            p.stdin.write(line+b"\r");r=receive(b"ghost> ")
            assert all(e in r for e in expected),(mode,line,r)
            return r
        try:
            assert b"GhostOS hardware lab: automatic DMA drivers and persistent root disabled" in receive(b"ghost> ")
            command(b"hw",b"1b36:0010 class 010802 unbound",b"1b36:000d class 0c0330 unbound",b"Battery/thermal methods: not evaluated",b"PCI inventory complete")
            command(b"storage",b"nvme: 0 sectors ro")
            command(b"usb",b"xHCI: unavailable")
            command(b"hw nvme",b"error -22")
            command(b"storage scan",b"error -22")
            if amd:
                command(b"hw usb-isolated confirm",b"\r\nok\r\n")
                command(b"iommu",b"AMD-Vi translation active: 1",b"USB mapped pages: 28",b"AMD-Vi commands/events: 259/0")
                command(b"hw nvme-isolated confirm",b"error -19")
            else:
                command(b"hw nvme confirm",b"\r\nok\r\n")
                command(b"storage",b"nvme: 8192 sectors ro")
                command(b"sector nvme 0",f"sector CRC32: {zlib.crc32(payload)}".encode())
                command(b"hw nvme confirm",b"error -19")
                command(b"hw usb confirm",b"\r\nok\r\n")
            command(b"usb",b"xHCI: active",b"USB keyboards: 1",b"USB mice: 1",b"USB enumerated: 3")
            command(b"mount",b"\r\nok\r\n")
            command(b"fcat /HELLO.TXT",MESSAGE.rstrip())
            command(b"hw usb confirm",b"error -19")
            command(b"disk",b"GhostFS backend: none")
            command(b"sync",b"volume unavailable or sync failed")
            p.stdin.write(b"halt\r");receive(b"GhostOS halted")
        finally:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        assert before==[digest(p) for p in (nv,usb)]
        print(mode+(": AMD-Vi isolated USB enumeration/FAT32, other binding blocked, unchanged disks PASS" if amd else ": inventory, explicit read-only NVMe/USB probes, FAT32, no persistent root, unchanged disk hashes PASS"),flush=True)
if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("image",type=Path);p.add_argument("--amd",action="store_true");a=p.parse_args()
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    for mode in ("BIOS","UEFI"):test(a.image.resolve(strict=True),mode,a.amd)

