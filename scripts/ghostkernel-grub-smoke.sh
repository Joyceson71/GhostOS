#!/bin/bash
# Boot both kernel entries from disposable GRUB optical media; no host boot changes.
set -euo pipefail
umask 077
ghost_release=7.3.7-arch1-1.1-ghostos
ghost_hash=6d13cfe619398beaa74831d136cc57f4db51235d597d977f342c1e5ed3d18b5f
if [[ ${1:-} == --patched ]]; then
    shift
    ghost_release=7.3.7-arch1-1.2-ghostos
    ghost_hash=8605a05fd3a2ff85f9c2a16f8d0943aa0d1b8715e49d87e93e23cb70a7b5557b
fi
[[ $# == 2 && $EUID != 0 ]] || { echo "Usage (normal user): $0 [--patched] /path/to/ghostkernel /path/to/stock-kernel" >&2; exit 2; }
for image in "$@"; do
    [[ -f "$image" && ! -L "$image" ]] || exit 1
    size=$(stat -c %s "$image")
    ((size > 4096 && size <= 64*1024*1024)) || exit 1
done
ghost=$(realpath -- "$1")
stock=$(realpath -- "$2")
printf '%s  %s\n' "$ghost_hash" "$ghost" | sha256sum -c -
[[ -r /dev/kvm && -w /dev/kvm ]] || exit 1
code=/usr/share/edk2/x64/OVMF_CODE.4m.fd
vars=/usr/share/edk2/x64/OVMF_VARS.4m.fd
[[ -r "$code" && -r "$vars" ]] || exit 1
d=$(mktemp -d /tmp/ghostkernel-grub.XXXXXXXX)
trap 'rm -rf -- "$d"' EXIT
mkdir -p "$d/tree/boot/grub"
cp -- "$ghost" "$d/tree/boot/vmlinuz-linux-ghostos"
cp -- "$stock" "$d/tree/boot/vmlinuz-linux"
cmp -- "$ghost" "$d/tree/boot/vmlinuz-linux-ghostos"
cmp -- "$stock" "$d/tree/boot/vmlinuz-linux"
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
(cd "$d"; printf 'init\0' | /usr/bin/cpio --null -o -H newc --quiet | /usr/bin/gzip -n > "$d/tree/boot/initramfs-smoke.gz")
for target in ghost stock; do
    default=0
    release=$ghost_release
    if [[ "$target" == stock ]]; then default=1; release=7.3.7-arch1-1; fi
    cat > "$d/tree/boot/grub/grub.cfg" <<EOF
set default=$default
set timeout=0
serial --unit=0 --speed=115200
terminal_input serial
terminal_output serial
menuentry 'GhostKernel test' {
    linux /boot/vmlinuz-linux-ghostos console=ttyS0 rdinit=/init panic=1 quiet
    initrd /boot/initramfs-smoke.gz
}
menuentry 'Stock Linux recovery test' {
    linux /boot/vmlinuz-linux console=ttyS0 rdinit=/init panic=1 quiet
    initrd /boot/initramfs-smoke.gz
}
EOF
    /usr/bin/grub-script-check "$d/tree/boot/grub/grub.cfg"
    timeout 60s nice -n 10 /usr/bin/grub-mkrescue -o "$d/$target.iso" "$d/tree" > "$d/build.log" 2>&1 || { tail -20 "$d/build.log" >&2; exit 1; }
    for mode in BIOS UEFI; do
        extra=()
        if [[ "$mode" == UEFI ]]; then
            cp -- "$vars" "$d/OVMF_VARS.fd"
            extra=(-drive "if=pflash,format=raw,readonly=on,file=$code" -drive "if=pflash,format=raw,file=$d/OVMF_VARS.fd")
        fi
        timeout --kill-after=5s 45s nice -n 10 /usr/bin/qemu-system-x86_64 \
            -machine q35 -accel kvm -cpu host -smp 1 -m 512 -nodefaults \
            -display none -serial stdio -monitor none -nic none -no-reboot \
            "${extra[@]}" -drive "file=$d/$target.iso,media=cdrom,format=raw,readonly=on" \
            -boot d > "$d/boot.log" 2>&1 || { echo "$target $mode guest failed" >&2; exit 1; }
        expected="GHOST_FIRMWARE release=$release mode=$mode"
        [[ $(tr -d '\r' < "$d/boot.log" | grep -aFc "$expected") == 1 ]] || exit 1
        tr -d '\r' < "$d/boot.log" | grep -aF "$expected" | grep -aq "mode=$mode$"
        echo "$expected"
    done
done
cmp -- "$ghost" "$d/tree/boot/vmlinuz-linux-ghostos"
cmp -- "$stock" "$d/tree/boot/vmlinuz-linux"
sha256sum "$d/tree/boot/vmlinuz-linux-ghostos" "$d/tree/boot/vmlinuz-linux"
echo "Four GRUB optical-media boots passed; no installed disk or Secure Boot testing."
