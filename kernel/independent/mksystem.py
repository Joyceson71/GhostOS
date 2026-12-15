#!/usr/bin/env python3
"""Build a new regular-file GhostOS UEFI/GPT system image, never a host disk."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid

SECTOR=512
ESP_FIRST=2048
ESP_COUNT=131072
ROOT_FIRST=ESP_FIRST+ESP_COUNT
ROOT_COUNT=4096
DISK_SECTORS=139264
ROOT_TYPE="4e5d5a7b-71c0-4d5b-9f27-684f53524653"

def run(*args):
    subprocess.run([str(a) for a in args],check=True)

def create(kernel,output,recovery_default=False,graphics=None,root_id=None):
    kernel=Path(kernel).resolve(strict=True)
    output=Path(output).absolute()
    if output.exists() or output.is_symlink():raise FileExistsError(output)
    if not kernel.is_file():raise ValueError("kernel must be a regular file")
    run("grub-file","--is-x86-multiboot2",kernel)
    if graphics:
        graphics=Path(graphics).resolve(strict=True)
        if not graphics.is_file():raise ValueError("graphics kernel must be a regular file")
        run("grub-file","--is-x86-multiboot2",graphics)
    root_id=root_id or uuid.uuid4()
    if not isinstance(root_id,uuid.UUID) or not root_id.int:raise ValueError("invalid root UUID")
    with tempfile.TemporaryDirectory(prefix=".ghost-system-",dir=output.parent) as tmp:
        work=Path(tmp);raw=work/"disk.raw";esp=work/"esp.img";cfg=work/"grub.cfg";efi=work/"BOOTX64.EFI"
        with raw.open("xb") as f:f.truncate(DISK_SECTORS*SECTOR)
        with esp.open("xb") as f:f.truncate(ESP_COUNT*SECTOR)
        cfg.write_text((f"""serial --unit=0 --speed=115200
terminal_input console serial
terminal_output console serial
set default={1 if recovery_default else 0}
set timeout=4
menuentry 'GhostOS native system (experimental NVMe)' {{
    multiboot2 (memdisk)/boot/ghost-native.elf ghost.root=nvme:ROOT_ID
    boot
}}
menuentry 'GhostOS RAM recovery (no persistent root)' {{
    multiboot2 (memdisk)/boot/ghost-native.elf ghost.recovery=1
    boot
}}
"""+("""menuentry 'GhostOS graphical system (experimental NVMe)' {
    insmod all_video
    set gfxmode=800x600x32
    set gfxpayload=keep
    multiboot2 (memdisk)/boot/ghost-graphics.elf ghost.root=nvme:ROOT_ID
    boot
}
menuentry 'GhostOS graphical RAM recovery (no persistent root)' {
    insmod all_video
    set gfxmode=800x600x32
    set gfxpayload=keep
    multiboot2 (memdisk)/boot/ghost-graphics.elf ghost.recovery=1
    boot
}
""" if graphics else "")).replace("ROOT_ID",root_id.bytes_le.hex()))
        mods="normal multiboot2 serial terminal boot part_gpt fat all_video gfxterm"
        files=[f"boot/grub/grub.cfg={cfg}",f"boot/ghost-native.elf={kernel}"]
        if graphics:files.append(f"boot/ghost-graphics.elf={graphics}")
        run("grub-mkstandalone","-O","x86_64-efi","--fonts=","--locales=","--themes=",
            f"--install-modules={mods}","--modules=normal multiboot2 serial terminal", "-o",efi,*files)
        run("mformat","-i",esp,"-F","-v","GHOSTBOOT","::")
        run("mmd","-i",esp,"::/EFI","::/EFI/BOOT")
        run("mcopy","-i",esp,efi,"::/EFI/BOOT/BOOTX64.EFI")
        run("sgdisk","--clear",f"--new=1:{ESP_FIRST}:{ROOT_FIRST-1}","--typecode=1:ef00","--change-name=1:GhostOS EFI",
            f"--new=2:{ROOT_FIRST}:{ROOT_FIRST+ROOT_COUNT-1}",f"--typecode=2:{ROOT_TYPE}",f"--partition-guid=2:{root_id}","--change-name=2:GhostOS root",raw)
        with raw.open("r+b") as f,esp.open("rb") as src:
            f.seek(ESP_FIRST*SECTOR);shutil.copyfileobj(src,f)
            f.seek(ROOT_FIRST*SECTOR);f.write(b"GHOSTFS1-VOLUME\0"+bytes(496))
            f.flush();os.fsync(f.fileno())
        run("sgdisk","-v",raw)
        # Atomic non-overwriting publication. No device files are opened.
        os.link(raw,output)
    with output.open("rb") as f:digest=hashlib.file_digest(f,"sha256").hexdigest()
    print(f"{digest}  {output}",flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("kernel",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--graphics",type=Path)
    p.add_argument("--recovery-default",action="store_true",help="Boot RAM recovery by default (for tests)")
    a=p.parse_args();create(a.kernel,a.output,a.recovery_default,a.graphics)

