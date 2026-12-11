#!/usr/bin/env python3
"""Read-only NVMe/AHCI and GPT validation using disposable KVM disk images."""
import hashlib
import os
from pathlib import Path
import select
import shutil
import struct
import subprocess
import tempfile
import time
import zlib

ROOT=Path(__file__).resolve().parent
IMAGE=ROOT/"build/ghost-native.iso"
FIRMWARE=Path("/usr/share/edk2/x64")
N=32768
PROMPT=b"ghost> "
def crc(b):return zlib.crc32(b)&0xffffffff
def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def make_disk(path,kind,seed):
    payload=bytes((i+seed)%256 for i in range(512))
    with path.open("xb") as f:
        f.truncate(N*512)
        def put(lba,b):
            f.seek(lba*512);f.write(b)
        m=bytearray(512);m[450]=0xee;struct.pack_into("<II",m,454,1,N-1);m[510:]=b"\x55\xaa"
        if kind=="hybrid":m[466]=0x83
        put(0,m)
        entries=bytearray(128*128)
        for i,(a,b) in enumerate(((2048,4095),(8192 if kind!="overlap" else 4095,12287))):
            e=memoryview(entries)[i*128:(i+1)*128]
            e[:16]=bytes.fromhex("a2a0d0ebe5b9334487c068b6b72699c7")
            e[16:32]=bytes([i+1])*16
            struct.pack_into("<QQ",e,32,a,b)
        def header(current,other,start):
            h=bytearray(512)
            struct.pack_into("<8sIIIIQQQQ16sQIII",h,0,b"EFI PART",0x10000,92,0,0,current,other,34,N-34,
                             bytes([seed])*16,start,128,128,crc(entries))
            struct.pack_into("<I",h,16,crc(h[:92]));return h
        h=header(1,N-1,2);back=header(N-1,1,N-33)
        if kind=="header":h[16]^=1
        if kind in ("backup","both"):back[16]^=1
        if kind=="both":h[16]^=1
        put(1,h);put(2,entries);put(N-1,back);put(N-33,entries)
        if kind=="entries":
            f.seek(2*512+48);f.write(b"\x01")
        put(2048,payload);put(4095,payload[::-1])
    return payload

def test(mode,types):
    with tempfile.TemporaryDirectory(prefix="ghost-native-disks-") as tmp:
        root=Path(tmp);paths=[root/"nvme.raw",root/"ahci.raw"]
        data=[make_disk(p,k,i+1) for i,(p,k) in enumerate(zip(paths,types))]
        before=[digest(p) for p in paths]
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128",
             "-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot",
             "-cdrom",str(IMAGE),"-boot","d","-drive",f"if=none,id=nv,format=raw,readonly=on,file={paths[0]}",
             "-device","nvme,drive=nv,serial=GHOSTTEST","-drive",f"if=none,id=sa,format=raw,file={paths[1]}",
             "-device","ide-hd,bus=ide.1,drive=sa"]
        if mode=="UEFI":
            shutil.copyfile(FIRMWARE/"OVMF_VARS.4m.fd",root/"vars.fd")
            cmd+=["-drive",f"if=pflash,format=raw,readonly=on,file={FIRMWARE/'OVMF_CODE.4m.fd'}",
                  "-drive",f"if=pflash,format=raw,file={root/'vars.fd'}"]
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        pending=bytearray();transcript=bytearray()
        def receive(marker,timeout=30):
            deadline=time.monotonic()+timeout
            while marker not in pending:
                left=deadline-time.monotonic()
                if left<=0 or not select.select([p.stdout],[],[],left)[0]:
                    raise AssertionError((mode,marker,bytes(transcript[-3000:])))
                b=os.read(p.stdout.fileno(),4096)
                if not b:raise AssertionError((mode,"exit",bytes(transcript[-3000:])))
                pending.extend(b);transcript.extend(b)
                if len(transcript)>1024*1024:raise AssertionError("log limit")
            end=pending.index(marker)+len(marker);b=bytes(pending[:end]);del pending[:end];return b
        def command(line,expected):
            p.stdin.write(line+b"\r");r=receive(PROMPT)
            assert expected in r,(mode,line,r);return r
        try:
            boot=receive(PROMPT,60)
            assert b"GHOST_NATIVE_STORAGE_OK" in boot and b"version=0.0.31 arch=x86_64" in boot,boot
            command(b"storage",b"nvme: 0 sectors ro\r\nahci: 0 sectors ro\r\n")
            command(b"storage scan",b"nvme: 32768 sectors ro\r\nahci: 32768 sectors ro\r\n")
            command(b"storage scan",b"nvme: 32768 sectors ro\r\nahci: 32768 sectors ro\r\n")
            for i,(dev,kind) in enumerate(zip((b"nvme",b"ahci"),types)):
                marker=f"sector CRC32: {crc(data[i])}\r\n".encode()
                command(b"sector "+dev+b" 2048",marker)
                command(b"sector "+dev+b" 32768",b"error -22\r\n")
                command(b"sector "+dev+b" 18446744073709551615",b"error -22\r\n")
                if kind=="valid":
                    r=command(b"gpt "+dev,b"GPT valid (primary and backup)\r\n")
                    assert b"partition 1 start 2048 end 4095\r\n" in r and b"partition 2 start 8192 end 12287\r\n" in r
                    command(b"partread "+dev+b" 1 0",marker)
                    command(b"partread "+dev+b" 1 2047",f"sector CRC32: {crc(data[i][::-1])}\r\n".encode())
                    for args in (b"1 2048",b"0 0",b"3 0",b"129 0"):
                        command(b"partread "+dev+b" "+args,b"error -22\r\n")
                    for _ in range(20):command(b"sector "+dev+b" 2048",marker)
                else:
                    command(b"gpt "+dev,b"error -22\r\n")
                    command(b"partread "+dev+b" 1 0",b"error -22\r\n")
            command(b"sync",b"error: volume unavailable or sync failed\r\n")
            command(b"run /bin/hello",b"exit 0\r\n")
            p.stdin.write(b"halt\r");receive(b"GhostOS halted\r\n")
            assert b"GHOST_NATIVE_PANIC" not in transcript
        finally:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        assert [digest(p) for p in paths]==before,"disk changed"
        print(f"{mode}: NVMe {types[0]}, AHCI {types[1]}, sector reads, GPT validation, unchanged disk hashes PASS",flush=True)
if __name__=="__main__":
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    subprocess.run(["make","iso"],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    before=digest(IMAGE)
    for mode in ("BIOS","UEFI"):
        for pair in (("valid","valid"),("header","overlap"),("entries","backup" if mode=="BIOS" else "both"),("hybrid","hybrid")):
            test(mode,pair)
    assert digest(IMAGE)==before
