#!/usr/bin/env python3
"""Concurrent AMD-Vi domains, bounded remapping and independent fault containment."""
import os, re, select, shutil, subprocess, tempfile, time, zlib
from pathlib import Path
from removable_smoke import make_disk,digest,MESSAGE
FW=Path("/usr/share/edk2/x64")
class PreKernelTimeout(AssertionError): pass
def test(image,mode,amd=True,usb_first=False):
    for attempt in range(2):
        try:return test_once(image,mode,amd,usb_first)
        except PreKernelTimeout:
            if attempt:raise
            print(mode+": pre-kernel timeout; retry with fresh disposable disks",flush=True)
def test_once(image,mode,amd=True,usb_first=False):
    with tempfile.TemporaryDirectory(prefix="ghost-hwlab-") as d:
        root=Path(d);nv=root/"nvme.raw";usb=root/"usb.raw"
        payload=bytes(i%251 for i in range(512))
        with nv.open("xb") as f:f.write(payload+bytes((i*17+i//512)%251 for i in range(23*512)));f.truncate(4*1024*1024)
        make_disk(usb)
        before=[digest(p) for p in (nv,usb)]
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128",
            "-nodefaults","-device","VGA","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot",
            "-cdrom",str(image),"-boot","d","-drive",f"if=none,id=nv,format=raw,file={nv}","-device","nvme,drive=nv,serial=LAB",
            "-device","qemu-xhci,id=xhci,p3=0,p2=4","-device","usb-kbd,bus=xhci.0,port=1","-device","usb-mouse,bus=xhci.0,port=2",
            "-drive",f"if=none,id=usb,format=raw,file={usb}","-device","usb-storage,bus=xhci.0,port=3,drive=usb"]
        trace=root/"fault.trace"
        cmd += ["-trace",f"enable=amdvi_page_fault,file={trace}"]
        if amd:cmd+=["-device","amd-iommu,intremap=off,dma-remap=on"]
        if mode=="UEFI":
            var=root/"vars.fd";shutil.copyfile(FW/"OVMF_VARS.4m.fd",var)
            cmd+=["-drive",f"if=pflash,format=raw,readonly=on,file={FW/'OVMF_CODE.4m.fd'}","-drive",f"if=pflash,format=raw,file={var}"]
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        buf=bytearray();booted=False
        def receive(marker):
            deadline=time.monotonic()+75
            while marker not in buf:
                left=deadline-time.monotonic()
                if left<=0 or not select.select([p.stdout],[],[],left)[0]:
                    exc=PreKernelTimeout if not booted and b"GHOST_NATIVE_" not in buf and b"GhostOS independent kernel" not in buf else AssertionError
                    raise exc((mode,bytes(buf[-3500:])))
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
            boot=receive(b"ghost> ")
            assert b"GhostOS hardware lab: automatic DMA drivers and persistent root disabled" in boot
            assert b"GHOST_NATIVE_PINNED_FRAMES_OK" in boot,boot
            booted=True
            command(b"hw",b"1b36:0010 class 010802 unbound",b"1b36:000d class 0c0330 unbound",b"Battery/thermal methods: not evaluated",b"PCI inventory complete")
            command(b"storage",b"nvme: 0 sectors ro")
            command(b"usb",b"xHCI: unavailable")
            command(b"hw nvme",b"error -22")
            command(b"storage scan",b"error -22")
            order=(b"usb",b"nvme") if usb_first else (b"nvme",b"usb")
            for dev in order:command(b"hw "+dev+b"-isolated confirm",b"\r\nok\r\n")
            command(b"iommu",b"AMD-Vi translation active: 1",b"USB mapped pages: 28",b"NVMe mapped pages: 5",b"AMD-Vi commands/events: 262/0",b"AMD-Vi dynamic pages per domain: 1024",b"AMD-Vi dynamic leaves per domain: 2",b"AMD-Vi NVMe/USB allocated DMA table pages: 0/0")
            command(b"storage",b"nvme: 8192 sectors ro")
            crc=f"sector CRC32: {zlib.crc32(payload)}".encode()
            command(b"sector nvme 0",crc)
            command(b"hw dmamap confirm",b"\r\nok\r\n")
            command(b"iommu",b"AMD-Vi NVMe/USB mapping changes: 2/0")
            command(b"hw dmaalloc confirm",b"DMA allocator: 1024 real reads, exhaustion, stale handle rejection and exact frame accounting PASS",b"DMA cross-leaf extent: boundary rejection, four verified reads, stale handle rejection and frame accounting PASS",b"DMA sparse leaves: lazy allocation, empty-leaf reclamation, surviving high-leaf read and reuse PASS",b"\r\nok\r\n")
            command(b"iommu",b"AMD-Vi NVMe/USB allocated DMA frames: 0/0",b"AMD-Vi NVMe/USB allocated DMA table pages: 0/0")
            command(b"hw dmascatter confirm",b"DMA scatter: 12 KiB PRP read across three nonadjacent IOVAs; batch rollback and frame accounting PASS",b"DMA extent: aligned contiguous IOVA reservation, four reads and exact frame accounting PASS",b"\r\nok\r\n")
            command(b"iommu",b"AMD-Vi NVMe/USB allocated DMA frames: 0/0",b"AMD-Vi NVMe/USB allocated DMA table pages: 0/0")
            command(b"hw nvmerecover confirm",b"NVMe: stopped controller recovered within existing DMA domain",b"\r\nok\r\n")
            command(b"hw nvmerecover confirm",b"error -1")
            command(b"sector nvme 0",crc)
            command(b"acpi route 16",b"IVRS routing diagnostic only; activation policy unchanged")
            command(b"acpi route 65536",b"error -22")
            command(b"usb",b"xHCI: active",b"USB keyboards: 1",b"USB mice: 1",b"USB enumerated: 3")
            command(b"hw usbhalt confirm",b"\r\nok\r\n")
            command(b"hw usbhalt confirm",b"error -1")
            command(b"usb",b"xHCI: active",b"USB clean halt restarts: 1",b"USB errors: 0")
            command(b"sector nvme 0",crc)
            command(b"hw usbdma confirm",b"USB dynamic DMA: command, data and status transferred with direction-specific permissions PASS",b"\r\nok\r\n")
            command(b"iommu",b"AMD-Vi NVMe/USB allocated DMA frames: 0/0",b"AMD-Vi NVMe/USB allocated DMA table pages: 0/0")
            command(b"mount",b"\r\nok\r\n")
            command(b"fcat /HELLO.TXT",MESSAGE.rstrip())
            def fault(line,marker):
                start=trace.stat().st_size if trace.exists() else 0
                r=command(line)
                if marker not in r:
                    print("fault diagnostics",r,command(b"iommu"),command(b"storage"),trace.read_text()[start:],flush=True)
                    raise AssertionError((line,r))
                m=re.search(rb"exact match: (\d+)",r)
                if m:
                    assert b"error -95" in r,r
                    addresses=[int(a,16) for a in re.findall(r"guest physical address (0x[0-9a-f]+)",trace.read_text()[start:],re.I)]
                    assert any(a//4096==int(m[1])//4096 for a in addresses),(r,addresses)
                    print(mode+": trace confirms denied page "+hex(int(m[1])),flush=True)
                else:assert b"ok\r\n" in r,r
            if usb_first:
                fault(b"hw usbfault confirm",b"USB DMA denied; event page intact; controller quarantined")
                command(b"iommu",b"AMD-Vi NVMe/USB quarantined: 0/1",b"AMD-Vi global fault: 0")
                command(b"usb",b"xHCI: unavailable")
                command(b"sector nvme 0",crc)
                fault(b"hw dmafault confirm",b"DMA denied; sentinel intact; device quarantined")
            else:
                fault(b"hw dmafault confirm",b"DMA denied; sentinel intact; device quarantined")
                command(b"iommu",b"AMD-Vi NVMe/USB quarantined: 1/0",b"AMD-Vi global fault: 0")
                command(b"storage",b"nvme: 0 sectors ro")
                command(b"fcat /HELLO.TXT",MESSAGE.rstrip())
                fault(b"hw usbfault confirm",b"USB DMA denied; event page intact; controller quarantined")
            command(b"iommu",b"AMD-Vi NVMe/USB quarantined: 1/1",b"AMD-Vi global fault: 0")
            command(b"hw usbhalt confirm",b"error -1")
            command(b"usb",b"xHCI: unavailable",b"USB clean halt restarts: 1")
            command(b"disk",b"GhostFS backend: none")
            command(b"sync",b"volume unavailable or sync failed")
            p.stdin.write(b"halt\r");receive(b"GhostOS halted")
        finally:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        assert before==[digest(p) for p in (nv,usb)]
        print(mode+f": {order!r} simultaneous domains, scatter/gather NVMe, dynamic USB, recovery, independent faults, unchanged disks PASS",flush=True)
if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("image",type=Path);a=p.parse_args()
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    for mode in ("BIOS","UEFI"):
        for first in (False,True):test(a.image.resolve(strict=True),mode,usb_first=first)
