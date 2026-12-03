#!/usr/bin/env python3
"""Offline checks for GhostOS initramfs profiles; no boot files or images are modified."""
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
tool = root / "scripts/ghost-initramfs.sh"
stock = (root / "boot/initramfs/stock.conf").read_text()
finalizer = (root / "tools/ghost-install-finalize").read_text()
assert stock == finalizer.split("<<'INITRAMFS'\n", 1)[1].split("\nINITRAMFS\n", 1)[0] + "\n", "Lab baseline differs from installed profile"
assert "HOOKS=(base udev plymouth autodetect microcode modconf kms keyboard keymap consolefont block filesystems fsck)" in stock
profiles = {
    "stock": stock,
    "zstd-fast": stock + '\nCOMPRESSION="zstd"\nCOMPRESSION_OPTIONS=(-1 -T2)\n',
    "lz4-fast": stock + '\nCOMPRESSION="lz4"\nCOMPRESSION_OPTIONS=(-1)\n',
}
for name, expected in profiles.items():
    result = subprocess.run(["bash", str(tool), "profile", name], check=True, capture_output=True, text=True)
    assert result.stdout == expected, name
    subprocess.run(["bash", "-n"], input=result.stdout, text=True, check=True)
assert subprocess.run(["bash", str(tool), "profile", "bad"], capture_output=True).returncode == 2
assert subprocess.run(["bash", str(tool), "profile"], capture_output=True).returncode == 2
assert subprocess.run(["bash", str(tool), "compare", "extra"], capture_output=True).returncode == 2
assert subprocess.run(["bash", str(tool), "install"], capture_output=True).returncode == 2
print("GhostInitramfs profile checks passed; stock hook order preserved and unsupported commands rejected.")
