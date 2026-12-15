#!/usr/bin/env python3
"""Verify that the no-driver bare-metal diagnostic reaches its terminal marker."""
from pathlib import Path
import os, select, shutil, subprocess, tempfile, time
ROOT=Path(__file__).resolve().parent
BUILD=ROOT/"build/kasan"
FW=Path("/usr/share/edk2/x64")
def boot(mode,amd=False):
    with tempfile.TemporaryDirectory(prefix="ghost-baremetal-") as d:
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128","-nodefaults","-device","VGA","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot","-cdrom",str(BUILD/"ghost-baremetal.iso"),"-boot","d"]
        if amd:
            disk=Path(d)/"nvme.raw"
            with disk.open("xb") as f:f.truncate(4*1024*1024)
            cmd+=["-drive",f"if=none,id=nv,format=raw,file={disk}","-device","nvme,drive=nv,serial=READONLY",
                  "-device","qemu-xhci,p3=0,p2=2","-device","amd-iommu,intremap=off,dma-remap=on"]
        if mode=="UEFI":
            var=Path(d)/"vars.fd";shutil.copyfile(FW/"OVMF_VARS.4m.fd",var)
            cmd+=["-drive",f"if=pflash,format=raw,readonly=on,file={FW/'OVMF_CODE.4m.fd'}","-drive",f"if=pflash,format=raw,file={var}"]
        with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT) as proc:
            data=bytearray(); deadline=time.monotonic()+65
            try:
                while b"CORE TEST ONLY - REBOOT TO RETURN" not in data:
                    remain=deadline-time.monotonic()
                    if remain<=0 or not select.select([proc.stdout],[],[],remain)[0]:raise AssertionError((mode,bytes(data[-3000:])))
                    b=os.read(proc.stdout.fileno(),4096)
                    if not b:raise AssertionError((mode,bytes(data[-3000:])))
                    data.extend(b)
                assert b"GHOST_NATIVE_BAREMETAL_CORE_OK" in data and b"GHOST NATIVE HARDWARE CHECK" in data and b"GHOST_NATIVE_KASAN read" not in data and b"GHOST_NATIVE_KASAN write" not in data and b"ghost> " not in data,(mode,bytes(data[-3000:]))
                if amd:
                    assert b"IVRS routing diagnostic only; activation policy unchanged" in data and data.count(b"IVRS/PCI capability identity: MATCH")==2 and b"Physical DMA activation remains disabled" in data,(mode,bytes(data[-5000:]))
                    assert disk.read_bytes()==bytes(4*1024*1024)
                print(f"{mode}: core diagnostic and framebuffer"+(" and AMD-Vi read-only PCI capability match" if amd else "")+" PASS",flush=True)
            finally:
                proc.terminate()
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
if __name__=="__main__":
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    subprocess.run(["make","KASAN=1","BUILD=build/kasan","baremetal-iso"],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    for mode in ("BIOS","UEFI"):boot(mode)

