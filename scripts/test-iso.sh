#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

source "$ROOT/scripts/release-profile.sh"
ISO="$ROOT/out/$ISO"
TEST="$ROOT/testing"
MODE="${1:-uefi}"
STRICT=false
if [[ "${2:-}" == --release ]]; then
    STRICT=true
elif [[ $# -gt 1 ]]; then
    echo "Usage: $0 uefi|bios|installed-uefi|installed-bios [--release]" >&2; exit 2
fi
[[ $# -le 2 ]] || exit 2
if [[ "$STRICT" == true ]]; then
    TEST=$(python "$ROOT/scripts/vm-release-candidate.py" "$ISO" "$TEST")
fi

# Keep the BIOS and UEFI install tests on separate disposable files.
case "$MODE" in
    installed) MODE=installed-uefi ;;
    uefi|bios|installed-uefi|installed-bios) ;;
    *) echo "Usage: $0 uefi|bios|installed-uefi|installed-bios" >&2; exit 2 ;;
esac
FIRMWARE=uefi
[[ "$MODE" == bios || "$MODE" == installed-bios ]] && FIRMWARE=bios
if [[ "$FIRMWARE" == uefi ]]; then
    DISK="$TEST/ghostos-test.qcow2"
else
    DISK="$TEST/ghostos-test-bios.qcow2"
fi
LIVE=true
[[ "$MODE" == installed-* ]] && LIVE=false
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

[[ "$LIVE" == false || -s "$ISO" ]] || {
    echo "[ERROR] GhostOS ISO not found."
    exit 1
}

if [[ "$LIVE" == true && "$STRICT" == false ]]; then
    if [[ -s "$ISO.sha256" ]]; then
        (cd "$(dirname "$ISO")" && sha256sum --strict -c "$(basename "$ISO").sha256")
        if [[ -f "$ISO.build.json" ]]; then
            python "$ROOT/scripts/build-provenance.py" verify "$ISO"
        else
            echo "Warning: legacy build without provenance record." >&2
        fi
    else
        echo "Warning: legacy ISO without checksum sidecar; not release-verified." >&2
    fi
    if [[ -s "$ISO.commit" && $(cat "$ISO.commit") != $(git -C "$ROOT" rev-parse HEAD) ]]; then
        echo "Testing a previously built commit: $(cat "$ISO.commit")." >&2
    fi
fi

[[ ! -L "$DISK" ]] || { echo "Refusing a symlink test disk" >&2; exit 1; }
if [[ "$LIVE" == false && ! -f "$DISK" ]]; then
    echo "Install GhostOS onto the $FIRMWARE test disk first." >&2
    exit 1
fi
if [[ ! -f "$DISK" ]]; then
    qemu-img create -f qcow2 "$DISK" 40G
fi

qemu-img info --output=json "$DISK" | jq -e ' .format == "qcow2" and (has("backing-filename") | not) ' >/dev/null || { echo "Test disk must be a standalone qcow2 image." >&2; exit 1; }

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

case "$FIRMWARE" in

    uefi)
        CODE="/usr/share/edk2/x64/OVMF_CODE.4m.fd"
        VARS="/usr/share/edk2/x64/OVMF_VARS.4m.fd"

        test -f "$CODE"
        test -f "$VARS"

        [[ ! -L "$TEST/OVMF_VARS.fd" ]] || exit 1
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
        echo "Invalid firmware mode"
        exit 1
        ;;
esac

if [[ "$LIVE" == true ]]; then
    COMMON+=(
        -cdrom "$ISO"
        -boot once=d
    )
fi

echo "================================"
echo " GhostOS Virtual Machine Test"
echo " Mode: $MODE"
echo " Candidate-bound release test: $STRICT"
echo " Disposable disk: $DISK"
echo " Memory: ${RAM}MB"
echo " CPUs: $CPUS"
echo " Clipboard: guest agent enabled"
echo "================================"

exec qemu-system-x86_64 "${COMMON[@]}"
