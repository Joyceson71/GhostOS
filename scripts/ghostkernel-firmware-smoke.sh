#!/bin/bash
# Direct kernel boot under BIOS and OVMF; not installed-system/GRUB testing.
set -euo pipefail
umask 077
[[ $# == 1 && $EUID != 0 ]] || { echo "Usage (normal user): $0 /path/to/ghostkernel/bzImage" >&2; exit 2; }
[[ -f "$1" && ! -L "$1" ]] || { echo "Expected a trusted regular kernel image" >&2; exit 1; }
image=$(realpath -- "$1")
size=$(stat -c %s "$image")
((size > 4096 && size <= 64*1024*1024)) || exit 1
[[ -r /dev/kvm && -w /dev/kvm ]] || { echo "KVM access required" >&2; exit 1; }
code=/usr/share/edk2/x64/OVMF_CODE.4m.fd
vars=/usr/share/edk2/x64/OVMF_VARS.4m.fd
[[ -r "$code" && -r "$vars" ]] || { echo "OVMF firmware required" >&2; exit 1; }
d=$(mktemp -d /tmp/ghostkernel-firmware.XXXXXXXX)
trap 'rm -rf -- "$d"' EXIT
before=$(sha256sum "$image" | cut -d ' ' -f1)
cp -- "$image" "$d/bzImage"
[[ "$before" == "$(sha256sum "$d/bzImage" | cut -d ' ' -f1)" ]] || exit 1
cat > "$d/init.c" <<'EOF'
#include <stdio.h>
#include <unistd.h>
#include <sys/utsname.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/reboot.h>
int main(void) {
    struct utsname u;
    if (uname(&u) || mkdir("/sys",0755) || mount("sysfs","/sys","sysfs",0,NULL)) return 1;
    printf("GHOST_FIRMWARE release=%s mode=%s\n",u.release,access("/sys/firmware/efi",F_OK)==0?"UEFI":"BIOS");
    fflush(stdout);
    reboot(RB_POWER_OFF);
    return 2;
}
EOF
timeout 30s /usr/bin/gcc -static -O2 -Wall -Wextra -o "$d/init" "$d/init.c"
(cd "$d"; printf 'init\0' | /usr/bin/cpio --null -o -H newc --quiet | /usr/bin/gzip -n > "$d/initramfs.gz")
for mode in BIOS UEFI; do
    extra=()
    if [[ "$mode" == UEFI ]]; then
        cp -- "$vars" "$d/OVMF_VARS.fd"
        extra=(-drive "if=pflash,format=raw,readonly=on,file=$code" -drive "if=pflash,format=raw,file=$d/OVMF_VARS.fd")
    fi
    timeout --kill-after=5s 45s nice -n 10 /usr/bin/qemu-system-x86_64 \
        -machine q35 -accel kvm -cpu host -smp 1 -m 512 -nodefaults \
        -display none -serial stdio -monitor none -nic none -no-reboot \
        "${extra[@]}" -kernel "$d/bzImage" -initrd "$d/initramfs.gz" \
        -append "console=ttyS0 rdinit=/init panic=1 quiet" > "$d/$mode.log" 2>&1
    expected="GHOST_FIRMWARE release=7.3.7-arch1-1.1-ghostos mode=$mode"
    # OVMF can prepend terminal control codes. Match the complete marker suffix.
    [[ $(tr -d '\r' < "$d/$mode.log" | grep -Fc "$expected") == 1 ]] || exit 1
    tr -d '\r' < "$d/$mode.log" | grep -F "$expected" | grep -q "mode=$mode$"
    printf '%s\n' "$expected"
done
[[ "$before" == "$(sha256sum "$image" | cut -d ' ' -f1)" ]] || exit 1
printf 'Kernel image SHA-256: %s\n' "$before"
printf 'Direct firmware smoke test only; no installed disk, GRUB or Secure Boot validation.\n'
