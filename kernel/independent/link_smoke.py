#!/usr/bin/env python3
"""Reference-counted shared RX cache, recursive dependencies, runtime linking."""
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
    disk=root/"sdk.raw"
    make_disk(disk)
    fat=bytearray(1024);struct.pack_into("<III",fat,0,0xffffff8,0xfffffff,0xfffffff)
    rootdir=bytearray(512);cluster=3
    with disk.open("r+b") as f:
        images=[((ROOT/"build/sdk"/app).read_bytes(),name) for app,name in (
            ("rtlink.elf",b"RTLINK  ELF"),("chain.so",b"CHAIN   SO "),("libextra.so",b"EXTRA   SO "),("cycle.so",b"CYCLE   SO "))]
        for i,(data,name) in enumerate(images):
            assert 0<len(data)<=16384
            n=(len(data)+511)//512
            assert len(name)==11 and cluster+n<256
            off=i*32;rootdir[off:off+11]=name;rootdir[off+11]=32
            struct.pack_into("<HI",rootdir,off+26,cluster,len(data))
            for j in range(n):
                struct.pack_into("<I",fat,(cluster+j)*4,cluster+j+1 if j+1<n else 0xfffffff)
                f.seek((DATA+cluster-2+j)*512);f.write(data[j*512:(j+1)*512].ljust(512,b"\0"))
            cluster+=n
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
            assert b"version=0.0.39 arch=x86_64" in boot and b"GHOST_NATIVE_VM_OK" in boot,boot
            command(b"smp tlb",b"error -19\r\n")
            command(b"smp elf /bin/hello",b"error -19\r\n")
            command(b"smp start",b"\r\nok\r\n")
            command(b"cpus",f"Running processors: {cpus}\r\n".encode())
            command(b"mount",b"\r\nok\r\n")
            command(b"import /RTLINK.ELF /tmp/rtlink",b"\r\nok\r\n")
            command(b"import /CHAIN.SO /tmp/libghost.so",b"\r\nok\r\n")
            free=pages()
            command(b"smp proc /tmp/rtlink 9",b"\r\nok\r\n")
            assert pages()==free
            command(b"import /CYCLE.SO /tmp/libextra.so",b"\r\nok\r\n")
            command(b"smp proc /tmp/rtlink 9",b"\r\nok\r\n")
            assert pages()==free
            command(b"rm /tmp/libextra.so",b"\r\nok\r\n")
            command(b"import /EXTRA.SO /tmp/libextra.so",b"\r\nok\r\n")
            command(b"umount",b"\r\nok\r\n")
            addresses=set()
            randomized=0
            for _ in range(6):
                r=command(b"smp proc /tmp/rtlink 1",b"Runtime recursive library PASS\r\n")
                assert r.count(b"Runtime recursive library PASS\r\n")==2 and b"\r\nok\r\n" in r,r
                assert int(re.search(rb"RX cache hits: (\d+)",r)[1])>=2,r
                assert b"RX cache frames: 0\r\nRX cache references: 0\r\n" in r,r
                for addr,flag in re.findall(rb"Library address ([0-9a-f]{8}) random ([01])",r):
                    assert 0x400a1000<=int(addr,16)<0x40200000
                    if flag==b"1":addresses.add(addr);randomized+=1
                assert pages()==free
            if randomized>=6:assert len(addresses)>1,addresses
            print(f"{mode} {cpus}: library randomization samples {randomized}, distinct addresses {len(addresses)}",flush=True)
            command(b"smp tlb",b"TLB remap and unmap PASS\r\n")
            command(b"run /bin/hello",b"exit 0\r\n")
            p.stdin.write(b"halt\r");receive(b"GhostOS halted\r\n")
            assert b"GHOST_NATIVE_PANIC" not in transcript
            print(f"{mode} {cpus} CPUs: recursive libraries, cycle/missing rejection, runtime symbols, RX cache hits, private state, ASLR and cleanup PASS",flush=True)
        finally:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        assert digest(disk)==before

if __name__=="__main__":
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    subprocess.run(["make","iso","sdk-wide"],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    subprocess.run(["make","-C","sdk",f"BUILD={ROOT}/build/sdk","runtime-link-examples"],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    before=digest(IMAGE)
    for mode in ("BIOS","UEFI"):
        for cpus in (2,4):test(mode,cpus)
    test("BIOS",8)
    assert digest(IMAGE)==before
