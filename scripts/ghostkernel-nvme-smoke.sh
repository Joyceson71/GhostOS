#!/bin/bash
# Local candidate-only NVMe initramfs smoke test. No host block devices.
set -euo pipefail
umask 077
release=7.3.7-arch1-1.1-ghostos
image_hash=6d13cfe619398beaa74831d136cc57f4db51235d597d977f342c1e5ed3d18b5f
normal_hash=8863b8fddd81f8b097b6ef125c39f4874a4838b3a31578ca0a0e0063d13216ec
recovery_hash=29001042234133231bfcac6d92e8ff95404e47e976e56b2e79d9275291e46094
if [[ ${1:-} == --patched ]]; then
    shift
    release=7.3.7-arch1-1.2-ghostos
    image_hash=8605a05fd3a2ff85f9c2a16f8d0943aa0d1b8715e49d87e93e23cb70a7b5557b
    normal_hash=82f6e907650bfe038be99fbcf81aab053d6af3f6477905b51429cd0b7639839c
    recovery_hash=195bd533569be938b86af21435c45737ff16117b532a0af437c32a17e793c944
fi
[[ $# == 3 && $EUID != 0 ]] || {
    echo "Usage (normal user): $0 [--patched] bzImage default-initramfs ext4-recovery-initramfs" >&2
    exit 2
}
for path in "$@"; do
    [[ -f "$path" && ! -L "$path" ]] || exit 1
    size=$(stat -c %s "$path")
    ((size > 4096 && size <= 256*1024*1024)) || exit 1
done
image=$(realpath -- "$1")
normal=$(realpath -- "$2")
recovery=$(realpath -- "$3")
[[ -r /dev/kvm && -w /dev/kvm ]] || exit 1
code=/usr/share/edk2/x64/OVMF_CODE.4m.fd
vars=/usr/share/edk2/x64/OVMF_VARS.4m.fd
[[ -r "$code" && -r "$vars" ]] || exit 1
d=$(mktemp -d /tmp/ghostkernel-nvme.XXXXXXXX)
trap 'rm -rf -- "$d"' EXIT
# These are trusted local development images, pinned to observed test artifacts.
printf '%s  %s\n' \
    "$image_hash" "$image" \
    "$normal_hash" "$normal" \
    "$recovery_hash" "$recovery" > "$d/inputs.sha256"
sha256sum -c "$d/inputs.sha256"
mkdir -p "$d/root"/{sys,dev,proc,run}
cat > "$d/init.c" <<'EOF'
#include <stdio.h>
#include <unistd.h>
#include <string.h>
#include <sys/utsname.h>
#include <sys/statfs.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/reboot.h>
#include <linux/magic.h>
int main(void) {
    struct utsname u;
    struct statfs fs, sys;
    struct stat root, disk;
    char marker[64]={0};
    FILE *f=fopen("/ghost-root-marker","r");
    if (!f || !fgets(marker,sizeof(marker),f)) return 1;
    fclose(f);
    if (strcmp(marker,"ghostkernel-nvme-fixture\n") || uname(&u) ||
        statfs("/",&fs) || fs.f_type!=EXT4_SUPER_MAGIC ||
        statfs("/sys",&sys) || sys.f_type!=SYSFS_MAGIC ||
        stat("/",&root) || stat("/dev/nvme0n1",&disk) ||
        !S_ISBLK(disk.st_mode) || root.st_dev!=disk.st_rdev ||
        access("/sys/module/nvme",F_OK)) return 2;
    f=fopen("/sys/module/module/parameters/sig_enforce","r");
    if (!f || fgetc(f)!='Y') return 3;
    fclose(f);
    printf("GHOST_NVME_OK release=%s mode=%s fs=ext4 sig_enforce=Y\n",
        u.release,access("/sys/firmware/efi",F_OK)==0?"UEFI":"BIOS");
    fflush(stdout);
    sync();
    reboot(RB_POWER_OFF);
    return 4;
}
EOF
timeout 30s /usr/bin/gcc -static -O2 -Wall -Wextra -o "$d/root/init" "$d/init.c"
printf 'ghostkernel-nvme-fixture\n' > "$d/root/ghost-root-marker"
truncate -s 64M "$d/template.ext4"
timeout 30s /usr/bin/mke2fs -q -F -t ext4 -d "$d/root" "$d/template.ext4"
before=$(sha256sum "$d/template.ext4" | cut -d ' ' -f1)
for profile in default recovery; do
    ramfs="$normal"
    [[ "$profile" != recovery ]] || ramfs="$recovery"
    for mode in BIOS UEFI; do
        disk="$d/$profile-$mode.ext4"
        cp --reflink=auto "$d/template.ext4" "$disk"
        extra=()
        if [[ "$mode" == UEFI ]]; then
            cp -- "$vars" "$d/vars.fd"
            extra=(-drive "if=pflash,format=raw,readonly=on,file=$code" -drive "if=pflash,format=raw,file=$d/vars.fd")
        fi
        timeout --kill-after=5s 45s nice -n 10 /usr/bin/qemu-system-x86_64 \
            -machine q35 -accel kvm -cpu host -smp 1 -m 768 -nodefaults \
            -display none -serial stdio -monitor none -nic none -no-reboot \
            "${extra[@]}" -kernel "$image" -initrd "$ramfs" \
            -drive "file=$disk,if=none,format=raw,id=rootdisk" \
            -device nvme,drive=rootdisk,serial=ghostfixture \
            -append "root=/dev/nvme0n1 rw rootwait init=/init console=ttyS0 panic=1 plymouth.enable=0 module.sig_enforce=1" \
            > "$d/boot.log" 2>&1 || { tail -25 "$d/boot.log" >&2; exit 1; }
        expected="GHOST_NVME_OK release=$release mode=$mode fs=ext4 sig_enforce=Y"
        [[ $(tr -d '\r' < "$d/boot.log" | grep -aFc "$expected") == 1 ]] || { tail -25 "$d/boot.log" >&2; exit 1; }
        echo "$profile: $expected"
    done
done
[[ "$before" == "$(sha256sum "$d/template.ext4" | cut -d ' ' -f1)" ]] || exit 1
sha256sum -c "$d/inputs.sha256"
echo "Four NVMe guest boots passed; original disk template unchanged."
echo "Development fixture only; not real hardware, full installed OS or release signing validation."
