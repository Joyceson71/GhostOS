#!/bin/bash
# Build the first GhostOS source patch in a private experimental source tree.
# This is object-level validation, not a new bootable or release kernel.
set -euo pipefail
umask 077
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
[[ $# == 1 && $EUID != 0 ]] || { echo "Usage: $0 PREVIOUSLY_AUTHENTICATED_STAGE" >&2; exit 2; }
stage=$(realpath -- "$1")
[[ "$stage" == "$ROOT"/work/ghostkernel/prepare.* ]] || exit 1
tarball="$stage/sources/linux-7.3.7.tar.xz"
archpatch="$stage/sources/linux-v7.3.7-arch1.patch.zst"
config="$stage/upstream/config.x86_64"
ghostpatch="$ROOT/kernel/patches/0001-ghostos-expose-configured-tick-hz.patch"
for f in "$tarball" "$archpatch" "$config" "$ghostpatch"; do
    [[ -f "$f" && ! -L "$f" ]] || exit 1
done
# Exact bytes previously authenticated from the pinned signed Arch recipe.
printf '%s  %s\n' \
    c4cbb90c12f90d59e49320b9ab0b5e7b7de0c15dd56ede5bc0c81ba16b30e59d "$tarball" \
    23037457924ee72147064f56db027d8d59ad5a5717bf8579fe4b264d81531a51 "$archpatch" \
    53425f7810565a8795f8d0e8b2f37eb8ea0a2c4c63fa25b36c198a365f681a4f "$config" \
    015c49595602fb2bf8e398272e102e7791f2c3fb1ddad326f74a084618d11d16 "$ghostpatch" | sha256sum -c -
if pgrep -x makepkg >/dev/null; then echo "Build already active" >&2; exit 1; fi
d=$(mktemp -d "$ROOT/work/ghostkernel/patch-lab.XXXXXXXX")
echo "Patch lab: $d"
cp -- "$ghostpatch" "$d/ghostos.patch"
printf '%s  %s\n' 015c49595602fb2bf8e398272e102e7791f2c3fb1ddad326f74a084618d11d16 "$d/ghostos.patch" | sha256sum -c -
timeout 120s bsdtar --no-same-owner --no-same-permissions -xf "$tarball" -C "$d"
cd "$d/linux-7.3.7"
zstd -dc "$archpatch" > "$d/arch.patch"
patch --batch --forward --fuzz=0 -p1 < "$d/arch.patch"
patch --dry-run --batch --forward --fuzz=0 -p1 < "$d/ghostos.patch"
patch --batch --forward --fuzz=0 -p1 < "$d/ghostos.patch"
cp -- "$config" .config
scripts/config --disable HZ_1000 --enable HZ_250 --set-val HZ 250
nice -n 10 make -j2 olddefconfig
python3 -B "$ROOT/scripts/ghostkernel-profile.py" verify-config "$config" .config
printf '%s\n' '-ghostos-patchlab' > localversion.20-ghostos
nice -n 10 make -j2 kernel/ksysfs.o > "$d/object-build.log" 2>&1 || { tail -60 "$d/object-build.log"; exit 1; }
test -s kernel/ksysfs.o
nm --defined-only kernel/ksysfs.o > "$d/object-symbols.txt"
grep -E '[[:space:]]ghostos_tick_hz_(show|attr)$' "$d/object-symbols.txt"
test "$(grep -Ec '[[:space:]]ghostos_tick_hz_(show|attr)$' "$d/object-symbols.txt")" = 2
sha256sum kernel/ksysfs.o
echo "Patch object compiled against exact reviewed configuration. No bootable image or package produced."
