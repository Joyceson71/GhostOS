#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

AIROOT="$PWD/iso/ghostos/airootfs"

mkdir -p tools docs

cat > tools/ghost-report <<'EOF'
#!/usr/bin/env bash

REPORT="$HOME/ghostos-report.txt"

{
    echo "=== GHOSTOS RUNTIME REPORT ==="
    date -Is

    echo "=== OS IDENTITY ==="
    cat /etc/os-release

    echo "=== VIRTUALIZATION ==="
    systemd-detect-virt

    echo "=== HYPRLAND ==="
    hyprctl version
    hyprctl configerrors

    echo "=== DESKTOP ==="
    ghost-shell status

    echo "=== VM INTEGRATION ==="
    ghost-vm-check

    echo "=== NETWORK ==="
    nmcli general status

    echo "=== AUDIO ==="
    wpctl status

    echo "=== THEMES ==="
    ghost-theme list
    ghost-theme current

    echo "=== INSTALLER ==="
    calamares --version
    cat /etc/calamares/settings.conf

    echo "=== INSTALLATION IMAGE ==="
    ls -lh /run/archiso/bootmnt/arch/x86_64/

    echo "=== STORAGE ==="
    lsblk -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINTS

    echo "=== BOOT MODE ==="
    if [[ -d /sys/firmware/efi ]]; then
        echo UEFI
    else
        echo BIOS
    fi

    echo "=== FAILED SERVICES ==="
    systemctl --failed --no-pager
    systemctl --user --failed --no-pager

    echo "=== MEMORY ==="
    free -h

    echo "=== DESKTOP LOG ==="
    ghost-shell logs

    echo "=== END OF REPORT ==="

} > "$REPORT" 2>&1

echo "Report saved: $REPORT"

notify-send "GhostOS" \
    "Diagnostic report generated" || true
EOF

chmod +x tools/ghost-report

install -Dm755 tools/ghost-report \
    "$AIROOT/usr/local/bin/ghost-report"

PERMISSION='file_permissions["/usr/local/bin/ghost-report"]="0:0:755"'

grep -Fxq "$PERMISSION" iso/ghostos/profiledef.sh ||
    echo "$PERMISSION" >> iso/ghostos/profiledef.sh

mkdir -p "$AIROOT/usr/share/applications"

cat > "$AIROOT/usr/share/applications/ghostos-report.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=GhostReport
Comment=Generate GhostOS diagnostic report
Exec=ghost-report
Icon=utilities-system-monitor
Terminal=true
Categories=System;
EOF

bash -n tools/ghost-report

./scripts/prepare-iso.sh

echo "[SUCCESS] GhostReport integrated."

