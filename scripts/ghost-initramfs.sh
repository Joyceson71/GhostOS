#!/bin/bash
# Compare initramfs profiles in a private development directory; never install.
set -euo pipefail
umask 077
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
baseline="$ROOT/boot/initramfs/stock.conf"

profile() {
    case "$1" in
        stock) cat "$baseline" ;;
        zstd-fast)
            cat "$baseline"
            printf '\nCOMPRESSION="zstd"\nCOMPRESSION_OPTIONS=(-1 -T2)\n'
            ;;
        lz4-fast)
            cat "$baseline"
            printf '\nCOMPRESSION="lz4"\nCOMPRESSION_OPTIONS=(-1)\n'
            ;;
        *) echo "Unknown initramfs profile: $1" >&2; return 2 ;;
    esac
}

audit() {
    printf '=== Running kernel ===\n'
    uname -r
    printf '\n=== Boot artifacts ===\n'
    for file in /boot/vmlinuz-linux /boot/initramfs-linux.img /boot/initramfs-linux-fallback.img; do
        if [[ -f "$file" ]]; then stat -c '%s bytes  %n' "$file"; else printf '[NOT FOUND] %s\n' "$file"; fi
    done
    printf '\n=== Configured stock preset ===\n'
    if [[ -r /etc/mkinitcpio.d/linux.preset ]]; then
        grep -E '^(PRESETS|ALL_kver|default_image|fallback_image|fallback_options)=' /etc/mkinitcpio.d/linux.preset || true
    fi
    if [[ -r /proc/config.gz ]]; then
        printf '\n=== Supported initramfs compression ===\n'
        zcat /proc/config.gz | grep '^CONFIG_RD_.*=y' || true
    fi
    if [[ -r /boot/initramfs-linux.img ]]; then
        lsinitcpio -a /boot/initramfs-linux.img
    else
        echo "Installed initramfs is not readable by this user; no privilege escalation attempted."
    fi
    echo "Read-only audit complete."
}

compare() {
    (( EUID != 0 )) || { echo "Run this development lab as a regular user." >&2; return 1; }
    for tool in mkinitcpio lsinitcpio zstd lz4 timeout nice; do
        command -v "$tool" >/dev/null || { echo "Missing tool: $tool" >&2; return 1; }
    done
    cmp -s /etc/mkinitcpio.conf "$baseline" || { echo "Installed configuration differs from stock GhostOS; refusing an incomparable build." >&2; return 1; }
    shopt -s nullglob
    local dropins=(/etc/mkinitcpio.conf.d/*.conf)
    (( ${#dropins[@]} == 0 )) || { echo "Custom initramfs drop-ins found; review before comparing." >&2; return 1; }
    local kernel
    kernel=$(uname -r)
    [[ "$kernel" =~ ^[a-zA-Z0-9._+-]+$ && -d "/usr/lib/modules/$kernel" ]] || return 1
    mkdir -p "$ROOT/work/initramfs-lab"
    local stage
    stage=$(mktemp -d "$ROOT/work/initramfs-lab/run.XXXXXXXX")
    echo "Scratch build directory: $stage"
    printf 'profile\tbytes\tbuild_ms\tentries\n' > "$stage/results.tsv"
    printf '%s\n' "$kernel" > "$stage/KERNEL"
    git -C "$ROOT" rev-parse HEAD > "$stage/SOURCE-COMMIT"
    git -C "$ROOT" status --porcelain > "$stage/SOURCE-STATUS"
    sha256sum "$ROOT/scripts/ghost-initramfs.sh" "$baseline" > "$stage/PROFILE-SHA256SUMS"
    local name start end image bytes entries
    for name in stock zstd-fast lz4-fast; do
        profile "$name" > "$stage/$name.conf"
        image="$stage/$name.img"
        start=$(date +%s%3N)
        if ! timeout 120s nice -n 10 mkinitcpio --nopost -n -k "$kernel" -c "$stage/$name.conf" -g "$image" >"$stage/$name.build.log" 2>&1; then
            tail -n 35 "$stage/$name.build.log" >&2
            echo "Build failed; scratch files retained. Nothing installed." >&2
            return 1
        fi
        end=$(date +%s%3N)
        [[ -s "$image" ]] || return 1
        lsinitcpio -l "$image" | LC_ALL=C sort -u > "$stage/$name.inventory"
        for entry in init init_functions usr/bin/busybox usr/bin/plymouthd usr/bin/fsck.ext4; do
            grep -Fxq "$entry" "$stage/$name.inventory" || { echo "Missing required entry: $entry" >&2; return 1; }
        done
        if [[ "$name" != stock ]]; then
            cmp -s "$stage/stock.inventory" "$stage/$name.inventory" || {
                diff -u "$stage/stock.inventory" "$stage/$name.inventory" >&2 || true
                echo "Archive inventory differs; no comparable result." >&2
                return 1
            }
        fi
        lsinitcpio -a "$image" > "$stage/$name.analysis"
        bytes=$(stat -c %s "$image")
        entries=$(wc -l < "$stage/$name.inventory")
        printf '%s\t%s\t%s\t%s\n' "$name" "$bytes" "$((end-start))" "$entries" | tee -a "$stage/results.tsv"
        grep -E 'Early CPIO:|Compressed with:|Estimated decompression time:' "$stage/$name.analysis" || true
    done
    (cd "$stage" && sha256sum stock.img zstd-fast.img lz4-fast.img > SHA256SUMS)
    printf '\nResults: %s/results.tsv\n' "$stage"
    echo "One host-specific comparison; archive path equality is not boot verification."
    echo "No /boot files, presets, GRUB settings or kernel packages were changed."
}

case "${1:-audit}" in
    audit) [[ $# -le 1 ]] || exit 2; audit ;;
    profile) [[ $# == 2 ]] || exit 2; profile "$2" ;;
    compare) [[ $# == 1 ]] || exit 2; compare ;;
    *) echo "Usage: ghost-initramfs.sh audit|profile NAME|compare" >&2; exit 2 ;;
esac
