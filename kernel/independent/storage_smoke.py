#!/usr/bin/env python3
"""Test actual storage I/O in disposable VMs. Never attach host block devices."""
import hashlib
import os
from pathlib import Path
import select
import shutil
import subprocess
import tempfile
import time
from mkghostdisk import create

ROOT=Path(__file__).resolve().parent
IMAGE=ROOT/"build/ghost-native.iso"
FIRMWARE=Path("/usr/share/edk2/x64")
PROMPT=b"ghost> "

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def guest(mode,disk,steps,boot_marker,readonly=False):
    with tempfile.TemporaryDirectory(prefix="ghost-storage-vm-") as work:
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host",
             "-smp","1","-m","128","-nodefaults","-display","none","-serial","stdio",
             "-monitor","none","-nic","none","-no-reboot","-cdrom",str(IMAGE),"-boot","d",
             "-drive",f"if=none,id=ghostdisk,format=raw,cache=writeback,file={disk}"+(",readonly=on" if readonly else ""),
             "-device","virtio-blk-pci,drive=ghostdisk,disable-modern=on"]
        if mode=="UEFI":
            vars_path=Path(work)/"vars.fd"
            shutil.copyfile(FIRMWARE/"OVMF_VARS.4m.fd",vars_path)
            cmd += ["-drive",f"if=pflash,format=raw,readonly=on,file={FIRMWARE/'OVMF_CODE.4m.fd'}",
                    "-drive",f"if=pflash,format=raw,file={vars_path}"]
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        pending=bytearray(); transcript=bytearray()
        def receive(marker,timeout=30):
            deadline=time.monotonic()+timeout
            while marker not in pending:
                left=deadline-time.monotonic()
                if left<=0 or not select.select([p.stdout],[],[],left)[0]:
                    raise AssertionError(f"{mode}: timeout: {bytes(transcript[-2500:])!r}")
                chunk=os.read(p.stdout.fileno(),4096)
                if not chunk:raise AssertionError(f"{mode}: guest exited: {bytes(transcript[-2500:])!r}")
                pending.extend(chunk);transcript.extend(chunk)
                if len(transcript)>1024*1024:raise AssertionError("oversized log")
            end=pending.index(marker)+len(marker);result=bytes(pending[:end]);del pending[:end]
            return result
        try:
            boot=receive(PROMPT,45)
            assert b"GHOST_NATIVE_BOOT_OK version=0.0.41 arch=x86_64" in boot,boot
            assert boot_marker in boot,boot
            for line,expected in steps:
                p.stdin.write(line+b"\r")
                actual=receive(PROMPT)
                assert expected in actual,(mode,line,expected,actual)
            p.stdin.write(b"halt\r")
            receive(b"GhostOS halted\r\n")
            assert b"GHOST_NATIVE_USER_INVALID" not in transcript and b"GHOST_NATIVE_PANIC" not in transcript
        finally:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()

def test(mode,root):
    disk=root/(mode+".raw")
    create(disk)
    guest(mode,disk,[
        (b"disk",b"GhostFS generation: 0 rw\r\n"),
        (b"devices",b"PCI drivers bound: 1\r\n"),
        (b"mkdir /tmp/persist",b"\r\nok\r\n"),
        (b"write /tmp/persist/one first-generation",b"\r\nok\r\n"),
        (b"sync",b"saved generation 1\r\n"),
        (b"write /tmp/persist/two second-generation",b"\r\nok\r\n"),
        (b"sync",b"saved generation 2\r\n"),
        (b"write /tmp/unsaved not-committed",b"\r\nok\r\n"),
    ],b"GhostFS prepared volume")
    print(mode+": two committed snapshots PASS",flush=True)
    saved=digest(disk)
    guest(mode,disk,[
        (b"disk",b"GhostFS generation: 2 rw\r\n"),
        (b"cat /tmp/persist/one",b"\r\nfirst-generation\r\n"),
        (b"cat /tmp/persist/two",b"\r\nsecond-generation\r\n"),
        (b"cat /tmp/unsaved",b"error -2\r\n"),
        (b"run /bin/hello",b"Hello from a native GhostOS ELF!\r\nexit 0\r\n"),
    ],b"GhostFS snapshot restored")
    assert digest(disk)==saved
    print(mode+": reboot persistence, ELF and unsaved exclusion PASS",flush=True)
    guest(mode,disk,[(b"disk",b"GhostFS generation: 2 ro\r\n"),(b"sync",b"error: volume unavailable or sync failed")],
          b"GhostFS snapshot restored",readonly=True)
    assert digest(disk)==saved
    print(mode+": read-only volume PASS",flush=True)
    # Corrupt the newest snapshot's payload, not the original image or a host disk.
    with disk.open("r+b") as f:
        f.seek(523*512+100);old=f.read(1);f.seek(-1,1);f.write(bytes([old[0]^1]))
    corrupt=digest(disk)
    guest(mode,disk,[(b"disk",b"GhostFS generation: 1 rw\r\n"),
        (b"cat /tmp/persist/one",b"\r\nfirst-generation\r\n"),
        (b"cat /tmp/persist/two",b"error -2\r\n")],b"GhostFS snapshot restored")
    assert digest(disk)==corrupt
    print(mode+": damaged latest generation fallback PASS",flush=True)
    with disk.open("r+b") as f:
        f.seek(2*512+100);old=f.read(1);f.seek(-1,1);f.write(bytes([old[0]^1]))
    corrupt=digest(disk)
    guest(mode,disk,[(b"disk",b"unavailable\r\n"),(b"sync",b"error: volume unavailable or sync failed")],
          b"GhostFS volume not recognized; RAM only")
    assert digest(disk)==corrupt
    print(mode+": both snapshots corrupt, no writes PASS",flush=True)
    foreign=root/(mode+"-foreign.raw")
    with foreign.open("xb") as f:f.write(b"foreign disk");f.truncate(2*1024*1024)
    original=digest(foreign)
    guest(mode,foreign,[(b"sync",b"error: volume unavailable or sync failed")],
          b"GhostFS volume not recognized; RAM only")
    assert digest(foreign)==original
    print(mode+": foreign disk unchanged PASS",flush=True)

def cache_test(mode,root):
    disk=root/(mode+"-cache.raw");create(disk);before=digest(disk)
    guest(mode,disk,[
        (b"mkdir /tmp/a",b"\r\nok\r\n"),
        (b"mkdir /tmp/b",b"\r\nok\r\n"),
        (b"write /tmp/a/name alpha",b"\r\nok\r\n"),
        (b"write /tmp/b/name beta",b"\r\nok\r\n"),
        (b"cat /tmp/a/name",b"\r\nalpha\r\n"),
        (b"cat /tmp/b/name",b"\r\nbeta\r\n"),
        (b"rm /tmp/a/name",b"\r\nok\r\n"),
        (b"write /tmp/a/new replacement",b"\r\nok\r\n"),
        (b"cat /tmp/a/name",b"error -2\r\n"),
        (b"cat /tmp/a/new",b"\r\nreplacement\r\n"),
        (b"cat /tmp/b/name",b"\r\nbeta\r\n"),
    ],b"GhostFS prepared volume")
    assert digest(disk)==before
    print(mode+": cache parent isolation, deletion and node reuse PASS",flush=True)

if __name__=="__main__":
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):
        raise SystemExit("Ordinary user with KVM access required")
    subprocess.run(["make","iso"],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    before=digest(IMAGE)
    with tempfile.TemporaryDirectory(prefix="ghost-storage-") as directory:
        for mode in ("BIOS","UEFI"):
            test(mode,Path(directory));cache_test(mode,Path(directory))
    assert digest(IMAGE)==before
    print("ISO unchanged:",before)
