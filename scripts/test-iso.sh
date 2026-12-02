#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

source "$ROOT/scripts/release-profile.sh"
ISO="$ROOT/out/$ISO"
TEST="$ROOT/testing"
DISK="$TEST/ghostos-test.qcow2"

MODE="${1:-uefi}"
RAM=3072
CPUS=2

mkdir -p "$TEST"
# Local-only test control sockets; do not expose these to network clients.
umask 077
CONTROL="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/ghostos-testbench"
install -d -m 0700 "$CONTROL"
exec 9>"$CONTROL/lock"
flock -n 9 || { echo "A GhostOS testbench is already running." >&2; exit 1; }
for sock in "$CONTROL/qmp.sock" "$CONTROL/agent.sock"; do
    if [[ -S "$sock" ]]; then rm -- "$sock"; fi
done

[[ "$MODE" == installed || -s "$ISO" ]] || {
    echo "[ERROR] GhostOS ISO not found."
    exit 1
}

if [[ "$MODE" != installed ]]; then
    if [[ -s "$ISO.sha256" ]]; then
        (cd "$(dirname "$ISO")" && sha256sum --strict -c "$(basename "$ISO").sha256")
    else
        echo "Warning: legacy ISO without checksum sidecar; not release-verified." >&2
    fi
    if [[ -s "$ISO.commit" && $(cat "$ISO.commit") != $(git -C "$ROOT" rev-parse HEAD) ]]; then
        echo "Testing a previously built commit: $(cat "$ISO.commit")." >&2
    fi
fi

if [[ ! -f "$DISK" ]]; then
    qemu-img create -f qcow2 "$DISK" 40G
fi

ACCEL=(-accel tcg -cpu max)

if [[ -r /dev/kvm && -w /dev/kvm ]]; then
    ACCEL=(-enable-kvm -cpu host)
fi

COMMON=(
    "${ACCEL[@]}"
    -machine q35
    -m "$RAM"
    -smp "$CPUS"
    -drive "file=$DISK,format=qcow2,if=virtio"
    -device virtio-vga
    -device virtio-net-pci,netdev=net0
    -netdev user,id=net0
    -device virtio-rng-pci
    -device qemu-xhci
    -device usb-tablet
    # Connect the installed guest clipboard agent to the local GTK viewer.
    -device virtio-serial-pci,id=ghostos-serial
    -chardev qemu-vdagent,id=ghostos-clipboard,clipboard=on
    -device virtserialport,bus=ghostos-serial.0,chardev=ghostos-clipboard,name=com.redhat.spice.0
    -chardev "socket,id=ghostos-agent,path=$CONTROL/agent.sock,server=on,wait=off"
    -device virtserialport,bus=ghostos-serial.0,chardev=ghostos-agent,name=org.qemu.guest_agent.0
    -qmp "unix:$CONTROL/qmp.sock,server=on,wait=off"
    -display gtk,clipboard=on,grab-on-hover=on
)

case "$MODE" in

    uefi|installed)
        CODE="/usr/share/edk2/x64/OVMF_CODE.4m.fd"
        VARS="/usr/share/edk2/x64/OVMF_VARS.4m.fd"

        test -f "$CODE"
        test -f "$VARS"

        if [[ ! -f "$TEST/OVMF_VARS.fd" ]]; then
            cp "$VARS" "$TEST/OVMF_VARS.fd"
        fi

        COMMON+=(
            -drive "if=pflash,format=raw,readonly=on,file=$CODE"
            -drive "if=pflash,format=raw,file=$TEST/OVMF_VARS.fd"
        )
        ;;

    bios)
        ;;

    *)
        echo "Usage: $0 uefi|bios|installed"
        exit 1
        ;;
esac

if [[ "$MODE" != installed ]]; then
    COMMON+=(
        -cdrom "$ISO"
        -boot once=d
    )
fi

echo "================================"
echo " GhostOS Virtual Machine Test"
echo " Mode: $MODE"
echo " Memory: ${RAM}MB"
echo " CPUs: $CPUS"
echo " Clipboard: guest agent enabled"
echo "================================"

exec qemu-system-x86_64 "${COMMON[@]}"
