#!/usr/bin/env python3
"""Read-only FAT32 over real emulated USB bulk transport; disposable images only."""
import hashlib
import json
import os
from pathlib import Path
import select
import shutil
import socket
import struct
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parent
IMAGE=ROOT/"build/ghost-native.iso"
FIRMWARE=Path("/usr/share/edk2/x64")
PROMPT=b"ghost> "
TOTAL=131072
FAT=1024
DATA=32+2*FAT
MESSAGE=b"GhostOS USB FAT32 works!\n"
LARGE=b"A"*512+b"B"*512+b"end\n"

def make_disk(path,base=0,broken=False):
    with path.open("xb") as f:
        f.truncate((base+TOTAL)*512)
        def sector(lba,data):
            assert len(data)==512
            f.seek(lba*512);f.write(data)
        if base:
            b=bytearray(512);b[450]=0x0c
            struct.pack_into("<II",b,454,base,TOTAL);b[510:]=b"\x55\xaa";sector(0,b)
        b=bytearray(512);b[:3]=b"\xeb\x58\x90";b[3:11]=b"GHOSTFS "
        struct.pack_into("<HBHB",b,11,512,1,32,2)
        b[21]=0xf8;struct.pack_into("<I",b,32,TOTAL)
        struct.pack_into("<I",b,36,FAT if not broken else 1)
        struct.pack_into("<I",b,44,2);struct.pack_into("<H",b,48,1)
        struct.pack_into("<H",b,50,6);b[64]=0x80;b[66]=0x29
        b[71:82]=b"GHOST USB  ";b[82:90]=b"FAT32   ";b[510:]=b"\x55\xaa"
        sector(base,b);sector(base+6,b)
        b=bytearray(512)
        struct.pack_into("<IIIIIIIIIIII",b,0,0xffffff8,0xfffffff,0xfffffff,0xfffffff,0xfffffff,7,0xfffffff,6,8,0xfffffff,0xfffffff,0xfffffff)
        # File at cluster 5 -> 7 -> 6; loop 8 -> 8. Truncated file at 9.
        sector(base+32,b);sector(base+32+FAT,b)
        def entry(name,attr,cluster,size):
            b=bytearray(32);b[:11]=name;b[11]=attr
            struct.pack_into("<H",b,20,cluster>>16);struct.pack_into("<HI",b,26,cluster&65535,size)
            return b
        def cluster(c,data):sector(base+DATA+c-2,data.ljust(512,b"\0"))
        cluster(2,b"".join([
            entry(b"HELLO   TXT",32,3,len(MESSAGE)),
            entry(b"DOCS       ",16,4,0),
            entry(b"CHAIN   TXT",32,5,len(LARGE)),
            entry(b"LOOP    TXT",32,8,1024),
            entry(b"SHORT   TXT",32,9,1024),
            entry(b"EMPTY   TXT",32,0,0),
            entry(b"HUGE    TXT",32,10,16385),
            entry(b"DELETED TXT",0x0f,0,0),
            entry(b"VOLUME     ",8,0,0),
        ]))
        cluster(3,MESSAGE)
        cluster(4,entry(b"NOTE    TXT",32,11,12))
        cluster(5,LARGE[:512]);cluster(7,LARGE[512:1024]);cluster(6,LARGE[1024:])
        cluster(8,b"bad loop");cluster(9,b"short");cluster(11,b"nested text\n")

def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()

def test(mode,disk,valid):
    before=digest(disk)
    with tempfile.TemporaryDirectory(prefix="ghost-removable-") as work:
        path=Path(work)
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128",
             "-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot",
             "-qmp",f"unix:{path/'qmp'},server=on,wait=off",
             "-cdrom",str(IMAGE),"-boot","d",
             "-device","qemu-xhci,id=xhci,p3=0,p2=4",
             "-device","usb-kbd,bus=xhci.0,port=2,id=keyboard",
             "-drive",f"if=none,id=media,format=raw,file={disk}",
             "-device","usb-storage,bus=xhci.0,port=1,drive=media,id=stick"]
        if mode=="UEFI":
            shutil.copyfile(FIRMWARE/"OVMF_VARS.4m.fd",path/"vars.fd")
            cmd+=["-drive",f"if=pflash,format=raw,readonly=on,file={FIRMWARE/'OVMF_CODE.4m.fd'}",
                  "-drive",f"if=pflash,format=raw,file={path/'vars.fd'}"]
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        pending=bytearray();transcript=bytearray();sock=socket.socket(socket.AF_UNIX)
        def receive(marker,timeout=30):
            deadline=time.monotonic()+timeout
            while marker not in pending:
                left=deadline-time.monotonic()
                if left<=0 or not select.select([p.stdout],[],[],left)[0]:raise AssertionError((mode,marker,bytes(transcript[-2000:])))
                b=os.read(p.stdout.fileno(),4096)
                if not b:raise AssertionError((mode,"guest exited",bytes(transcript[-2000:])))
                pending.extend(b);transcript.extend(b)
                if len(transcript)>1024*1024:raise AssertionError("oversized transcript")
            end=pending.index(marker)+len(marker);b=bytes(pending[:end]);del pending[:end];return b
        def command(line,expected):
            p.stdin.write(line+b"\r");r=receive(PROMPT)
            assert expected in r,(mode,line,r);return r
        try:
            boot=receive(PROMPT,60)
            assert b"version=0.0.35 arch=x86_64" in boot and b"GHOST_NATIVE_USB_OK" in boot,boot
            command(b"usb",b"USB enumerated: 2\r\n")
            command(b"media",f"USB sectors: {disk.stat().st_size//512}\r\n".encode())
            command(b"fls /",b"error -19\r\n")
            command(b"mount",b"\r\nok\r\n" if valid else b"error -22\r\n")
            if valid:
                command(b"media",b"FAT32: mounted read-only\r\n")
                r=command(b"fls /",b"f HELLO.TXT\r\n")
                assert b"d DOCS\r\n" in r and b"f CHAIN.TXT\r\n" in r and b"VOLUME" not in r,r
                command(b"fls /docs",b"f NOTE.TXT\r\n")
                command(b"fcat /docs/note.txt",b"nested text\r\n")
                command(b"fcat /hello.txt",MESSAGE.replace(b"\n",b"\r\n"))
                command(b"fcat /chain.txt",LARGE.replace(b"\n",b"\r\n"))
                command(b"fcat /loop.txt",b"error -5\r\n")
                command(b"fcat /short.txt",b"error -5\r\n")
                command(b"fcat /huge.txt",b"error -27\r\n")
                command(b"fcat /empty.txt",b"\r\n\r\n")
                command(b"fcat /missing",b"error -2\r\n")
                command(b"fcat /docs/../hello.txt",b"error -22\r\n")
                command(b"import /hello.txt /tmp/usbnote",b"\r\nok\r\n")
                command(b"cat /tmp/usbnote",MESSAGE.replace(b"\n",b"\r\n"))
                command(b"umount",b"\r\nok\r\n")
                command(b"fcat /hello.txt",b"error -19\r\n")
                command(b"mount",b"\r\nok\r\n")
                # Cycle rings many times with actual bulk data/CSW transfers.
                for _ in range(45):command(b"fcat /hello.txt",MESSAGE.replace(b"\n",b"\r\n"))
            else:command(b"fls /",b"error -19\r\n")
            sock.settimeout(5);sock.connect(str(path/"qmp"));qmp=sock.makefile("rwb")
            assert "QMP" in json.loads(qmp.readline())
            def call(name,args=None):
                qmp.write(json.dumps({"execute":name,"arguments":args or {}}).encode()+b"\n");qmp.flush()
                while True:
                    r=json.loads(qmp.readline())
                    if "error" in r:raise AssertionError(r)
                    if "return" in r:return r["return"]
            call("qmp_capabilities");call("device_del",{"id":"stick"})
            deadline=time.monotonic()+5
            while True:
                r=command(b"media",b"USB sectors: ")
                if b"USB sectors: 0\r\n" in r:break
                if time.monotonic()>deadline:raise AssertionError(r)
                time.sleep(.1)
            command(b"fcat /hello.txt",b"error -19\r\n")
            if valid:command(b"cat /tmp/usbnote",MESSAGE.replace(b"\n",b"\r\n"))
            command(b"usb",b"USB keyboards: 1\r\n")
            # Actual HID input survives bulk operations and removal.
            for k in "uname":
                call("send-key",{"keys":[{"type":"qcode","data":k}],"hold-time":30});time.sleep(.08)
            call("send-key",{"keys":[{"type":"qcode","data":"ret"}],"hold-time":30})
            assert b"GhostOS 0.0.35 x86_64\r\n" in receive(PROMPT)
            p.stdin.write(b"halt\r");receive(b"GhostOS halted\r\n")
            assert b"GHOST_NATIVE_PANIC" not in transcript
            print(f"{mode} {disk.name}: SCSI/BOT, FAT32 {'read/import/chain validation' if valid else 'malformed BPB rejection'}, removal, HID PASS",flush=True)
        finally:
            sock.close();p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
    assert digest(disk)==before,"USB image changed"

if __name__=="__main__":
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    subprocess.run(["make","iso"],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    before=digest(IMAGE)
    with tempfile.TemporaryDirectory(prefix="ghost-disks-") as work:
        root=Path(work)
        for mode in ("BIOS","UEFI"):
            for name,base,broken in (("fat32",0,False),("mbr",2048,False),("bad",0,True)):
                disk=root/f"{mode}-{name}.raw";make_disk(disk,base,broken);test(mode,disk,not broken)
    assert digest(IMAGE)==before
