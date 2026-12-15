#!/usr/bin/env python3
"""Boot GhostOS from a regular NVMe disk image, no ISO or host block devices."""
import argparse, hashlib, os, re, select, shutil, subprocess, tempfile, time, uuid
from pathlib import Path
from mksystem import ROOT_FIRST,ROOT_COUNT,SECTOR,ROOT_TYPE
FW=Path("/usr/share/edk2/x64")
PROMPT=b"ghost> "
def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def outside_root(path):
    with path.open("rb") as f:
        h=hashlib.sha256(f.read(ROOT_FIRST*SECTOR))
        f.seek((ROOT_FIRST+ROOT_COUNT)*SECTOR);h.update(f.read());return h.hexdigest()
class PreKernelTimeout(AssertionError):
    pass

def guest(disk,steps,marker,recovery=False,readonly=False,graphics=False):
    before=digest(disk)
    for attempt in range(2):
        try:
            return guest_once(disk,steps,marker,recovery,readonly,graphics)
        except PreKernelTimeout:
            if attempt or digest(disk)!=before:raise
            print("Pre-kernel boot timeout; retrying once with unchanged disk and fresh OVMF variables",flush=True)

def guest_once(disk,steps,marker,recovery=False,readonly=False,graphics=False):
    if not disk.is_file() or disk.is_symlink():raise ValueError("regular disposable disk only")
    with tempfile.TemporaryDirectory(prefix="ghost-system-vm-") as d:
        var=Path(d)/"vars.fd";shutil.copyfile(FW/"OVMF_VARS.4m.fd",var)
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","2","-m","256",
             "-nodefaults","-device","VGA","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot",
             "-drive",f"if=pflash,format=raw,readonly=on,file={FW/'OVMF_CODE.4m.fd'}",
             "-drive",f"if=pflash,format=raw,file={var}",
             "-drive",f"if=none,id=root,format=raw,cache=writeback,file={disk}"+(",readonly=on" if readonly else ""),
             "-device","nvme,drive=root,serial=GHOSTSYSTEM,bootindex=1"]
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        pending=bytearray();transcript=bytearray()
        def receive(marker,timeout=45):
            end=time.monotonic()+timeout
            while marker not in pending:
                left=end-time.monotonic()
                if left<=0 or not select.select([p.stdout],[],[],left)[0]:
                    exc=PreKernelTimeout if b"GhostOS independent kernel" not in transcript and b"GHOST_NATIVE_" not in transcript else AssertionError
                    raise exc((marker,bytes(transcript[-4000:])))
                b=os.read(p.stdout.fileno(),4096)
                if not b:raise AssertionError((marker,bytes(transcript[-4000:])))
                pending.extend(b);transcript.extend(b)
                if len(transcript)>2*1024*1024:raise AssertionError("log limit")
            n=pending.index(marker)+len(marker);r=bytes(pending[:n]);del pending[:n];return r
        try:
            if recovery or graphics:
                receive(b"GhostOS RAM recovery",60)
                p.stdin.write(b"\x1b[B"*((2 if graphics else 0)+(1 if recovery else 0))+b"\r");p.stdin.flush()
            boot=receive(PROMPT,75)
            assert b"GHOST_NATIVE_BOOT_OK" in boot and marker in boot,boot[-4000:]
            for line,expected in steps:
                p.stdin.write(line+b"\r");p.stdin.flush();r=receive(PROMPT)
                assert expected in r,(line,expected,r)
            p.stdin.write(b"halt\r");receive(b"GhostOS halted")
            assert b"GHOST_NATIVE_PANIC" not in transcript
        finally:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()

def flip(path,lba,offset=100):
    with path.open("r+b") as f:
        f.seek(lba*512+offset);b=f.read(1);f.seek(-1,1);f.write(bytes([b[0]^1]))
def corrupt_backup(path):
    with path.open("r+b") as f:
        f.seek(-512+16,2);b=f.read(1);f.seek(-1,1);f.write(bytes([b[0]^1]))
def shrink_root(path):
    with path.open("rb") as f:
        f.seek(2*512+128+16);ident=uuid.UUID(bytes_le=f.read(16))
    subprocess.run(["sgdisk","--delete=2","--new=2:133120:133631","--typecode=2:"+ROOT_TYPE,
                    "--partition-guid=2:"+str(ident),str(path)],check=True,stdout=subprocess.DEVNULL)
def test(image):
    original=digest(image)
    with tempfile.TemporaryDirectory(prefix="ghost-system-test-") as d:
        path=Path(d)/"system.raw";shutil.copyfile(image,path)
        outside=outside_root(path)
        guest(path,[(b"disk",b"GhostFS backend: nvme-gpt"),(b"write /tmp/one native-root",b"\r\nok\r\n"),
                    (b"sync",b"saved generation 1"),(b"write /tmp/two second",b"\r\nok\r\n"),
                    (b"sync",b"saved generation 2"),(b"write /tmp/unsaved discard",b"\r\nok\r\n")],b"GhostOS native NVMe root selected")
        assert outside_root(path)==outside
        print("UEFI NVMe disk boot without ISO, two committed snapshots, untouched GPT/ESP PASS",flush=True)
        saved=digest(path)
        guest(path,[(b"disk",b"GhostFS generation: 2 rw"),(b"cat /tmp/one",b"native-root\r\n"),
                    (b"cat /tmp/two",b"second\r\n"),(b"cat /tmp/unsaved",b"error -2"),
                    (b"run /bin/hello",b"exit 0")],b"GhostFS snapshot restored")
        assert digest(path)==saved
        print("UEFI cold reboot persistence, ELF and unsaved exclusion PASS",flush=True)
        guest(path,[(b"disk",b"GhostFS backend: none"),(b"cat /tmp/one",b"error -2"),
                    (b"sync",b"volume unavailable or sync failed")],b"GhostOS recovery mode: persistent root disabled",recovery=True)
        assert digest(path)==saved
        print("GRUB recovery menu, persistent root disabled, unchanged disk PASS",flush=True)
        guest(path,[(b"cat /tmp/one",b"native-root\r\n"),(b"sync",b"volume unavailable or sync failed"),
                    (b"sync",b"volume unavailable or sync failed")],b"GhostFS snapshot restored",readonly=True)
        assert digest(path)==saved
        print("Read-only NVMe backend rejects writes, unchanged disk PASS",flush=True)
        guest(path,[(b"devices",b"Framebuffer: active"),(b"cat /tmp/one",b"native-root\r\n"),
                    (b"run /bin/hello",b"exit 0")],b"GhostOS native NVMe root selected",graphics=True)
        assert digest(path)==saved
        print("GRUB graphical disk boot, framebuffer and restored root PASS",flush=True)
        guest(path,[(b"devices",b"Framebuffer: active"),(b"disk",b"GhostFS backend: none"),
                    (b"cat /tmp/one",b"error -2"),(b"sync",b"volume unavailable or sync failed")],b"GhostOS recovery mode: persistent root disabled",recovery=True,graphics=True)
        assert digest(path)==saved
        print("Graphical RAM recovery, framebuffer and unchanged disk PASS",flush=True)
        # corrupt only private partition payload, preserve boot files and GPT
        flip(path,ROOT_FIRST+523)
        bad=digest(path)
        guest(path,[(b"disk",b"GhostFS generation: 1 rw"),(b"cat /tmp/one",b"native-root\r\n"),
                    (b"cat /tmp/two",b"error -2")],b"GhostFS snapshot restored")
        assert digest(path)==bad
        print("Corrupt latest snapshot fallback PASS",flush=True)
        flip(path,ROOT_FIRST+2)
        bad=digest(path)
        guest(path,[(b"disk",b"GhostFS backend: none"),(b"sync",b"volume unavailable or sync failed")],b"GhostOS native root unavailable")
        assert digest(path)==bad
        print("Both snapshots corrupt, fail closed PASS",flush=True)
        foreign=Path(d)/"foreign.raw";shutil.copyfile(image,foreign)
        subprocess.run(["sgdisk","--typecode=2:8300",str(foreign)],check=True,stdout=subprocess.DEVNULL)
        before=digest(foreign)
        guest(foreign,[(b"disk",b"GhostFS backend: none"),(b"sync",b"volume unavailable or sync failed")],b"GhostOS native root unavailable")
        assert digest(foreign)==before
        print("Wrong partition type rejected, foreign disk unchanged PASS",flush=True)
        for label,alter in (("wrong magic",lambda p:flip(p,ROOT_FIRST,0)),
            ("wrong root UUID",lambda p:subprocess.run(["sgdisk","--partition-guid=2:"+str(uuid.uuid4()),str(p)],check=True,stdout=subprocess.DEVNULL)),
            ("bad backup GPT",lambda p:corrupt_backup(p)),
            ("duplicate root type",lambda p:subprocess.run(["sgdisk","--new=3:137216:139230","--typecode=3:"+ROOT_TYPE,str(p)],check=True,stdout=subprocess.DEVNULL)),
            ("undersized root",shrink_root)):
            badpath=Path(d)/(label.replace(" ","-")+".raw");shutil.copyfile(image,badpath);alter(badpath)
            before=digest(badpath)
            guest(badpath,[(b"disk",b"GhostFS backend: none"),(b"sync",b"volume unavailable or sync failed")],b"GhostOS native root unavailable",readonly=label=="bad backup GPT")
            assert digest(badpath)==before
            print(label+" rejected, disk unchanged PASS",flush=True)
    assert digest(image)==original
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("image",type=Path);a=p.parse_args()
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    test(a.image.resolve(strict=True))

