#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

AIROOT="$ROOT/iso/ghostos/airootfs"
BACKUP="$HOME/.ghostos-backups/vm-fix-$(date +%s)"

echo "================================="
echo " GhostOS Virtualization Fix"
echo "================================="

mkdir -p "$BACKUP"
cp -a config tools scripts packages "$BACKUP/"

echo "[OK] Backup: $BACKUP"

# 1. GUEST INTEGRATION PACKAGES

for pkg in \
    virtualbox-guest-utils \
    spice-vdagent \
    qemu-guest-agent \
    wl-clipboard \
    xclip \
    xsel \
    kitty; do

    if ! pacman -Si "$pkg" >/dev/null 2>&1; then
        echo "[ERROR] Package unavailable: $pkg"
        exit 1
    fi

    grep -Fxq "$pkg" packages/desktop.txt ||
        echo "$pkg" >> packages/desktop.txt

    echo "[OK] Package: $pkg"
done

# 2. GHOSTMOTION BUG FIX

sed -i 's/curve = /bezier = /g' \
    config/hypr/modules/motion.lua

if [[ -f scripts/upgrade-spectre.sh ]]; then
    sed -i 's/curve = /bezier = /g' \
        scripts/upgrade-spectre.sh
fi

# 3. VIRTUALIZATION SESSION STARTUP

cat > tools/ghost-vm-agent <<'EOF'
#!/usr/bin/env bash

test -f /etc/ghostos-release || exit 1

STATE="${XDG_STATE_HOME:-$HOME/.local/state}/ghostos"
mkdir -p "$STATE"

exec >> "$STATE/vm-agent.log" 2>&1

echo "=== $(date -Is) ==="

VM=$(systemd-detect-virt || true)

echo "Virtualization: $VM"

case "$VM" in

    oracle)
        if command -v VBoxClient >/dev/null; then
            VBoxClient --clipboard
        fi
        ;;

    qemu|kvm)
        if command -v spice-vdagent >/dev/null; then
            if ! pgrep -x -u "$(id -u)" spice-vdagent >/dev/null; then
                spice-vdagent
            fi
        fi
        ;;

    *)
        echo "No supported VM integration required."
        ;;
esac
EOF

chmod +x tools/ghost-vm-agent

# 4. KITTY CLIPBOARD SUPPORT

python - <<'PY'
from pathlib import Path

p = Path("config/kitty/kitty.conf")
s = p.read_text()

marker = "# BEGIN GHOST CLIPBOARD"

if marker not in s:
    s += """

# BEGIN GHOST CLIPBOARD

map ctrl+shift+c copy_to_clipboard
map ctrl+shift+v paste_from_clipboard
map ctrl+insert copy_to_clipboard
map shift+insert paste_from_clipboard

copy_on_select clipboard

# END GHOST CLIPBOARD
"""

p.write_text(s)
PY

# 5. VM FRIENDLY KEYBOARD SHORTCUTS

python - <<'PY'
from pathlib import Path

p = Path("config/hypr/hyprland.lua")
s = p.read_text()

marker = "-- BEGIN GHOST VM INTEGRATION"

if marker not in s:
    s += '''

-- BEGIN GHOST VM INTEGRATION

hl.on("hyprland.start", function()
    hl.exec_cmd("ghost-vm-agent")
end)

hl.bind("CTRL + ALT + T",
    hl.dsp.exec_cmd("kitty"))

hl.bind("CTRL + ALT + A",
    hl.dsp.exec_cmd("rofi -show drun"))

hl.bind("CTRL + ALT + F",
    hl.dsp.exec_cmd("dolphin"))

hl.bind("CTRL + ALT + Y",
    hl.dsp.exec_cmd("ghost-theme menu"))

hl.bind("CTRL + ALT + R",
    hl.dsp.exec_cmd("hyprctl reload"))

hl.bind("CTRL + ALT + H",
    hl.dsp.exec_cmd("kitty ghost-health"))

hl.bind("CTRL + ALT + W",
    hl.dsp.exec_cmd("ghost-shell fallback"))

-- END GHOST VM INTEGRATION
'''

p.write_text(s)
PY

# 6. VIRTUALBOX SYSTEM SERVICE

SERVICES="$AIROOT/etc/systemd/system"

mkdir -p "$SERVICES/multi-user.target.wants"

ln -sfn /usr/lib/systemd/system/vboxservice.service \
    "$SERVICES/multi-user.target.wants/vboxservice.service"

# 7. VM DIAGNOSTIC UTILITY

cat > tools/ghost-vm-check <<'EOF'
#!/usr/bin/env bash

echo "=== Virtualization ==="
systemd-detect-virt

echo "=== Guest integration packages ==="
pacman -Q virtualbox-guest-utils \
    spice-vdagent qemu-guest-agent \
    wl-clipboard 2>/dev/null

echo "=== Guest integration processes ==="
pgrep -af 'VBoxClient|VBoxService|spice-vdagent|qemu-ga' || true

echo "=== VirtualBox service ==="
systemctl status vboxservice --no-pager || true

echo "=== Clipboard tools ==="
command -v wl-copy
command -v wl-paste

echo "=== Session ==="
echo "$XDG_SESSION_TYPE"

echo "=== VM agent log ==="
cat "${XDG_STATE_HOME:-$HOME/.local/state}/ghostos/vm-agent.log" \
    2>/dev/null || true

echo "=== Hyprland errors ==="
hyprctl configerrors
EOF

chmod +x tools/ghost-vm-check

# 8. DEPLOY UTILITIES

for tool in ghost-vm-agent ghost-vm-check; do

    bash -n "tools/$tool"

    install -Dm755 "tools/$tool" \
        "$AIROOT/usr/local/bin/$tool"

    permission="file_permissions[\"/usr/local/bin/$tool\"]=\"0:0:755\""

    grep -Fxq "$permission" \
        iso/ghostos/profiledef.sh ||
        printf '%s\n' "$permission" \
        >> iso/ghostos/profiledef.sh

done

# 9. VALIDATE CONFIGURATION

if command -v luac >/dev/null; then
    luac -p config/hypr/hyprland.lua
    luac -p config/hypr/modules/motion.lua
fi

./scripts/prepare-iso.sh

echo ""
echo "================================="
echo " GhostOS VM integration prepared"
echo "================================="
echo "Backup: $BACKUP"

git status --short

