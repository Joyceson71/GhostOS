#!/bin/bash
# Only disposable guests and a read-only optical image; no host disk passthrough.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
[[ $EUID != 0 && -r /dev/kvm && -w /dev/kvm ]] || { echo "Ordinary user with KVM access required"; exit 1; }
make test-iso
image=$(realpath build/ghost-native-test.iso)
digest=$(sha256sum "$image")
d=$(mktemp -d)
trap 'rm -rf -- "$d"' EXIT
for mode in BIOS UEFI; do
    extra=()
    if [[ "$mode" == UEFI ]]; then
        cp /usr/share/edk2/x64/OVMF_VARS.4m.fd "$d/vars.fd"
        extra=(-drive if=pflash,format=raw,readonly=on,file=/usr/share/edk2/x64/OVMF_CODE.4m.fd -drive "if=pflash,format=raw,file=$d/vars.fd")
    fi
    rc=0
    timeout --kill-after=2s 25s nice -n 15 qemu-system-x86_64 \
        -machine q35 -accel kvm -cpu host -smp 1 -m 128 \
        -nodefaults -display none -serial stdio -monitor none -nic none -no-reboot \
        -device isa-debug-exit,iobase=0xf4,iosize=4 "${extra[@]}" \
        -cdrom "$image" -boot d > "$d/$mode.log" 2>&1 || rc=$?
    python3 -B - "$d/$mode.log" "$rc" "$mode" <<'PY'
from pathlib import Path
import sys
path,code,mode=sys.argv[1:]
if path and Path(path).stat().st_size>1024*1024:raise SystemExit("Oversized guest log")
data=Path(path).read_bytes()
expected=[b"GHOST_NATIVE_LONG_MODE_OK",b"GHOST_NATIVE_MULTIBOOT2_OK",
          b"GHOST_NATIVE_BOOT_OK version=0.0.1 arch=x86_64"]
actual=[line for line in data.splitlines() if line.startswith(b"GHOST_NATIVE_")]
if code!="33" or actual!=expected:raise SystemExit("Guest failed: "+mode+" "+repr(data[-2048:]))
print(mode+": independent kernel boot PASS")
PY
done
printf '%s\n' "$digest" | sha256sum -c -
