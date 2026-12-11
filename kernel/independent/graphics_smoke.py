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
            assert b"GHOST_NATIVE_BOOT_OK version=0.0.18 arch=x86_64" in boot,boot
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
            assert pixel(before,350,194)==(0x65,0x45,0x8c)
            assert pixel(before,44,80)==(0x42,0x35,0x50)
            assert pixel(before,400,300)==(0x0b,0x07,0x12)
            assert any(pixel(before,x,y)==(0xe9,0xde,0xff) for x in range(18,150) for y in range(14,28))
            px,py=400,300
            def await_pixel(x,y,expected):
                deadline=time.monotonic()+8
                while True:
                    shot=screenshot("current")
                    if pixel(shot,x,y)==expected:return shot
                    if time.monotonic()>deadline:raise AssertionError((mode,x,y,expected,pixel(shot,x,y)))
                    time.sleep(.08)
            def move(x,y):
                nonlocal px,py
                while (px,py)!=(x,y):
                    dx=max(-100,min(100,x-px));dy=max(-100,min(100,y-py))
                    call("input-send-event",{"events":[{"type":"rel","data":{"axis":"x","value":dx}},
                                                      {"type":"rel","data":{"axis":"y","value":dy}}]})
                    px+=dx;py+=dy
                    await_pixel(px,py,(0x0b,0x07,0x12))
            def tap():
                click(True);time.sleep(.1);click(False)
            move(370,260);tap();receive(b"wm checkbox on\r\n")
            await_pixel(361,255,(0x29,0x61,0x4d))
            move(490,314);tap();receive(b"wm slider changed\r\n")
            await_pixel(420,313,(0xa9,0x8a,0xd9))
            move(390,375);tap();receive(b"wm button activated\r\n")
            await_pixel(61,228,(0x29,0x61,0x4d))
            # Exposed title of lower window raises it above settings.
            move(60,90);click(True);receive(b"wm focus status\r\n")
            await_pixel(345,194,(0x21,0x19,0x2d))
            move(200,160);click(False);receive(b"wm drag complete\r\n")
            await_pixel(181,150,(0xa9,0x8a,0xd9))
            await_pixel(44,80,(0x13,0x0d,0x20))
            call("send-key",{"keys":[{"type":"qcode","data":"tab"}],"hold-time":30})
            receive(b"wm focus settings\r\n")
            await_pixel(345,194,(0x65,0x45,0x8c))
            call("send-key",{"keys":[{"type":"qcode","data":"spc"}],"hold-time":30})
            receive(b"wm keyboard toggle\r\n")
            await_pixel(361,255,(0x6f,0x40,0x9d))
            call("send-key",{"keys":[{"type":"qcode","data":"esc"}],"hold-time":30})
            assert b"desktop closed\r\n" in receive(PROMPT)
            after=serial_command(b"devices",b"PS/2 mouse: IRQ12\r\n")
            irq1=int(re.search(rb"mouse IRQs: (\d+)",after)[1])
            assert irq1>irq0 and b"mouse event drops: 0\r\n" in after
            serial_command(b"run /bin/hello",b"Hello from a native GhostOS ELF!\r\nexit 0\r\n")
            screen=screenshot("shell")
            assert any(pixel(screen,x,y)==(0xe6,0xdd,0xff) for x in range(w) for y in range(160))
            # Real Ring 3 GUI clients: private staged/presented surfaces,
            # owner checks, focus-local input, fault and close cleanup.
            memory_before=serial_command(b"mem",b"free pages: ")
            pages=re.search(rb"free pages: (\d+)",memory_before)[1]
            p.stdin.write(b"gui\r")
            receive(b"gui session active - ESC to return\r\n")
            receive(b"gui app one ready\r\n")
            receive(b"gui ownership checks passed\r\n")
            receive(b"gui app two ready\r\n")
            await_pixel(60,140,(0x6f,0x40,0x9d))
            await_pixel(450,300,(0x28,0x64,0x77))
            await_pixel(230,174,(0x65,0x45,0x8c))
            def send(k):
                call("send-key",{"keys":[{"type":"qcode","data":k}],"hold-time":30})
                time.sleep(.075)
            send("s");receive(b"gui staged update\r\n")
            time.sleep(.2)
            await_pixel(248,310,(0x28,0x64,0x77))
            send("p");receive(b"gui presented update\r\n")
            await_pixel(248,310,(0xf4,0xb3,0x4c))
            send("a");receive(b"gui app two event\r\n")
            await_pixel(450,300,(0x9a,0x4b,0x63))
            await_pixel(60,140,(0x6f,0x40,0x9d))
            send("tab");send("a");receive(b"gui app one event\r\n")
            await_pixel(60,140,(0x29,0x61,0x4d))
            # Mouse click routed to the exposed first window.
            # GUI cursor is white, unlike the kernel-demo cursor.
            def gui_move(x,y):
                nonlocal px,py
                while (px,py)!=(x,y):
                    dx=max(-100,min(100,x-px));dy=max(-100,min(100,y-py))
                    call("input-send-event",{"events":[{"type":"rel","data":{"axis":"x","value":dx}},
                                                      {"type":"rel","data":{"axis":"y","value":dy}}]})
                    px+=dx;py+=dy;await_pixel(px,py,(255,255,255))
            gui_move(90,190);tap();receive(b"gui app one event\r\n")
            await_pixel(60,140,(0x6f,0x40,0x9d))
            # Drag client window and verify original region is repainted.
            gui_move(70,95);click(True);time.sleep(.1)
            gui_move(120,125);click(False)
            await_pixel(95,112,(0xa9,0x8a,0xd9))
            await_pixel(60,140,(0x13,0x0d,0x20))
            # Second application faults; first remains runnable.
            send("tab");send("f");receive(b"gui app fault requested\r\n")
            receive(b"gui process fault 13\r\n")
            await_pixel(450,300,(0x13,0x0d,0x20))
            # Click first application's close button, handle invalidated.
            gui_move(322,120);tap()
            receive(b"gui window destroyed\r\n")
            receive(b"gui process exit 0\r\n")
            assert b"gui session closed; pages reclaimed\r\n" in receive(PROMPT)
            serial_command(b"mem",b"free pages: "+pages+b"\r\n")
            # Relaunch after slot reuse, then cancel both clients with ESC.
            p.stdin.write(b"gui\r")
            receive(b"gui app two ready\r\n")
            send("esc")
            assert b"gui session closed; pages reclaimed\r\n" in receive(PROMPT)
            serial_command(b"mem",b"free pages: "+pages+b"\r\n")
            # Native launcher, browser and text editor, using actual VFS files.
            serial_command(b"write /tmp/note oldtext",b"\r\nok\r\n")
            serial_command(b"mkdir /tmp/sub",b"\r\nok\r\n")
            p.stdin.write(b"workspace\r")
            receive(b"workspace session active - ESC to return\r\n")
            receive(b"workspace launcher ready\r\n")
            await_pixel(59,160,(0x6f,0x40,0x9d))
            def wait_pair(start,*markers):
                for marker in markers:
                    if marker not in transcript[start:]:receive(marker)
                assert all(marker in transcript[start:] for marker in markers)
            gui_move(60,166);start=len(transcript);tap()
            wait_pair(start,b"workspace application launched\r\n",b"files ready\r\n")
            await_pixel(230,204,(0x21,0x19,0x2d))
            send("2");receive(b"files directory changed\r\n")
            send("2");receive(b"files directory changed\r\n")
            send("u");time.sleep(.2)
            start=len(transcript);send("1")
            wait_pair(start,b"files editor launched\r\n",b"editor ready\r\n")
            await_pixel(416,326,(0x29,0x61,0x4d))
            for _ in range(7):send("backspace")
            for k in "new":send(k)
            await_pixel(416,326,(0x6f,0x40,0x9d))
            call("send-key",{"keys":[{"type":"qcode","data":"ctrl"},{"type":"qcode","data":"s"}],"hold-time":30})
            receive(b"editor saved\r\n")
            await_pixel(416,326,(0x29,0x61,0x4d))
            gui_move(710,275);tap()
            receive(b"gui process exit 0\r\n")
            # The file manager survives editor exit, can reopen the file.
            start=len(transcript);send("1")
            wait_pair(start,b"files editor launched\r\n",b"editor ready\r\n")
            send("z")
            await_pixel(416,326,(0x6f,0x40,0x9d))
            gui_move(710,275);tap()
            # Dirty close must leave the editor open; Escape cancels session.
            await_pixel(416,326,(0x6f,0x40,0x9d))
            send("esc")
            assert b"gui session closed; pages reclaimed\r\n" in receive(PROMPT)
            serial_command(b"cat /tmp/note",b"\r\nnew\r\n")
            serial_command(b"mem",b"free pages: "+pages+b"\r\n")
            serial_command(b"rm /tmp/note",b"\r\nok\r\n")
            serial_command(b"rm /tmp/sub",b"\r\nok\r\n")
            p.stdin.write(b"halt\r");receive(b"GhostOS halted\r\n")
            assert b"GHOST_NATIVE_PANIC" not in transcript and b"GHOST_NATIVE_USER_INVALID" not in transcript
            print(f"{mode}: 800x600 framebuffer, bitmap glyphs, mouse IRQ12 ({irq1-irq0}), widgets, focus, drag, GUI clients and workspace launcher/files/editor, save/reopen/cancel cleanup PASS",flush=True)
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
