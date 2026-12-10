#!/bin/bash
# Compile only, never install, sign or load an external module on the host.
set -euo pipefail
umask 077
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
[[ $# == 2 && $EUID != 0 && -d "$2" && ! -L "$2" ]] || {
    echo "Usage (normal user): $0 --object-lab PATCH_LAB_SOURCE | --headers AUDITED_PRIVATE_HEADERS_BUILD_DIR" >&2
    exit 2
}
headers=$(realpath -- "$2")
case "$1" in
    --object-lab)
        [[ "$headers" == "$ROOT"/work/ghostkernel/patch-lab.*/linux-7.3.7 ]] || exit 1
        release=7.3.7-arch1-ghostos-patchlab
        target=ghostos_probe.o
        ;;
    --headers)
        # Require a separately extracted trusted local 1.3 headers package,
        # already inspected by ghostkernel-headers-audit.py.
        [[ "$headers" == "$ROOT"/work/ghostkernel/headers-lab.*/usr/lib/modules/7.3.7-arch1-1.3-ghostos/build ]] || exit 1
        release=7.3.7-arch1-1.3-ghostos
        [[ -s "$headers/Module.symvers" && -s "$headers/vmlinux" ]] || exit 1
        if pgrep -x makepkg >/dev/null; then echo "Wait until package build exits before the full module test." >&2; exit 1; fi
        target=modules
        ;;
    *) exit 2 ;;
esac
[[ "$(cat "$headers/include/config/kernel.release")" == "$release" ]] || exit 1
printf '%s  %s\n' 929fe7f6edf916f00b55f8cbe1fafc4ce1c9820919162b48308ee99e4f955035 "$headers/.config" | sha256sum -c -
command -v bwrap >/dev/null
d=$(mktemp -d "$ROOT/work/ghostkernel/external-module.XXXXXXXX")
echo "Private module lab: $d"
cp -- "$ROOT/kernel/tests/external-module/ghostos_probe.c" "$ROOT/kernel/tests/external-module/Makefile" "$d/"
timeout --kill-after=5s 90s nice -n 15 bwrap \
    --unshare-all --die-with-parent --cap-drop ALL \
    --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 \
    --proc /proc --dev /dev --tmpfs /tmp --dir /home \
    --ro-bind "$headers" /headers --bind "$d" /module \
    --clearenv --setenv PATH /usr/bin --setenv HOME /tmp --setenv LC_ALL C \
    --chdir /module /usr/bin/make -j1 -C /headers M=/module "$target" \
    > "$d/build.log" 2>&1 || { tail -50 "$d/build.log" >&2; exit 1; }
cat "$d/build.log"
if [[ "$target" == modules ]]; then
    file="$d/ghostos_probe.ko"
    [[ -s "$file" && ! -L "$file" ]] || exit 1
    [[ "$(modinfo -F name "$file")" == ghostos_probe ]] || exit 1
    [[ "$(modinfo -F license "$file")" == GPL ]] || exit 1
    [[ "$(modinfo -F vermagic "$file")" == "$release "* ]] || exit 1
    [[ -z "$(modinfo -F signer "$file")" ]] || { echo "Unexpected external module signature" >&2; exit 1; }
    python3 -B "$ROOT/scripts/ghostkernel-module-abi.py" "$file" "$headers" | tee "$d/abi.json"
    echo "Full unsigned external module compiled; not loaded or authorized for installation."
else
    file="$d/ghostos_probe.o"
    [[ -s "$file" && ! -L "$file" ]] || exit 1
    echo "Object-only compilation; no linked module or DKMS runtime validation."
fi
nm --defined-only "$file" > "$d/symbols.txt"
grep -E '[[:space:]](init_module|cleanup_module)$' "$d/symbols.txt"
[[ "$(grep -Ec '[[:space:]](init_module|cleanup_module)$' "$d/symbols.txt")" == 2 ]] || exit 1
sha256sum "$file"
printf '%s  %s\n' 929fe7f6edf916f00b55f8cbe1fafc4ce1c9820919162b48308ee99e4f955035 "$headers/.config" | sha256sum -c -
