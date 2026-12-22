#!/usr/bin/env python3
"""Boot a disposable UEFI GRUB image and exercise the real Visitor decode guard."""
import argparse
import importlib.util
import json
import socket
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("visitor", REPO/"scripts/ghost-grub-theme.py")
theme = importlib.util.module_from_spec(spec)
spec.loader.exec_module(theme)

def run(*args):
    subprocess.run(args, check=True, timeout=90)

def firmware():
    for code, variables in (
        ("/usr/share/OVMF/OVMF_CODE_4M.fd","/usr/share/OVMF/OVMF_VARS_4M.fd"),
        ("/usr/share/OVMF/OVMF_CODE.fd","/usr/share/OVMF/OVMF_VARS.fd"),
        ("/usr/share/edk2/x64/OVMF_CODE.4m.fd","/usr/share/edk2/x64/OVMF_VARS.4m.fd"),
    ):
        if Path(code).is_file() and Path(variables).is_file():
            return code, variables
    raise RuntimeError("OVMF firmware and matching variable store required")

def capture_screen(monitor, destination):
    """Capture the actual emulated framebuffer, not a mock-up."""
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(5)
        conn.connect(str(monitor))
        with conn.makefile("rwb") as stream:
            json.loads(stream.readline())

            def request(command, arguments=None):
                payload = {"execute": command}
                if arguments is not None:
                    payload["arguments"] = arguments
                stream.write(json.dumps(payload).encode() + b"\n")
                stream.flush()
                while True:
                    response = json.loads(stream.readline())
                    if "error" in response:
                        raise RuntimeError(response["error"])
                    if "return" in response:
                        return response["return"]

            request("qmp_capabilities")
            request("screendump", {"filename": str(destination.resolve())})


def boot_case(valid, screenshot=None):
    code, vars_file = firmware()
    with tempfile.TemporaryDirectory(prefix="ghost-grub-vm-") as td:
        root = Path(td)
        disk = root/"disk"
        efi = disk/"EFI/BOOT/BOOTX64.EFI"
        efi.parent.mkdir(parents=True)
        assets = root/"assets"
        assets.mkdir()
        cfg = root/"grub.cfg"
        # The same graphics fragment used by the installed-system deployer.
        cfg.write_text("""
serial --unit=0 --speed=115200
terminal_output serial
echo GHOSTOS_SMOKE_START
set default=0
menuentry 'Luna OS smoke test' {
    terminal_output serial
    echo GHOSTOS_SMOKE_MENU_OK
    halt
}
""" + theme.GRAPHICS + """
terminal_output --append serial
if [ -n "$theme" ]; then
    echo GHOSTOS_SMOKE_GRAPHICS_OK
else
    echo GHOSTOS_SMOKE_CONSOLE_FALLBACK
fi
set timeout_style=menu
set timeout=3
""" + ("\nset timeout=8\n" if valid and screenshot else ""))
        run("grub-script-check",str(cfg))
        mappings = ["boot/grub/grub.cfg="+str(cfg)]
        for name, data in theme.assets(REPO).items():
            p=assets/name
            p.write_bytes(b"not a PNG" if name=="background.png" and not valid else data)
            mappings.append("boot/grub/ghostos-visitor/"+name+"="+str(p))
        run("grub-mkstandalone","-O","x86_64-efi","-o",str(efi),*mappings)
        # Use a real disposable FAT image instead of QEMU's vvfat driver.
        # The latter rejected the read-only directory-backed block node.
        disk_image = root/"boot.img"
        with disk_image.open("wb") as image:
            image.truncate(64 * 1024 * 1024)
        run("mformat","-i",str(disk_image),"-F","::")
        run("mmd","-i",str(disk_image),"::/EFI","::/EFI/BOOT")
        run("mcopy","-i",str(disk_image),str(efi),"::/EFI/BOOT/BOOTX64.EFI")
        variables=root/"vars.fd"
        shutil.copyfile(vars_file,variables)
        serial=root/"serial.log"
        monitor=root/"qmp.sock"
        expected=b"GHOSTOS_SMOKE_GRAPHICS_OK" if valid else b"GHOSTOS_SMOKE_CONSOLE_FALLBACK"
        unexpected=b"GHOSTOS_SMOKE_CONSOLE_FALLBACK" if valid else b"GHOSTOS_SMOKE_GRAPHICS_OK"
        command=["qemu-system-x86_64","-machine","q35,accel=tcg","-m","256",
                 "-drive","if=pflash,format=raw,readonly=on,file="+code,
                 "-drive","if=pflash,format=raw,file="+str(variables),
                 "-drive","format=raw,file="+str(disk_image),
                 "-display","none","-serial","file:"+str(serial),
                 "-monitor","none","-net","none","-no-reboot"]
        if valid and screenshot:
            command.extend(["-qmp", "unix:"+str(monitor)+",server=on,wait=off"])
        with (root/"qemu.log").open("wb") as log:
            vm=subprocess.Popen(command,stdout=log,stderr=log)
            try:
                deadline=time.monotonic()+90
                captured=False
                while time.monotonic()<deadline:
                    data=serial.read_bytes() if serial.exists() else b""
                    if valid and screenshot and not captured and expected in data:
                        time.sleep(0.7)
                        capture_screen(monitor, screenshot)
                        captured=True
                    if b"GHOSTOS_SMOKE_MENU_OK" in data or vm.poll() is not None:
                        break
                    time.sleep(.5)
                data=serial.read_bytes() if serial.exists() else b""
                if not (expected in data and unexpected not in data and b"GHOSTOS_SMOKE_MENU_OK" in data):
                    print(data.decode(errors="replace"))
                    print((root/"qemu.log").read_text(errors="replace"))
                    raise RuntimeError("GRUB runtime smoke test failed: "+str(valid))
                if valid and screenshot and not captured:
                    raise RuntimeError("No GRUB screenshot captured")
                print("PASS: "+("RGB theme decoded and menu entry executed" if valid else "invalid PNG fell back to console"))
            finally:
                if vm.poll() is None:
                    vm.terminate()
                    try: vm.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        vm.kill()
                        vm.wait()

if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshot", type=Path, help="Optional GRUB framebuffer output (.ppm)")
    args = parser.parse_args()
    boot_case(True, args.screenshot)
    boot_case(False)
