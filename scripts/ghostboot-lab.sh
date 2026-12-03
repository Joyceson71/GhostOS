#!/bin/bash
# Build a broad-driver recovery initramfs in a private scratch directory.
set -euo pipefail
umask 077
export LC_ALL=C
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
[[ $# == 0 && $EUID != 0 ]] || { echo "Run without arguments as a regular user." >&2; exit 2; }
for tool in mkinitcpio lsinitcpio modinfo timeout nice; do
    command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 1; }
done
cmp -s /etc/mkinitcpio.conf "$ROOT/boot/initramfs/stock.conf" || { echo "Custom initramfs configuration: review manually." >&2; exit 1; }
shopt -s nullglob
dropins=(/etc/mkinitcpio.conf.d/*.conf)
(( ${#dropins[@]} == 0 )) || { echo "Custom drop-ins: review manually." >&2; exit 1; }
kernel=$(uname -r)
[[ "$kernel" =~ ^[A-Za-z0-9._+-]+$ && -d "/usr/lib/modules/$kernel" ]] || exit 1
cmp /boot/vmlinuz-linux "/usr/lib/modules/$kernel/vmlinuz" || { echo "Running and installed kernel images differ." >&2; exit 1; }
mkdir -p "$ROOT/work/ghostboot"
stage=$(mktemp -d "$ROOT/work/ghostboot/run.XXXXXXXX")
echo "Scratch directory: $stage"
cat "$ROOT/boot/initramfs/stock.conf" > "$stage/fallback.conf"
printf '\nCOMPRESSION="zstd"\nCOMPRESSION_OPTIONS=(-T2)\n' >> "$stage/fallback.conf"
printf '%s\n' "$kernel" > "$stage/KERNEL"
git -C "$ROOT" rev-parse HEAD > "$stage/SOURCE-COMMIT"
git -C "$ROOT" status --porcelain > "$stage/SOURCE-STATUS"
sha256sum /boot/vmlinuz-linux > "$stage/KERNEL-SHA256"
if ! timeout 180s nice -n 10 mkinitcpio --nopost -n -k "$kernel" -c "$stage/fallback.conf" -S autodetect -g "$stage/fallback.img" >"$stage/build.log" 2>&1; then
    tail -n 35 "$stage/build.log" >&2
    echo "Fallback build failed; scratch files retained." >&2
    exit 1
fi
[[ -s "$stage/fallback.img" ]]
lsinitcpio -l "$stage/fallback.img" | sort -u > "$stage/inventory"
lsinitcpio -a "$stage/fallback.img" > "$stage/analysis"
for entry in init init_functions usr/bin/busybox usr/bin/fsck.ext4 usr/bin/plymouthd; do
    grep -Fxq "$entry" "$stage/inventory" || { echo "Missing $entry" >&2; exit 1; }
done
for module in nvme virtio_blk virtio_pci ext4 ahci xhci_pci; do
    file=$(modinfo -k "$kernel" -F filename "$module")
    if [[ "$file" == '(builtin)' ]]; then
        echo "[BUILT-IN] $module"
    else
        path="usr/lib/modules/$kernel/${file#*/modules/$kernel/}"
        grep -Fxq "$path" "$stage/inventory" || { echo "Missing $module" >&2; exit 1; }
        echo "[INCLUDED] $module"
    fi
done
grep -Eq "^==> Kernel: $kernel$" "$stage/analysis"
(cd "$stage" && sha256sum fallback.img > SHA256SUMS && sha256sum -c SHA256SUMS)
stat -c 'Fallback image: %s bytes' "$stage/fallback.img"
printf 'Archive paths: '; wc -l < "$stage/inventory"
grep -E 'WARNING:|ERROR:' "$stage/build.log" || true
echo "Archive checks passed; actual boot testing required. No /boot or GRUB changes."
