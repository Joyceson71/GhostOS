#!/usr/bin/env python3
"""Drive the ordinary interactive ISO through COM1, not a test-only exit."""
import hashlib
import os
from pathlib import Path
import re
import select
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parent
IMAGE = ROOT / "build/ghost-native.iso"
PROMPT = b"ghost> "
FIRMWARE = Path("/usr/share/edk2/x64")


def digest():
    return hashlib.sha256(IMAGE.read_bytes()).hexdigest()


def test(mode):
    with tempfile.TemporaryDirectory(prefix="ghost-shell-") as work:
        command = ["qemu-system-x86_64", "-machine", "q35", "-accel", "kvm",
                   "-cpu", "host", "-smp", "1", "-m", "128", "-nodefaults",
                   "-display", "none", "-serial", "stdio", "-monitor", "none",
                   "-nic", "none", "-no-reboot", "-cdrom", str(IMAGE), "-boot", "d"]
        if mode == "UEFI":
            vars_path = Path(work) / "vars.fd"
            shutil.copyfile(FIRMWARE / "OVMF_VARS.4m.fd", vars_path)
            command += ["-drive", f"if=pflash,format=raw,readonly=on,file={FIRMWARE / 'OVMF_CODE.4m.fd'}",
                        "-drive", f"if=pflash,format=raw,file={vars_path}"]
        p = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, bufsize=0)
        pending = bytearray()
        transcript = bytearray()
        def receive(marker, timeout=12):
            deadline = time.monotonic() + timeout
            while marker not in pending:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not select.select([p.stdout], [], [], remaining)[0]:
                    raise AssertionError(f"{mode}: timed out awaiting {marker!r}: {bytes(transcript[-1800:])!r}")
                chunk = os.read(p.stdout.fileno(), 4096)
                if not chunk:
                    raise AssertionError(f"{mode}: guest ended early: {bytes(transcript[-1800:])!r}")
                pending.extend(chunk)
                transcript.extend(chunk)
                if len(transcript) > 1024*1024:
                    raise AssertionError("oversized serial transcript")
            end = pending.index(marker) + len(marker)
            result = bytes(pending[:end])
            del pending[:end]
            return result
        def command_run(line, expected):
            p.stdin.write(line + b"\r")
            actual = receive(PROMPT)
            if expected not in actual:
                raise AssertionError(f"{mode}: {line!r}: expected {expected!r}, got {actual!r}")
            return actual
        try:
            boot = receive(PROMPT, 45)
            assert b"GHOST_NATIVE_BOOT_OK version=0.0.39 arch=x86_64" in boot
            assert b"GhostOS native serial shell 0.0.39" in boot
            command_run(b"help", b"help uname pwd mem ls cat mkdir touch write rm run disk sync devices desktop gui workspace net ping udp dhcp dns http socket tcp firewall usb media mount umount fls fcat import audio volume tone play storage gpt sector partread acpi cpus apic smp shutdown reboot halt\r\n")
            command_run(b"unamx\x08e", b"GhostOS 0.0.39 x86_64\r\n")
            command_run(b"pwd", b"\r\n/\r\n")
            command_run(b"net", b"VirtIO network: unavailable\r\n")
            command_run(b"ping", b"network unavailable\r\n")
            command_run(b"udp ghost", b"network unavailable\r\n")
            command_run(b"dhcp", b"network unavailable\r\n")
            command_run(b"dns", b"network unavailable\r\n")
            command_run(b"http", b"network unavailable\r\n")
            command_run(b"firewall", b"firewall: default deny; lab echo disabled\r\n")
            command_run(b"usb", b"xHCI: unavailable\r\n")
            command_run(b"media", b"USB sectors: 0\r\nFAT32: unmounted\r\n")
            command_run(b"mount", b"error -19\r\n")
            command_run(b"fls /", b"error -19\r\n")
            command_run(b"audio", b"HDA: unavailable\r\n")
            command_run(b"tone", b"error -19\r\n")
            command_run(b"volume 101", b"error -22\r\n")
            command_run(b"volume 25", b"\r\nok\r\n")
            command_run(b"audio", b"Volume: 25%\r\n")
            command_run(b"play /README", b"error -22\r\n")
            command_run(b"storage", b"nvme: 0 sectors ro\r\nahci: 0 sectors ro\r\n")
            command_run(b"gpt nvme", b"error -19\r\n")
            command_run(b"sector ahci 0", b"error -19\r\n")
            command_run(b"partread nvme 129 0", b"error -22\r\n")
            command_run(b"storage scan", b"nvme: 0 sectors ro\r\nahci: 0 sectors ro\r\n")
            command_run(b"acpi", b"ACPI: validated\r\n")
            command_run(b"cpus", b"Enabled processors: 1\r\n")
            command_run(b"apic", b"\r\nok\r\n")
            command_run(b"apic timer", b"\r\nok\r\n")
            command_run(b"shutdown", b"error: unknown command or arguments\r\n")
            command_run(b"reboot", b"error: unknown command or arguments\r\n")
            command_run(b"smp", b"SMP online: 1\r\n")
            command_run(b"smp run", b"error -19\r\n")
            command_run(b"smp start", b"\r\nok\r\n")
            command_run(b"smp run", b"Atomic increments: 4096\r\nLocked increments: 4096\r\n")
            command_run(b"run /bin/hello 4", b"exit 0\r\n")
            command_run(b"disk", b"GhostFS generation: 0 unavailable\r\n")
            command_run(b"sync", b"error: volume unavailable or sync failed\r\n")
            first = command_run(b"mem", b"free pages: ")
            pages = re.search(rb"free pages: ([0-9]+)", first)[1]
            command_run(b"ls", b"d bin\r\nd tmp\r\nf README\r\n")
            command_run(b"ls /bin", b"f hello\r\n")
            command_run(b"cat /README", b"GhostOS RAM filesystem\r\n")
            command_run(b"mkdir /tmp/demo", b"\r\nok\r\n")
            command_run(b"touch /tmp/demo/empty", b"\r\nok\r\n")
            command_run(b"write /tmp/demo/note hello ghost", b"\r\nok\r\n")
            command_run(b"cat /tmp/demo/note", b"\r\nhello ghost\r\n")
            command_run(b"write /tmp/demo/note replacement", b"error -17\r\n")
            command_run(b"ls /tmp/demo", b"f empty\r\nf note\r\n")
            command_run(b"rm /tmp/demo", b"error -39\r\n")
            command_run(b"mkdir /tmp/../bad", b"error -22\r\n")
            command_run(b"run /tmp/demo/note", b"error: invalid ELF or process limit\r\n")
            command_run(b"run /bin/hello", b"Hello from a native GhostOS ELF!\r\nexit 0\r\n")
            command_run(b"run /bin/hello 1", b"process fault vector 13\r\n")
            command_run(b"run /bin/hello 2", b"process timeout\r\n")
            command_run(b"run /bin/hello", b"Hello from a native GhostOS ELF!\r\nexit 0\r\n")
            command_run(b"mem", b"free pages: " + pages + b"\r\n")
            command_run(b"rm /tmp/demo/empty", b"\r\nok\r\n")
            command_run(b"rm /tmp/demo/note", b"\r\nok\r\n")
            command_run(b"rm /tmp/demo", b"\r\nok\r\n")
            command_run(b"rm /bin/hello", b"\r\nok\r\n")
            command_run(b"run /bin/hello", b"error -2\r\n")
            command_run(b"x"*128, b"error: line too long\r\n")
            command_run(b"uname", b"GhostOS 0.0.39 x86_64\r\n")
            p.stdin.write(b"halt\r")
            receive(b"GhostOS halted\r\n")
            if b"GHOST_NATIVE_PANIC" in transcript or b"GHOST_NATIVE_USER_INVALID" in transcript:
                raise AssertionError("unexpected kernel failure")
            print(f"{mode}: interactive shell PASS (63 commands, fault and timeout recovery)")
        finally:
            p.terminate()
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()


if __name__ == "__main__":
    if os.geteuid() == 0 or not os.access("/dev/kvm", os.R_OK | os.W_OK):
        raise SystemExit("Ordinary user with KVM access required")
    subprocess.run(["make", "iso"], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    before = digest()
    for firmware_mode in ("BIOS", "UEFI"):
        test(firmware_mode)
    assert digest() == before
    print("Normal ISO checksum unchanged:", before)
