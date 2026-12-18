#!/usr/bin/env python3
"""USB boot HID and xHCI acceptance with disposable QEMU guests."""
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

def test(mode,amd=False):
    with tempfile.TemporaryDirectory(prefix="ghost-usb-") as work:
        path=Path(work)
        command=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128",
                 "-nodefaults","-device","VGA","-display","none","-serial","stdio","-monitor","none",
                 "-qmp",f"unix:{path/'qmp'},server=on,wait=off","-nic","none","-no-reboot","-cdrom",str(IMAGE),"-boot","d",
                 "-device","qemu-xhci,id=xhci","-device","usb-tablet,bus=xhci.0,port=3,id=unsupported",
                 "-device","usb-kbd,bus=xhci.0,port=1,id=keyboard",
                 "-device","usb-mouse,bus=xhci.0,port=2,id=mouse"]
        if amd:command += ["-device","amd-iommu,intremap=off,dma-remap=on"]
        if mode=="UEFI":
            shutil.copyfile(FIRMWARE/"OVMF_VARS.4m.fd",path/"vars.fd")
            command += ["-drive",f"if=pflash,format=raw,readonly=on,file={FIRMWARE/'OVMF_CODE.4m.fd'}",
                        "-drive",f"if=pflash,format=raw,file={path/'vars.fd'}"]
        p=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        pending=bytearray();transcript=bytearray();sock=socket.socket(socket.AF_UNIX)
        def receive(marker,timeout=20):
            deadline=time.monotonic()+timeout
            while marker not in pending:
                left=deadline-time.monotonic()
                if left<=0 or not select.select([p.stdout],[],[],left)[0]:
                    raise AssertionError(f"{mode}: timeout {marker!r}: {bytes(transcript[-3500:])!r}")
                chunk=os.read(p.stdout.fileno(),4096)
                if not chunk:raise AssertionError(f"{mode}: guest exited: {bytes(transcript[-3500:])!r}")
                pending.extend(chunk);transcript.extend(chunk)
                if len(transcript)>1024*1024:raise AssertionError("oversized log")
            end=pending.index(marker)+len(marker);r=bytes(pending[:end]);del pending[:end];return r
        def serial_command(line,expected):
            p.stdin.write(line+b"\r");r=receive(PROMPT)
            assert expected in r,(mode,line,r);return r
        try:
            boot=receive(PROMPT,60)
            assert b"GHOST_NATIVE_USB_OK" in boot and b"version=0.0.41 arch=x86_64" in boot,boot
            if amd:
                assert b"GhostOS hardware lab:" in boot
                serial_command(b"hw usb-isolated confirm",b"\r\nok\r\n")
                serial_command(b"hw usbhalt confirm",b"\r\nok\r\n")
                serial_command(b"usb",b"USB clean halt restarts: 1")
                serial_command(b"iommu",b"AMD-Vi translation active: 1")
            status=serial_command(b"usb",b"xHCI: active (polling)\r\n")
            assert b"USB enumerated: 3\r\n" in status and b"USB keyboards: 1\r\n" in status and b"USB mice: 1\r\n" in status,status
            assert b"USB errors: 0\r\n" in status and b"USB ignored: 1\r\n" in status,status
            sock.settimeout(5);sock.connect(str(path/"qmp"));qmp=sock.makefile("rwb")
            assert "QMP" in json.loads(qmp.readline())
            def call(name,args=None):
                qmp.write(json.dumps({"execute":name,"arguments":args or {}}).encode()+b"\n");qmp.flush()
                while True:
                    result=json.loads(qmp.readline())
                    if "error" in result:raise AssertionError(result)
                    if "return" in result:return result["return"]
            call("qmp_capabilities")
            def key(*keys):
                call("send-key",{"keys":[{"type":"qcode","data":k} for k in keys],"hold-time":30})
                time.sleep(.07)
            def type_keys(text):
                for c in text:
                    if c==" ":key("spc")
                    elif c=="/":key("slash")
                    elif c.isupper():key("shift",c.lower())
                    else:key(c)
            type_keys("uname");key("ret")
            assert b"GhostOS 0.0.41 x86_64\r\n" in receive(PROMPT)
            type_keys("unamx");key("backspace");key("e");key("ret")
            assert b"GhostOS 0.0.41 x86_64\r\n" in receive(PROMPT)
            type_keys("garbage");key("ctrl","c")
            assert b"^C\r\n" in receive(PROMPT)
            type_keys("write /tmp/usb Ghost");key("ret")
            assert b"\r\nok\r\n" in receive(PROMPT)
            serial_command(b"cat /tmp/usb",b"\r\nGhost\r\n")
            # Exercise more than a complete transfer ring (and event ring).
            for i in range(145):
                key("a")
            key("ctrl","c");receive(PROMPT)
            status=serial_command(b"usb",b"USB errors: 0\r\n")
            assert int(re.search(rb"USB keyboard reports: (\d+)",status)[1])>256,status
            p.stdin.write(b"desktop\r");receive(b"desktop active - ESC or q to return\r\n")
            def screenshot():
                f=path/"screen.ppm";call("screendump",{"filename":str(f)})
                magic,dims,maxval,pixels=f.read_bytes().split(b"\n",3)
                w,h=map(int,dims.split());assert magic==b"P6" and maxval==b"255" and (w,h)==(800,600)
                return pixels
            def await_pixel(x,y,color):
                deadline=time.monotonic()+8
                while True:
                    b=screenshot();c=tuple(b[(y*800+x)*3:(y*800+x)*3+3])
                    if c==color:return
                    if time.monotonic()>deadline:raise AssertionError((mode,x,y,color,c))
                    time.sleep(.08)
            px,py=400,300
            def move(x,y):
                nonlocal px,py
                while (px,py)!=(x,y):
                    dx=max(-100,min(100,x-px));dy=max(-100,min(100,y-py))
                    call("input-send-event",{"events":[{"type":"rel","data":{"axis":"x","value":dx}},
                                                      {"type":"rel","data":{"axis":"y","value":dy}}]})
                    px+=dx;py+=dy;await_pixel(px,py,(0x0b,0x07,0x12))
            def click(down):
                call("input-send-event",{"events":[{"type":"btn","data":{"down":down,"button":"left"}}]})
                time.sleep(.1)
            await_pixel(400,300,(0x0b,0x07,0x12))
            move(370,260);click(True);click(False);receive(b"wm checkbox on\r\n")
            await_pixel(361,255,(0x29,0x61,0x4d))
            move(60,90);click(True);receive(b"wm focus status\r\n")
            move(200,160);click(False);receive(b"wm drag complete\r\n")
            await_pixel(181,150,(0xa9,0x8a,0xd9))
            key("esc");assert b"desktop closed\r\n" in receive(PROMPT)
            status=serial_command(b"usb",b"USB errors: 0\r\n")
            assert int(re.search(rb"USB mouse reports: (\d+)",status)[1])>5,status
            serial_command(b"run /bin/hello",b"Hello from a native GhostOS ELF!\r\nexit 0\r\n")
            # Detach unsupported tablet and both active HID devices. No
            # dynamic re-enumeration: release input ownership, retain serial.
            for device in ("unsupported","keyboard","mouse"):
                call("device_del",{"id":device})
            deadline=time.monotonic()+8
            while True:
                status=serial_command(b"usb",b"xHCI: active (polling)\r\n")
                if b"USB keyboards: 0\r\n" in status and b"USB mice: 0\r\n" in status:break
                if time.monotonic()>deadline:raise AssertionError(status)
                time.sleep(.1)
            assert b"USB errors: 0\r\n" in status,status
            type_keys("uname");key("ret")
            assert b"GhostOS 0.0.41 x86_64\r\n" in receive(PROMPT)
            if amd:serial_command(b"iommu",b"AMD-Vi commands/events: 259/0")
            p.stdin.write(b"halt\r");receive(b"GhostOS halted\r\n")
            assert b"GHOST_NATIVE_PANIC" not in transcript and b"GHOST_NATIVE_USER_INVALID" not in transcript
            print(f"{mode}: {'AMD-Vi isolated ' if amd else ''}xHCI enumeration, USB keyboard/mouse, modifiers, ring wrap, GUI click/drag, unsupported HID, disconnect and PS/2 fallback PASS",flush=True)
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
