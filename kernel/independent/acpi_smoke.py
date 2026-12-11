#!/usr/bin/env python3
"""ACPI discovery, hardware self-IPI and power lifecycle in isolated KVM VMs."""
import hashlib
import json
import os
from pathlib import Path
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

def test(mode,cpus,action):
    with tempfile.TemporaryDirectory(prefix="ghost-acpi-") as tmp:
        root=Path(tmp)
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp",str(cpus),"-m","128",
             "-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none",
             "-qmp",f"unix:{root/'qmp'},server=on,wait=off","-cdrom",str(IMAGE),"-boot","d"]
        if action==b"fallback":cmd[2]="q35,acpi=off"
        if mode=="UEFI":
            shutil.copyfile(FIRMWARE/"OVMF_VARS.4m.fd",root/"vars.fd")
            cmd+=["-drive",f"if=pflash,format=raw,readonly=on,file={FIRMWARE/'OVMF_CODE.4m.fd'}",
                  "-drive",f"if=pflash,format=raw,file={root/'vars.fd'}"]
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        pending=bytearray();transcript=bytearray();sock=socket.socket(socket.AF_UNIX)
        def receive(marker,timeout=45):
            deadline=time.monotonic()+timeout
            while marker not in pending:
                left=deadline-time.monotonic()
                if left<=0 or not select.select([p.stdout],[],[],left)[0]:raise AssertionError((mode,cpus,marker,bytes(transcript[-2500:])))
                b=os.read(p.stdout.fileno(),4096)
                if not b:raise AssertionError((mode,cpus,"exit",bytes(transcript[-2500:])))
                pending.extend(b);transcript.extend(b)
                if len(transcript)>1024*1024:raise AssertionError("log limit")
            end=pending.index(marker)+len(marker);r=bytes(pending[:end]);del pending[:end];return r
        def command(line,marker):
            p.stdin.write(line+b"\r");r=receive(PROMPT)
            assert marker in r,(mode,line,r);return r
        try:
            boot=receive(PROMPT,60)
            assert b"GHOST_NATIVE_ACPI_OK" in boot and b"version=0.0.35 arch=x86_64" in boot,boot
            if action==b"fallback":
                command(b"acpi",b"ACPI: unavailable\r\n")
                command(b"apic",b"error -19\r\n")
                command(b"apic timer",b"error -19\r\n")
                command(b"shutdown confirm",b"error -19\r\n")
                command(b"reboot confirm",b"error -19\r\n")
                command(b"run /bin/hello",b"exit 0\r\n")
                p.stdin.write(b"halt\r");receive(b"GhostOS halted\r\n")
                print("BIOS: no ACPI, safe power/APIC rejection and ELF fallback PASS",flush=True)
                return
            r=command(b"acpi",b"ACPI: validated\r\n")
            assert b"S5 shutdown: available\r\n" in r and b"ACPI reset: available\r\n" in r and b"Local APIC: mapped\r\n" in r and b"IOAPIC pins: 24\r\n" in r,r
            r=command(b"cpus",f"Enabled processors: {cpus}\r\n".encode())
            for i in range(cpus):assert f"APIC ID {i} ".encode() in r,r
            assert b"Running processors: 1\r\n" in r
            for i in range(1,5):
                command(b"apic",b"\r\nok\r\n")
                command(b"acpi",f"APIC interrupts: {i}\r\nAPIC self IPI: passed\r\n".encode())
            for i in range(5,8):
                command(b"apic timer",b"\r\nok\r\n")
                command(b"acpi",f"APIC interrupts: {i}\r\n".encode())
            command(b"run /bin/hello",b"exit 0\r\n")
            command(b"shutdown",b"error: unknown command or arguments\r\n")
            command(b"reboot",b"error: unknown command or arguments\r\n")
            sock.settimeout(10);sock.connect(str(root/"qmp"));qmp=sock.makefile("rwb")
            assert "QMP" in json.loads(qmp.readline())
            qmp.write(b'{"execute":"qmp_capabilities"}\n');qmp.flush()
            while "return" not in json.loads(qmp.readline()):pass
            p.stdin.write(action+b" confirm\r")
            receive(b"ACPI reboot requested\r\n" if action==b"reboot" else b"ACPI S5 shutdown requested\r\n")
            target="RESET" if action==b"reboot" else "SHUTDOWN"
            deadline=time.monotonic()+10
            while True:
                if time.monotonic()>deadline:raise AssertionError("missing QMP "+target)
                event=json.loads(qmp.readline())
                if event.get("event")==target:
                    assert event.get("data",{}).get("guest") is True,event
                    break
            if action==b"reboot":
                boot=receive(PROMPT,60)
                assert b"GHOST_NATIVE_BOOT_OK version=0.0.35" in boot,boot
                command(b"cpus",f"Enabled processors: {cpus}\r\n".encode())
                command(b"acpi",b"APIC interrupts: 0\r\n")
                p.stdin.write(b"halt\r");receive(b"GhostOS halted\r\n")
            else:assert p.wait(timeout=10)==0
            assert b"GHOST_NATIVE_PANIC" not in transcript
            print(f"{mode} {cpus} CPUs: ACPI/MADT, 4 hardware self-IPIs and 3 APIC timer IRQs, {action.decode()} QMP event PASS",flush=True)
        finally:
            sock.close()
            if p.poll() is None:
                p.terminate()
                try:p.wait(timeout=5)
                except subprocess.TimeoutExpired:p.kill();p.wait()

if __name__=="__main__":
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    subprocess.run(["make","iso"],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    before=hashlib.sha256(IMAGE.read_bytes()).digest()
    for mode in ("BIOS","UEFI"):
        for cpus,action in ((1,b"shutdown"),(4,b"reboot")):test(mode,cpus,action)
    test("BIOS",1,b"fallback")
    assert hashlib.sha256(IMAGE.read_bytes()).digest()==before
