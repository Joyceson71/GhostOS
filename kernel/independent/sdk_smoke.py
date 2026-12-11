#!/usr/bin/env python3
"""GhostLibC SDK native C application acceptance."""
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
    fat=bytearray(512);struct.pack_into("<III",fat,0,0xffffff8,0xfffffff,0xfffffff)
    rootdir=bytearray(512);cluster=3
    with disk.open("r+b") as f:
        for i,(app,name) in enumerate((("runtime",b"RUNTIME ELF"),("heap",b"HEAP    ELF"),("files",b"FILES   ELF"),("process",b"PROCESS ELF"))):
            data=(ROOT/"build/sdk"/(app+".elf")).read_bytes()
            assert 0<len(data)<=16384
            n=(len(data)+511)//512
            assert len(name)==11 and cluster+n<128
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
            for src,dst in ((b"RUNTIME",b"mpcheck"),(b"HEAP",b"sdkheap"),(b"FILES",b"sdkfileapp"),(b"PROCESS",b"sdkproc")):
                command(b"import /"+src+b".ELF /tmp/"+dst,b"\r\nok\r\n")
            command(b"umount",b"\r\nok\r\n")
            free=pages()
            command(b"smp sdk /tmp/mpcheck alpha beta MODE=test MODE=duplicate",b"error -22\r\n")
            command(b"smp sdk /tmp/mpcheck alpha beta BAD-NAME=value",b"error -22\r\n")
            command(b"smp sdk /tmp/mpcheck a b c d e f",b"error -22\r\n")
            for i in range(3):
                r=command(b"smp sdk /tmp/mpcheck alpha beta MODE=test USER=jd",b"GhostLibC PASS -42 42 2a ! %\r\n")
                assert b"\r\nok\r\n" in r,r
                assert pages()==free
                r=command(b"smp sdk /tmp/sdkheap heap",b"GhostLibC heap and strings PASS\r\n")
                assert b"\r\nok\r\n" in r,r
                assert pages()==free
                r=command(b"smp sdk /tmp/sdkfileapp files",b"GhostLibC stdio and pipes PASS\r\n")
                assert b"\r\nok\r\n" in r,r
                assert pages()==free
                r=command(b"smp sdk /tmp/sdkproc parent MODE=root",b"GhostLibC spawn argv env PASS\r\n")
                assert b"GhostLibC exec argv env PASS\r\n" in r and b"\r\nok\r\n" in r,r
                assert b"Processes spawned: 1\r\nProcesses exec: 1\r\nProcesses reaped: 1\r\n" in r,r
                assert pages()==free
            command(b"smp tlb",b"TLB remap and unmap PASS\r\n")
            command(b"run /bin/hello",b"exit 0\r\n")
            p.stdin.write(b"halt\r");receive(b"GhostOS halted\r\n")
            assert b"GHOST_NATIVE_PANIC" not in transcript
            print(f"{mode} {cpus} CPUs: GhostLibC CRT, argv/env, heap, stdio, pipes, spawn/exec and cleanup PASS",flush=True)
        finally:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        assert digest(disk)==before

if __name__=="__main__":
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    subprocess.run(["make","iso","sdk-examples"],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    before=digest(IMAGE)
    for mode in ("BIOS","UEFI"):
        for cpus in (2,4):test(mode,cpus)
    test("BIOS",8)
    assert digest(IMAGE)==before
