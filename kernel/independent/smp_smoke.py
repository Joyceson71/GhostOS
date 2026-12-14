#!/usr/bin/env python3
"""Real AP startup and synchronized kernel work on disposable KVM guests."""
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

def test(mode,cpus,action,cpu_model="host"):
    with tempfile.TemporaryDirectory(prefix="ghost-acpi-") as tmp:
        root=Path(tmp)
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu",cpu_model,"-smp",str(cpus),"-m","128",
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
            assert b"GHOST_NATIVE_ACPI_OK" in boot and b"version=0.0.41 arch=x86_64" in boot,boot
            command(b"smp run",b"error -19\r\n")
            if action==b"limit":
                command(b"cpus",f"Enabled processors: {cpus}\r\n".encode())
                command(b"smp start",b"error -95\r\n")
                command(b"smp",b"SMP online: 1\r\n")
                command(b"run /bin/hello",b"exit 0\r\n")
                p.stdin.write(b"halt\r");receive(b"GhostOS halted\r\n")
                print(f"{mode} {cpus} CPUs: capacity rejection and ELF fallback PASS",flush=True)
                return
            if action==b"fallback":
                command(b"smp start",b"error -19\r\n")
                command(b"smp",b"SMP online: 1\r\n")
                p.stdin.write(b"halt\r");receive(b"GhostOS halted\r\n")
                print("BIOS: absent ACPI safe SMP fallback PASS",flush=True)
                return
            command(b"cpus",f"Enabled processors: {cpus}\r\n".encode())
            command(b"smp start",b"\r\nok\r\n")
            command(b"smp start",b"\r\nok\r\n")
            command(b"cpus",f"Running processors: {cpus}\r\n".encode())
            import re
            for iteration in range(1,11):
                r=command(b"smp run",f"SMP jobs completed: {cpus*4}\r\n".encode())
                assert f"Atomic increments: {cpus*4096}\r\nLocked increments: {cpus*4096}\r\n".encode() in r,r
                r=command(b"smp",f"SMP online: {cpus}\r\n".encode())
                rows=re.findall(rb"CPU (\d+) online IPIs (\d+) jobs (\d+)\r\n",r)
                assert len(rows)==cpus and sum(int(x[2]) for x in rows)==cpus*4,r
                assert all(int(x[2])>0 for x in rows),r
                assert all(int(x[1])==iteration for x in rows if x[0]!=b"0"),r
                command(b"run /bin/hello",b"exit 0\r\n")
            command(b"apic",b"\r\nok\r\n")
            command(b"apic timer",b"\r\nok\r\n")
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
                assert b"GHOST_NATIVE_BOOT_OK version=0.0.41" in boot,boot
                command(b"cpus",f"Enabled processors: {cpus}\r\n".encode())
                command(b"smp",b"SMP online: 1\r\n")
                command(b"smp start",b"\r\nok\r\n")
                command(b"smp run",f"SMP jobs completed: {cpus*4}\r\n".encode())
                p.stdin.write(b"halt\r");receive(b"GhostOS halted\r\n")
            else:assert p.wait(timeout=10)==0
            assert b"GHOST_NATIVE_PANIC" not in transcript
            print(f"{mode} {cpus} CPUs: real AP startup, IPIs, 10 work batches, atomic/spinlock totals, ELF, {action.decode()} PASS",flush=True)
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
        for cpus,action in ((1,b"shutdown"),(2,b"shutdown"),(4,b"reboot")):test(mode,cpus,action)
    test("BIOS",8,b"shutdown")
    test("BIOS",9,b"limit")
    test("BIOS",1,b"fallback")
    test("BIOS",4,b"reboot",cpu_model="host,-rdtscp")
    assert hashlib.sha256(IMAGE.read_bytes()).digest()==before
