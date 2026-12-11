#!/usr/bin/env python3
"""Exercise hardware keyboard IRQs and VGA text memory on ordinary ISO."""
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
IMAGE=ROOT/"build/ghost-native.iso"
FIRMWARE=Path("/usr/share/edk2/x64")
PROMPT=b"ghost> "

def test(mode):
    with tempfile.TemporaryDirectory(prefix="ghost-hardware-") as work:
        path=Path(work)
        command=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128",
                 "-nodefaults","-device","VGA","-display","none","-serial","stdio","-monitor","none",
                 "-qmp",f"unix:{path/'qmp'},server=on,wait=off","-nic","none","-no-reboot","-cdrom",str(IMAGE),"-boot","d"]
        if mode=="UEFI":
            shutil.copyfile(FIRMWARE/"OVMF_VARS.4m.fd",path/"vars.fd")
            command += ["-drive",f"if=pflash,format=raw,readonly=on,file={FIRMWARE/'OVMF_CODE.4m.fd'}",
                        "-drive",f"if=pflash,format=raw,file={path/'vars.fd'}"]
        p=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        pending=bytearray()
        transcript=bytearray()
        sock=socket.socket(socket.AF_UNIX)
        def receive(marker,timeout=15):
            deadline=time.monotonic()+timeout
            while marker not in pending:
                remaining=deadline-time.monotonic()
                if remaining<=0 or not select.select([p.stdout],[],[],remaining)[0]:
                    raise AssertionError(f"{mode}: timeout awaiting {marker!r}: {bytes(transcript[-2000:])!r}")
                chunk=os.read(p.stdout.fileno(),4096)
                if not chunk:raise AssertionError(f"{mode}: guest exit")
                pending.extend(chunk);transcript.extend(chunk)
                if len(transcript)>1024*1024:raise AssertionError("oversized log")
            end=pending.index(marker)+len(marker)
            result=bytes(pending[:end]);del pending[:end];return result
        try:
            boot=receive(PROMPT,45)
            assert b"GHOST_NATIVE_KEYBOARD_DECODER_OK" in boot,boot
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
            def key(*keys):
                call("send-key",{"keys":[{"type":"qcode","data":k} for k in keys],"hold-time":30})
                time.sleep(.075)
            def type_keys(text):
                for c in text:
                    if c==" ":key("spc")
                    elif c=="/":key("slash")
                    elif c.isupper():key("shift",c.lower())
                    else:key(c)
            def keyboard_command(text,expect):
                type_keys(text);key("ret")
                result=receive(PROMPT)
                assert expect in result,(mode,text,result)
                return result
            def serial_command(text,expect):
                p.stdin.write(text+b"\r")
                result=receive(PROMPT)
                assert expect in result,(mode,text,result)
                return result
            initial=serial_command(b"devices",b"PS/2 keyboard: IRQ1\r\n")
            assert b"PCI drivers bound: 0\r\n" in initial,initial
            count0=int(re.search(rb"keyboard IRQs: (\d+)",initial)[1])
            assert b"keyboard drops: 0\r\n" in initial,initial
            if mode=="BIOS":assert b"VGA text: active\r\n" in initial,initial
            keyboard_command("uname",b"GhostOS 0.0.26 x86_64\r\n")
            type_keys("unamx");key("backspace");key("e");key("ret")
            assert b"GhostOS 0.0.26 x86_64\r\n" in receive(PROMPT)
            type_keys("garbage");key("ctrl","c")
            assert b"^C\r\n" in receive(PROMPT)
            keyboard_command("write /tmp/key Ghost",b"\r\nok\r\n")
            keyboard_command("cat /tmp/key",b"\r\nGhost\r\n")
            keyboard_command("run /bin/hello",b"Hello from a native GhostOS ELF!\r\nexit 0\r\n")
            later=keyboard_command("devices",b"keyboard drops: 0\r\n")
            count1=int(re.search(rb"keyboard IRQs: (\d+)",later)[1])
            assert count1>count0+30,(count0,count1)
            # Serial still works after a foreground task and IRQ1 stays unmasked.
            serial_command(b"cat /tmp/key",b"\r\nGhost\r\n")
            if b"VGA text: active\r\n" in later:
                dump=path/"vga.bin"
                call("human-monitor-command",{"command-line":f'pmemsave 0xb8000 4000 "{dump}"'})
                screen=dump.read_bytes()[::2]
                assert len(screen)==2000
                assert b"ghost> cat /tmp/key" in screen and b"Ghost" in screen and b"ghost> " in screen,screen
                print(f"{mode}: VGA text memory PASS",flush=True)
            else:
                print(f"{mode}: no firmware text mode; serial fallback PASS",flush=True)
            keyboard_command("rm /tmp/key",b"\r\nok\r\n")
            type_keys("halt");key("ret");receive(b"GhostOS halted\r\n")
            assert b"GHOST_NATIVE_USER_INVALID" not in transcript and b"GHOST_NATIVE_PANIC" not in transcript
            print(f"{mode}: IRQ1 keyboard, editing, Ctrl+C, shifted input, app and serial PASS ({count1-count0} IRQs)",flush=True)
        finally:
            sock.close()
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()

if __name__=="__main__":
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    subprocess.run(["make","iso"],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    before=hashlib.sha256(IMAGE.read_bytes()).digest()
    for mode in ("BIOS","UEFI"):test(mode)
    assert hashlib.sha256(IMAGE.read_bytes()).digest()==before
