#!/usr/bin/env python3
"""Validate native framebuffer rendering and PS/2 IRQ12 using real QEMU devices."""
import hashlib
import json
import os
from pathlib import Path
import re
import select
import shutil
import socket
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parent
IMAGE=ROOT/"build/ghost-graphics.iso"
FIRMWARE=Path("/usr/share/edk2/x64")
PROMPT=b"ghost> "

def test(mode):
    with tempfile.TemporaryDirectory(prefix="ghost-graphics-") as work:
        path=Path(work)
        command=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128",
                 "-nodefaults","-device","VGA","-display","none","-serial","stdio","-monitor","none",
                 "-qmp",f"unix:{path/'qmp'},server=on,wait=off","-nic","none","-no-reboot","-cdrom",str(IMAGE),"-boot","d"]
        if mode=="UEFI":
            shutil.copyfile(FIRMWARE/"OVMF_VARS.4m.fd",path/"vars.fd")
            command += ["-drive",f"if=pflash,format=raw,readonly=on,file={FIRMWARE/'OVMF_CODE.4m.fd'}",
                        "-drive",f"if=pflash,format=raw,file={path/'vars.fd'}"]
        p=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        pending=bytearray(); transcript=bytearray(); sock=socket.socket(socket.AF_UNIX)
        def receive(marker,timeout=15):
            deadline=time.monotonic()+timeout
            while marker not in pending:
                left=deadline-time.monotonic()
                if left<=0 or not select.select([p.stdout],[],[],left)[0]:
                    raise AssertionError(f"{mode}: timeout {marker!r}: {bytes(transcript[-2500:])!r}")
                chunk=os.read(p.stdout.fileno(),4096)
                if not chunk:raise AssertionError(f"{mode}: guest exited: {bytes(transcript[-2500:])!r}")
                pending.extend(chunk);transcript.extend(chunk)
                if len(transcript)>1024*1024:raise AssertionError("oversized log")
            end=pending.index(marker)+len(marker);result=bytes(pending[:end]);del pending[:end];return result
        try:
            boot=receive(PROMPT,45)
            assert b"GHOST_NATIVE_BOOT_OK version=0.0.15 arch=x86_64" in boot,boot
            assert b"GHOST_NATIVE_MOUSE_DECODER_OK" in boot,boot
            sock.settimeout(5);sock.connect(str(path/"qmp"))
            qmp=sock.makefile("rwb")
            assert "QMP" in json.loads(qmp.readline())
            def call(name,args=None):
                qmp.write(json.dumps({"execute":name,"arguments":args or {}}).encode()+b"\n");qmp.flush()
                while True:
                    result=json.loads(qmp.readline())
                    if "error" in result:raise AssertionError(result)
                    if "return" in result:return result["return"]
            call("qmp_capabilities")
            def serial_command(line,expected):
                p.stdin.write(line+b"\r")
                result=receive(PROMPT)
                assert expected in result,(mode,line,result)
                return result
            initial=serial_command(b"devices",b"Framebuffer: active\r\n")
            assert b"PS/2 mouse: IRQ12\r\n" in initial,initial
            irq0=int(re.search(rb"mouse IRQs: (\d+)",initial)[1])
            def screenshot(name):
                f=path/(name+".ppm")
                call("screendump",{"filename":str(f)})
                data=f.read_bytes()
                magic,dims,maxval,pixels=data.split(b"\n",3)
                w,h=map(int,dims.split())
                assert magic==b"P6" and maxval==b"255" and len(pixels)==w*h*3,(magic,dims,maxval,len(pixels))
                return w,h,pixels
            def pixel(screen,x,y):
                w,h,pixels=screen
                return tuple(pixels[(y*w+x)*3:(y*w+x+1)*3])
            def click(down):
                call("input-send-event",{"events":[{"type":"btn","data":{"down":down,"button":"left"}}]})
            p.stdin.write(b"desktop\r")
            receive(b"desktop active - ESC or q to return\r\n")
            time.sleep(.2)
            before=screenshot("before")
            w,h,_=before
            assert (w,h)==(800,600),(w,h)
            assert pixel(before,2,2)==(0x25,0x19,0x38),pixel(before,2,2)
            assert pixel(before,w//2-110,h//2-20)==(0x6f,0x40,0x9d)
            assert pixel(before,w//2,h//2)==(0x0b,0x07,0x12)
            # Actual pixels rendered by bitmap glyphs, not a serial-only report.
            assert any(pixel(before,x,y)==(0xe9,0xde,0xff) for x in range(18,150) for y in range(14,28))
            click(True);receive(b"desktop button active\r\n");click(False)
            time.sleep(.2)
            deadline=time.monotonic()+8
            while True:
                active=screenshot("active")
                if pixel(active,w//2-110,h//2-20)==(0x29,0x61,0x4d):break
                if time.monotonic()>deadline:raise AssertionError(("active button",pixel(active,w//2-110,h//2-20)))
                time.sleep(.1)
            call("input-send-event",{"events":[{"type":"rel","data":{"axis":"x","value":40}},
                                               {"type":"rel","data":{"axis":"y","value":-20}}]})
            time.sleep(.3)
            deadline=time.monotonic()+8
            while True:
                moved=screenshot("moved")
                if pixel(moved,w//2+40,h//2-20)==(0x0b,0x07,0x12):break
                if time.monotonic()>deadline:raise AssertionError(("cursor",pixel(moved,w//2+40,h//2-20)))
                time.sleep(.1)
            assert pixel(moved,w//2,h//2)!=(0x0b,0x07,0x12)
            call("send-key",{"keys":[{"type":"qcode","data":"esc"}],"hold-time":30})
            assert b"desktop closed\r\n" in receive(PROMPT)
            after=serial_command(b"devices",b"PS/2 mouse: IRQ12\r\n")
            irq1=int(re.search(rb"mouse IRQs: (\d+)",after)[1])
            assert irq1>irq0
            serial_command(b"run /bin/hello",b"Hello from a native GhostOS ELF!\r\nexit 0\r\n")
            screen=screenshot("shell")
            assert any(pixel(screen,x,y)==(0xe6,0xdd,0xff) for x in range(w) for y in range(160))
            p.stdin.write(b"halt\r");receive(b"GhostOS halted\r\n")
            assert b"GHOST_NATIVE_PANIC" not in transcript and b"GHOST_NATIVE_USER_INVALID" not in transcript
            print(f"{mode}: 800x600 framebuffer, bitmap glyphs, mouse IRQ12 ({irq1-irq0}), click, cursor movement, ESC, ELF console PASS",flush=True)
        finally:
            sock.close();p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()

if __name__=="__main__":
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    subprocess.run(["make","graphics-iso"],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    before=hashlib.sha256(IMAGE.read_bytes()).digest()
    for mode in ("BIOS","UEFI"):test(mode)
    assert hashlib.sha256(IMAGE.read_bytes()).digest()==before
