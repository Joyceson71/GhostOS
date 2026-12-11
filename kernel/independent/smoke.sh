#!/bin/bash
# Disposable guests only, with read-only optical media and no host disk/network.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
[[ $EUID != 0 && -r /dev/kvm && -w /dev/kvm ]] || { echo "Ordinary user with KVM access required"; exit 1; }
make test-iso panic-iso fault-isos
d=$(mktemp -d)
trap 'rm -rf -- "$d"' EXIT
cases=(test panic write rodata nx null)
images=()
for test in "${cases[@]}"; do images+=("$(realpath "build/ghost-native-$test.iso")"); done
sha256sum "${images[@]}" > "$d/iso.sha256"
for mode in BIOS UEFI; do
    for test in "${cases[@]}"; do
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
            -cdrom "$(realpath "build/ghost-native-$test.iso")" -boot d > "$d/$mode-$test.log" 2>&1 || rc=$?
        python3 -B - "$d/$mode-$test.log" "$rc" "$mode" "$test" <<'PY'
from pathlib import Path
import re,sys
path,code,mode,test=sys.argv[1:]
if Path(path).stat().st_size>1024*1024:raise SystemExit("Oversized guest log")
data=Path(path).read_bytes()
actual=[line for line in data.splitlines() if line.startswith(b"GHOST_NATIVE_")]
expected=[b"GHOST_NATIVE_LONG_MODE_OK",b"GHOST_NATIVE_MULTIBOOT2_OK",b"GHOST_NATIVE_IDT_OK",
          b"GHOST_NATIVE_MEMORY_OK",b"GHOST_NATIVE_PAGING_OK",b"GHOST_NATIVE_TIMER_OK",b"GHOST_NATIVE_SCHEDULER_OK",b"GHOST_NATIVE_PREEMPTION_OK",b"GHOST_NATIVE_USER_OK",b"GHOST_NATIVE_PROCESS_ELF_OK",b"GHOST_NATIVE_USER_SCHEDULER_OK",b"GHOST_NATIVE_IPC_OK",b"GHOST_NATIVE_VFS_OK",b"GHOST_NATIVE_KEYBOARD_DECODER_OK",b"GHOST_NATIVE_MOUSE_DECODER_OK",b"GHOST_NATIVE_WM_OK",b"GHOST_NATIVE_GUI_OK",b"GHOST_NATIVE_NET_OK",b"GHOST_NATIVE_USB_OK",b"GHOST_NATIVE_AUDIO_OK",b"GHOST_NATIVE_STORAGE_OK",b"GHOST_NATIVE_ACPI_OK",b"GHOST_NATIVE_SMP_OK",b"GHOST_NATIVE_MP_OK",b"GHOST_NATIVE_VM_OK"]
def valid():
    if test=="test":
        return code=="33" and actual==expected+[b"GHOST_NATIVE_BOOT_OK version=0.0.40 arch=x86_64"]
    if code!="35":return False
    if test=="panic":
        return actual[:-1]==expected and bool(actual) and bool(re.fullmatch(
            rb"GHOST_NATIVE_PANIC vector=0000000000000006 error=0000000000000000 rip=[0-9a-f]{16}",actual[-1]))
    if actual[:-2]!=expected or len(actual)!=len(expected)+2:return False
    target=re.fullmatch(rb"GHOST_NATIVE_FAULT_TARGET address=([0-9a-f]{16})",actual[-2])
    fault=re.fullmatch(rb"GHOST_NATIVE_PANIC vector=000000000000000e error=([0-9a-f]{16}) rip=([0-9a-f]{16}) cr2=([0-9a-f]{16})",actual[-1])
    if not target or not fault:return False
    address=int(target[1],16)
    if test=="null" and address!=0:return False
    if test in ("write","rodata") and not 0xffffffff80100000<=address<0xffffffffa1000000:return False
    if test=="nx" and not 0x1000000<=address<0x40000000:return False
    return int(fault[1],16)=={"write":3,"rodata":3,"nx":17,"null":0}[test] and fault[3]==target[1] and (test!="nx" or fault[2]==target[1])
if not valid():raise SystemExit("Guest failed: "+mode+" "+test+" "+repr(data[-2048:]))
print(mode+": "+test+" PASS")
PY
    done
done
sha256sum -c "$d/iso.sha256"
