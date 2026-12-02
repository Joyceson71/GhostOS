#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

AIROOT="$ROOT/iso/ghostos/airootfs"
BACKUP="$HOME/.ghostos-backups/maintenance-$(date +%s)"

echo "=================================="
echo " GhostOS Maintenance Suite"
echo "=================================="

mkdir -p "$BACKUP"
cp -a tools config scripts "$BACKUP/"

mkdir -p tools docs config/ghostos

# ==================================
# 1. GHOSTBACKUP
# ==================================

cat > tools/ghost-backup <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
umask 077

test -f /etc/ghostos-release || {
    echo "GhostOS required."
    exit 1
}

if (( EUID == 0 )); then
    echo "Run as your normal desktop user."
    exit 1
fi

CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}"
BACKUPS="$HOME/.local/share/ghostos/backups"

mkdir -p "$BACKUPS"

case "${1:-create}" in

    create)
        NAME="ghostos-$(date +%Y%m%d-%H%M%S)-$$"
        DEST="$BACKUPS/$NAME"

        mkdir -p "$DEST/config"

        for dir in hypr quickshell waybar \
            ghostos kitty rofi dunst fastfetch; do

            if [[ -d "$CONFIG/$dir" ]]; then
                cp -a "$CONFIG/$dir" "$DEST/config/"
            fi
        done

        pacman -Q > "$DEST/packages.txt"
        pacman -Qqe > "$DEST/explicit-packages.txt"

        cp /etc/os-release "$DEST/os-release"

        date -Is > "$DEST/created"

        echo "[OK] Backup created:"
        echo "$DEST"
        ;;

    list)
        find "$BACKUPS" \
            -mindepth 1 -maxdepth 1 \
            -type d -printf '%f\n' | sort -r
        ;;

    *)
        echo "Usage: ghost-backup create|list"
        exit 1
        ;;
esac
EOF

chmod +x tools/ghost-backup

# ==================================
# 2. GHOSTUPDATE
# ==================================

cat > tools/ghost-update <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

test -f /etc/ghostos-release || {
    echo "GhostUpdate requires GhostOS."
    exit 1
}

if (( EUID == 0 )); then
    echo "Run GhostUpdate as your normal user."
    exit 1
fi

STATE="${XDG_STATE_HOME:-$HOME/.local/state}/ghostos"

mkdir -p "$STATE"

case "${1:-check}" in

    check)
        echo "=== Available upstream updates ==="

        status=0
        checkupdates || status=$?

        case "$status" in
            0) ;;
            2) echo "No updates available." ;;
            *) exit "$status" ;;
        esac
        ;;

    upgrade)
        if [[ ! -f /etc/ghostos-install-state ]] ||
           [[ -d /run/archiso/bootmnt ]]; then

            echo "System updates require installed GhostOS."
            exit 1
        fi

        echo "================================"
        echo " GhostOS System Update"
        echo "================================"

        echo "Review upstream maintenance notices:"
        echo "https://archlinux.org/news/"
        echo ""
        echo "Third-party packages may require rebuilding."

        read -rp "Continue with full upgrade? [y/N] " confirm

        [[ "$confirm" =~ ^[Yy]$ ]] || exit 0

        ghost-backup create

        LOG="$STATE/update-$(date +%Y%m%d-%H%M%S).log"

        sudo pacman -Syu 2>&1 | tee "$LOG"

        echo ""
        echo "[OK] Package transaction completed."
        echo "Review any .pacnew configuration files."
        echo "Log: $LOG"

        echo ""
        echo "=== Foreign packages ==="
        pacman -Qm || true
        ;;

    history)
        find "$STATE" -maxdepth 1 \
            -name 'update-*.log' -print
        ;;

    packages)
        pacman -Q
        ;;

    *)
        echo "Usage: ghost-update check|upgrade|history|packages"
        exit 1
        ;;
esac
EOF

chmod +x tools/ghost-update

# ==================================
# 3. GHOSTRECOVERY
# ==================================

cat > tools/ghost-recovery <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

test -f /etc/ghostos-release || {
    echo "GhostRecovery requires GhostOS."
    exit 1
}

if (( EUID == 0 )); then
    echo "Run as your normal desktop user."
    exit 1
fi

CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}"
BACKUPS="$HOME/.local/share/ghostos/backups"

mkdir -p "$CONFIG/ghostos"

restore_configs() {
    local SOURCE="$1"

    test -d "$SOURCE"

    echo "Restoring desktop configuration."
    echo "A backup of your current settings will be created."

    ghost-backup create

    for dir in hypr quickshell waybar \
        ghostos kitty rofi dunst fastfetch; do

        [[ -d "$SOURCE/$dir" ]] || continue

        if [[ -L "$CONFIG/$dir" ]]; then
            echo "Skipping symbolic link: $CONFIG/$dir"
            continue
        fi

        if [[ -e "$CONFIG/$dir" ]]; then
            mv "$CONFIG/$dir" \
                "$CONFIG/$dir.pre-restore-$(date +%s)-$$"
        fi

        cp -a "$SOURCE/$dir" "$CONFIG/"
    done

    echo "[OK] Configuration restored."
    echo "Log out and log back in."
}

case "${1:-help}" in

    safe)
        ghost-shell safe
        echo "Safe mode will activate on next login."
        ;;

    normal)
        ghost-shell normal
        ;;

    list)
        ghost-backup list
        ;;

    restore)
        NAME="${2:?Specify a backup name}"

        [[ "$NAME" =~ ^ghostos-[0-9]{8}-[0-9]{6}-[0-9]+$ ]] || {
            echo "Invalid backup name."
            exit 1
        }

        restore_configs "$BACKUPS/$NAME/config"
        ;;

    reset)
        read -rp "Restore factory desktop settings? [y/N] " confirm

        [[ "$confirm" =~ ^[Yy]$ ]] || exit 0

        restore_configs "/etc/skel/.config"
        ;;

    diagnostics)
        ghost-health
        ;;

    *)
        echo "GhostRecovery commands:"
        echo "  safe"
        echo "  normal"
        echo "  list"
        echo "  restore BACKUP_NAME"
        echo "  reset"
        echo "  diagnostics"
        ;;
esac
EOF

chmod +x tools/ghost-recovery

# ==================================
# 4. GHOSTDOCTOR
# ==================================

cat > tools/ghost-doctor <<'EOF'
#!/usr/bin/env bash
set -u

test -f /etc/ghostos-release || {
    echo "GhostOS required."
    exit 1
}

echo "================================"
echo " GhostOS System Diagnostics"
echo "================================"

echo "=== System identity ==="
cat /etc/os-release

echo "=== Kernel ==="
uname -r

echo "=== Storage ==="
df -h /

echo "=== Memory ==="
free -h

echo "=== Failed system services ==="
systemctl --failed --no-pager

echo "=== Package database ==="
pacman -Dk

echo "=== Foreign packages ==="
pacman -Qm || true

echo "=== Pending configuration changes ==="
find /etc -name '*.pacnew' \
    -o -name '*.pacsave' 2>/dev/null

echo "=== Boot status ==="

if [[ -d /sys/firmware/efi ]]; then
    echo "UEFI"
else
    echo "Legacy BIOS"
fi

echo "=== Installation status ==="
cat /etc/ghostos-install-state 2>/dev/null ||
    echo "Live or unverified installation"

echo "=== Desktop health ==="
ghost-health || true

echo "================================"
echo " Diagnostics complete"
echo "================================"
EOF

chmod +x tools/ghost-doctor

# ==================================
# 5. GHOSTMAINTENANCE
# ==================================

cat > tools/ghost-maintenance <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

test -f /etc/ghostos-release || {
    echo "GhostOS required."
    exit 1
}

case "${1:-status}" in

    status)
        echo "=== Package cache ==="
        du -sh /var/cache/pacman/pkg

        echo "=== Journal usage ==="
        journalctl --disk-usage

        echo "=== Storage ==="
        df -h /
        ;;

    clean-cache)
        test -f /etc/ghostos-install-state || {
            echo "Installed GhostOS required."
            exit 1
        }

        echo "Keeping the latest three cached versions."

        read -rp "Clean older package files? [y/N] " confirm

        [[ "$confirm" =~ ^[Yy]$ ]] || exit 0

        sudo paccache -r -k 3
        ;;

    *)
        echo "Usage: ghost-maintenance status|clean-cache"
        exit 1
        ;;
esac
EOF

chmod +x tools/ghost-maintenance

# ==================================
# 6. PACKAGE DEPENDENCIES
# ==================================

for pkg in pacman-contrib sudo \
    util-linux coreutils jq; do

    pacman -Si "$pkg" >/dev/null || {
        echo "[ERROR] Missing package: $pkg"
        exit 1
    }

    grep -Fxq "$pkg" packages/system.txt ||
        echo "$pkg" >> packages/system.txt
done

# ==================================
# 7. ISO INTEGRATION
# ==================================

for tool in ghost-update ghost-backup \
    ghost-recovery ghost-doctor ghost-maintenance; do

    bash -n "tools/$tool"

    install -Dm755 "tools/$tool" \
        "$AIROOT/usr/local/bin/$tool"

    permission="file_permissions[\"/usr/local/bin/$tool\"]=\"0:0:755\""

    grep -Fxq "$permission" \
        iso/ghostos/profiledef.sh ||
        printf '%s\n' "$permission" \
        >> iso/ghostos/profiledef.sh

    echo "[OK] Installed: $tool"
done

# ==================================
# 8. DESKTOP SHORTCUTS
# ==================================

python - <<'PY'
from pathlib import Path

p = Path("config/hypr/hyprland.lua")
s = p.read_text()

marker = "-- BEGIN GHOST MAINTENANCE"

if marker not in s:
    s += '''

-- BEGIN GHOST MAINTENANCE

hl.bind("SUPER + ALT + U",
    hl.dsp.exec_cmd("kitty ghost-update check"))

hl.bind("SUPER + ALT + D",
    hl.dsp.exec_cmd("kitty ghost-doctor"))

hl.bind("SUPER + ALT + B",
    hl.dsp.exec_cmd("kitty ghost-backup create"))

-- END GHOST MAINTENANCE
'''

p.write_text(s)
PY

# ==================================
# 9. APPLICATION LAUNCHERS
# ==================================

APPS="$AIROOT/usr/share/applications"

mkdir -p "$APPS"

cat > "$APPS/ghostos-update.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=GhostUpdate
Comment=Check GhostOS package updates
Exec=ghost-update check
Icon=system-software-update
Terminal=true
Categories=System;
EOF

cat > "$APPS/ghostos-doctor.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=GhostDoctor
Comment=System health diagnostics
Exec=ghost-doctor
Icon=utilities-system-monitor
Terminal=true
Categories=System;
EOF

cat > "$APPS/ghostos-backup.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=GhostBackup
Comment=Back up desktop configuration
Exec=ghost-backup create
Icon=document-save
Terminal=true
Categories=System;
EOF

# ==================================
# 10. DOCUMENTATION
# ==================================

cat > docs/MAINTENANCE.md <<'EOF'
# GhostOS Maintenance Suite

## Updates

    ghost-update check
    ghost-update upgrade
    ghost-update history

Review upstream maintenance notices before upgrading.

Never disable package signature verification.

## Backups

    ghost-backup create
    ghost-backup list

Backups contain desktop configurations and package lists.

They are stored under:

    ~/.local/share/ghostos/backups/

These are not complete system or personal-data backups.

## Recovery

    ghost-recovery safe
    ghost-recovery normal
    ghost-recovery list
    ghost-recovery restore BACKUP_NAME
    ghost-recovery reset

## Diagnostics

    ghost-doctor
    ghost-health

## Maintenance

    ghost-maintenance status
    ghost-maintenance clean-cache

## Limitations

GhostOS currently uses upstream package repositories.
Custom package updates require separate distribution.

Configuration backups do not provide atomic system rollback.
EOF

# ==================================
# 11. FINAL VALIDATION
# ==================================

if command -v luac >/dev/null; then
    luac -p config/hypr/hyprland.lua
fi

./scripts/prepare-iso.sh

for tool in ghost-update ghost-backup \
    ghost-recovery ghost-doctor ghost-maintenance; do

    test -x "$AIROOT/usr/local/bin/$tool"
done

echo ""
echo "=================================="
echo " GhostOS Maintenance Suite Ready"
echo "=================================="

echo "Backup: $BACKUP"
echo "Runtime testing required."

git status --short

