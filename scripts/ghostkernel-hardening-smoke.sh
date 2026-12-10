#!/bin/bash
# Test the optional hardened runtime profile in isolated, diskless KVM guests.
set -euo pipefail
umask 077
release=7.3.7-arch1-1.1-ghostos
expected=6d13cfe619398beaa74831d136cc57f4db51235d597d977f342c1e5ed3d18b5f
if [[ ${1:-} == --patched ]]; then
    shift
    release=7.3.7-arch1-1.2-ghostos
    expected=8605a05fd3a2ff85f9c2a16f8d0943aa0d1b8715e49d87e93e23cb70a7b5557b
fi
[[ $# == 1 && $EUID != 0 && -f "$1" && ! -L "$1" ]] || {
    echo "Usage (normal user): $0 [--patched] /path/to/verified/bzImage" >&2; exit 2;
}
image=$(realpath -- "$1")
printf '%s  %s\n' "$expected" "$image" | sha256sum -c -
[[ -r /dev/kvm && -w /dev/kvm ]] || exit 1
code=/usr/share/edk2/x64/OVMF_CODE.4m.fd
vars=/usr/share/edk2/x64/OVMF_VARS.4m.fd
[[ -r "$code" && -r "$vars" ]] || exit 1
d=$(mktemp -d /tmp/ghostkernel-hardening.XXXXXXXX)
trap 'rm -rf -- "$d"' EXIT
cp -- "$image" "$d/bzImage"
printf '%s  %s\n' "$expected" "$d/bzImage" | sha256sum -c -
cat > "$d/init.c" <<'EOF'
#include <stdio.h>
#include <unistd.h>
#include <string.h>
#include <sys/utsname.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/reboot.h>
static int matches(const char *path,const char *wanted,int exact) {
    char buf[256]={0};
    FILE *f=fopen(path,"r");
    if (!f) {perror(path);return 0;}
    size_t n=fread(buf,1,sizeof(buf)-1,f);
    int eof=feof(f);
    fclose(f);
    return n>0 && eof && (exact ? strcmp(buf,wanted)==0 : strstr(buf,wanted)!=NULL);
}
int main(void) {
    struct utsname u;
    if (uname(&u) || mkdir("/sys",0755) || mkdir("/proc",0755) ||
        mount("sysfs","/sys","sysfs",0,NULL) ||
        mount("proc","/proc","proc",0,NULL) ||
        mount("securityfs","/sys/kernel/security","securityfs",0,NULL)) return 1;
    if (strcmp(u.release,EXPECTED_RELEASE) ||
        !matches("/sys/kernel/security/lockdown","[integrity]",0) ||
        !matches("/sys/module/module/parameters/sig_enforce","Y\n",1) ||
        !matches("/proc/sys/kernel/unprivileged_bpf_disabled","2\n",1)) return 2;
    printf("GHOST_HARDENING_OK release=%s mode=%s lockdown=integrity sig_enforce=Y unprivileged_bpf_disabled=2\n",
        u.release,access("/sys/firmware/efi",F_OK)==0?"UEFI":"BIOS");
    fflush(stdout);reboot(RB_POWER_OFF);return 3;
}
EOF
timeout 30s /usr/bin/gcc -static -O2 -Wall -Wextra "-DEXPECTED_RELEASE=\"$release\"" -o "$d/init" "$d/init.c"
(cd "$d"; printf 'init\0' | /usr/bin/cpio --null -o -H newc --quiet | /usr/bin/gzip -n > "$d/initramfs.gz")
for mode in BIOS UEFI; do
    extra=()
    if [[ "$mode" == UEFI ]]; then
        cp -- "$vars" "$d/vars.fd"
        extra=(-drive "if=pflash,format=raw,readonly=on,file=$code" -drive "if=pflash,format=raw,file=$d/vars.fd")
    fi
    timeout --kill-after=5s 45s nice -n 10 /usr/bin/qemu-system-x86_64 \
        -machine q35 -accel kvm -cpu host -smp 1 -m 512 -nodefaults \
        -display none -serial stdio -monitor none -nic none -no-reboot \
        "${extra[@]}" -kernel "$d/bzImage" -initrd "$d/initramfs.gz" \
        -append "console=ttyS0 rdinit=/init panic=1 loglevel=7 lockdown=integrity module.sig_enforce=1 init_on_alloc=1 init_on_free=1" \
        > "$d/boot.log" 2>&1
    marker="GHOST_HARDENING_OK release=$release mode=$mode lockdown=integrity sig_enforce=Y unprivileged_bpf_disabled=2"
    [[ $(grep -aFc "$marker" "$d/boot.log") == 1 ]] || { tail -25 "$d/boot.log" >&2; exit 1; }
    grep -aFq 'mem auto-init: stack:all(zero), heap alloc:on, heap free:on' "$d/boot.log"
    grep -aFq 'Checked W+X mappings: passed, no W+X pages found.' "$d/boot.log"
    echo "$marker"
    echo "$mode: heap allocation/free initialization and kernel W+X check passed."
done
printf '%s  %s\n' "$expected" "$image" | sha256sum -c -
echo "Optional runtime hardening smoke tests passed; not an installed-system or hardware test."
