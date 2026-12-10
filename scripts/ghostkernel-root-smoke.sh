#!/bin/bash
# Boot a read-only ext4 virtual root disk through GRUB; no host disk changes.
set -euo pipefail
umask 077
mode_partition=0
if [[ ${1:-} == --gpt ]]; then mode_partition=1; shift; fi
ghost_release=7.3.7-arch1-1.1-ghostos
ghost_hash=6d13cfe619398beaa74831d136cc57f4db51235d597d977f342c1e5ed3d18b5f
if [[ ${1:-} == --patched ]]; then
    shift
    ghost_release=7.3.7-arch1-1.2-ghostos
    ghost_hash=8605a05fd3a2ff85f9c2a16f8d0943aa0d1b8715e49d87e93e23cb70a7b5557b
fi
[[ $# == 2 && $EUID != 0 ]] || { echo "Usage (normal user): $0 [--gpt] [--patched] /path/to/ghostkernel /path/to/stock-kernel" >&2; exit 2; }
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
mkdir -p "$d/tree/boot/grub" "$d/root/sys"
cp -- "$ghost" "$d/tree/boot/vmlinuz-linux-ghostos"
cp -- "$stock" "$d/tree/boot/vmlinuz-linux"
cmp -- "$ghost" "$d/tree/boot/vmlinuz-linux-ghostos"
cmp -- "$stock" "$d/tree/boot/vmlinuz-linux"
cat > "$d/init.c" <<'EOF'
#include <stdio.h>
#include <unistd.h>
#include <string.h>
#include <sys/utsname.h>
#include <sys/statfs.h>
#include <sys/statvfs.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <linux/magic.h>
int main(void) {
    struct utsname u;
    struct statfs fs;
    struct statvfs flags;
    char marker[64]={0};
    FILE *f=fopen("/ghost-root-marker","r");
    if (!f || !fgets(marker,sizeof(marker),f)) return 1;
    fclose(f);
    if (strcmp(marker,"ghostkernel-root-fixture\n") || uname(&u) ||
        statfs("/",&fs) || fs.f_type!=EXT4_SUPER_MAGIC ||
        statvfs("/",&flags) || !(flags.f_flag&ST_RDONLY) ||
        mount("sysfs","/sys","sysfs",0,NULL)) return 2;
    printf("GHOST_ROOT_OK release=%s mode=%s fs=ext4 ro=yes\n",u.release,
           access("/sys/firmware/efi",F_OK)==0?"UEFI":"BIOS");
    fflush(stdout);
    reboot(RB_POWER_OFF);
    return 3;
}
EOF
timeout 30s /usr/bin/gcc -static -O2 -Wall -Wextra -o "$d/root/init" "$d/init.c"
printf 'ghostkernel-root-fixture\n' > "$d/root/ghost-root-marker"
truncate -s 64M "$d/root.ext4"
timeout 30s /usr/bin/mke2fs -q -F -t ext4 -d "$d/root" "$d/root.ext4"
disk="$d/root.ext4"
rootarg=/dev/vda
if ((mode_partition)); then
    disk="$d/root-gpt.img"
    uuid=85a951c9-6988-4ec3-8e3c-d1340a3b899e
    truncate -s 66M "$disk"
    printf 'label: gpt\nunit: sectors\n\nstart=2048, size=131072, type=0fc63daf-8483-4772-8e79-3d69d8477de4, uuid=%s\n' "$uuid" |
        /usr/bin/sfdisk --no-reread --no-tell-kernel "$disk" > "$d/partition.log"
    /usr/bin/sfdisk --verify "$disk"
    dd if="$d/root.ext4" of="$disk" bs=1M seek=1 conv=notrunc status=none
    /usr/bin/sfdisk --verify "$disk"
    rootarg="PARTUUID=$uuid"
    echo "GPT virtual root: $rootarg"
fi
disk_hash=$(sha256sum "$disk" | cut -d ' ' -f1)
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
    linux /boot/vmlinuz-linux-ghostos root=$rootarg ro rootwait init=/init console=ttyS0 panic=1 quiet
}
menuentry 'Stock Linux recovery test' {
    linux /boot/vmlinuz-linux root=$rootarg ro rootwait init=/init console=ttyS0 panic=1 quiet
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
            -drive "file=$disk,if=virtio,format=raw,readonly=on" -boot d > "$d/boot.log" 2>&1 || { echo "$target $mode guest failed" >&2; exit 1; }
        expected="GHOST_ROOT_OK release=$release mode=$mode fs=ext4 ro=yes"
        [[ $(tr -d '\r' < "$d/boot.log" | grep -aFc "$expected") == 1 ]] || exit 1
        tr -d '\r' < "$d/boot.log" | grep -aF "$expected" | grep -aq "mode=$mode fs=ext4 ro=yes$"
        echo "$expected"
    done
done
cmp -- "$ghost" "$d/tree/boot/vmlinuz-linux-ghostos"
cmp -- "$stock" "$d/tree/boot/vmlinuz-linux"
sha256sum "$d/tree/boot/vmlinuz-linux-ghostos" "$d/tree/boot/vmlinuz-linux"
[[ "$disk_hash" == "$(sha256sum "$disk" | cut -d ' ' -f1)" ]] || exit 1
echo "Read-only root filesystem digest unchanged: $disk_hash"
if ((mode_partition)); then
    echo "Four GRUB/GPT/PARTUUID/ext4 root boots passed; no installed system or Secure Boot validation."
else
    echo "Four GRUB/ext4 root boots passed; no partition table, installed system, or Secure Boot validation."
fi
