#!/usr/bin/env python3
"""Dynamic VM and shared address-space thread acceptance."""
import hashlib
import os
from pathlib import Path
import re
import select
import shutil
import struct
import subprocess
import tempfile
import time
from removable_smoke import make_disk, DATA

ROOT=Path(__file__).resolve().parent
IMAGE=ROOT/"build/ghost-native.iso"
FIRMWARE=Path("/usr/share/edk2/x64")
PROMPT=b"ghost> "

def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def fixture(root):
    obj=root/"fixture.o";elf=root/"fixture.elf";disk=root/"elf.raw"
    subprocess.run(["gcc","-m64","-fno-pie","-c",str(ROOT/"vm_fixture.S"),"-o",str(obj)],check=True)
    subprocess.run(["ld","-m","elf_x86_64","-nostdlib","-z","max-page-size=0x1000","-T",str(ROOT/"user_app.ld"),"-o",str(elf),str(obj)],check=True)
    data=elf.read_bytes();assert 0<len(data)<=16384
    make_disk(disk)
    fat=bytearray(512);struct.pack_into("<III",fat,0,0xffffff8,0xfffffff,0xfffffff)
    rootdir=bytearray(512);rootdir[:11]=b"CHECK   ELF";rootdir[11]=32
    struct.pack_into("<HI",rootdir,26,3,len(data))
    with disk.open("r+b") as f:
        n=(len(data)+511)//512
        for i in range(n):
            struct.pack_into("<I",fat,(3+i)*4,4+i if i+1<n else 0xfffffff)
            f.seek((DATA+1+i)*512);f.write(data[i*512:(i+1)*512].ljust(512,b"\0"))
        for lba,b in ((DATA,rootdir),(32,fat),(1056,fat)):
            f.seek(lba*512);f.write(b)
    return disk

def test(mode,cpus):
    with tempfile.TemporaryDirectory(prefix="ghost-mp-memory-") as work:
        path=Path(work);disk=fixture(path);before=digest(disk)
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp",str(cpus),"-m","128",
             "-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot",
             "-cdrom",str(IMAGE),"-boot","d",
             "-device","qemu-xhci,id=xhci,p3=0,p2=4",
             "-drive",f"if=none,id=media,format=raw,file={disk}",
             "-device","usb-storage,bus=xhci.0,port=1,drive=media"]
        if mode=="UEFI":
            shutil.copyfile(FIRMWARE/"OVMF_VARS.4m.fd",path/"vars.fd")
            cmd+=["-drive",f"if=pflash,format=raw,readonly=on,file={FIRMWARE/'OVMF_CODE.4m.fd'}",
                  "-drive",f"if=pflash,format=raw,file={path/'vars.fd'}"]
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        pending=bytearray();transcript=bytearray()
        def receive(marker,timeout=45):
            deadline=time.monotonic()+timeout
            while marker not in pending:
                left=deadline-time.monotonic()
                if left<=0 or not select.select([p.stdout],[],[],left)[0]:raise AssertionError((mode,cpus,marker,bytes(transcript[-3500:])))
                b=os.read(p.stdout.fileno(),4096)
                if not b:raise AssertionError((mode,cpus,"exit",bytes(transcript[-3500:])))
                pending.extend(b);transcript.extend(b)
                if len(transcript)>1024*1024:raise AssertionError("log limit")
            end=pending.index(marker)+len(marker);r=bytes(pending[:end]);del pending[:end];return r
        def command(line,marker):
            p.stdin.write(line+b"\r");r=receive(PROMPT)
            assert marker in r,(mode,cpus,line,r);return r
        def pages():
            return int(re.search(rb"free pages: (\d+)",command(b"mem",b"free pages: "))[1])
        try:
            boot=receive(PROMPT,60)
            assert b"version=0.0.36 arch=x86_64" in boot and b"GHOST_NATIVE_VM_OK" in boot,boot
            command(b"smp tlb",b"error -19\r\n")
            command(b"smp elf /bin/hello",b"error -19\r\n")
            command(b"smp start",b"\r\nok\r\n")
            command(b"cpus",f"Running processors: {cpus}\r\n".encode())
            command(b"mount",b"\r\nok\r\n")
            command(b"import /CHECK.ELF /tmp/mpcheck",b"\r\nok\r\n")
            command(b"umount",b"\r\nok\r\n")
            free=pages()
            command(b"smp elf /README",b"error -8\r\n")
            command(b"smp elf /missing",b"error -2\r\n")
            for i in range(1,4):
                r=command(b"smp elf /tmp/mpcheck 42",f"MP ELF batches: {i}\r\n".encode())
                assert r.count(b"Dynamic VM and COW PASS\r\n")==4 and r.count(b"VM demand: 7 COW: 2\r\n")==4 and b"\r\nok\r\n" in r,r
                rows=re.findall(rb"MP task (\d+) CPU (\d+) slices (\d+) migrations (\d+) status (\d+)\r\n",r)
                assert len(rows)==4 and all(int(x[2])>=4 and x[4]==b"0" for x in rows),r
                if cpus>2:assert all(int(x[3])>=1 for x in rows),r
                assert pages()==free
                r=command(b"smp threads /tmp/mpcheck 43",f"MP thread batches: {i}\r\n".encode())
                assert r.count(b"Shared address space threads PASS\r\n")==4 and b"\r\nok\r\n" in r,r
                if cpus>2:assert int(re.search(rb"MP shared root peak: (\d+)",r)[1])>=2,r
                assert pages()==free
            for arg in (1,2,3):
                r=command(f"smp elf /tmp/mpcheck {arg}".encode(),b"error -5\r\n")
                assert r.count(b"MP fault vector 14\r\n")==4,r
                assert pages()==free
            r=command(b"smp threads /tmp/mpcheck 44",b"error -5\r\n")
            assert r.count(b"MP fault vector 14\r\n")==4,r
            assert pages()==free
            r=command(b"smp threads /tmp/mpcheck 45",b"error -5\r\n")
            rows=re.findall(rb"MP task (\d+) CPU (\d+) slices (\d+) migrations (\d+) status (\d+)\r\n",r)
            assert len(rows)==4 and all(x[2]==b"20" and x[4]==b"124" for x in rows),r
            assert pages()==free
            command(b"smp tlb",b"TLB remap and unmap PASS\r\n")
            command(b"run /bin/hello",b"exit 0\r\n")
            p.stdin.write(b"halt\r");receive(b"GhostOS halted\r\n")
            assert b"GHOST_NATIVE_PANIC" not in transcript
            print(f"{mode} {cpus} CPUs: dynamic VM, zero-page COW, mapping reuse, NX, shrink/unmap faults, shared threads, cleanup PASS",flush=True)
        finally:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        assert digest(disk)==before

if __name__=="__main__":
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    subprocess.run(["make","iso"],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    before=digest(IMAGE)
    for mode in ("BIOS","UEFI"):
        for cpus in (2,4):test(mode,cpus)
    test("BIOS",8)
    assert digest(IMAGE)==before
