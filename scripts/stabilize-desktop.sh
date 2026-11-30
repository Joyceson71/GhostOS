#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

AIROOT="$ROOT/iso/ghostos/airootfs"
BACKUP="$HOME/.ghostos-backups/desktop-$(date +%s)"

echo "=================================="
echo " GhostOS Desktop Stabilization"
echo "=================================="

# 1. BACKUP

mkdir -p "$BACKUP"
cp -a config tools scripts "$BACKUP/"

echo "[OK] Backup: $BACKUP"

# 2. REQUIRED DIRECTORIES

mkdir -p config/ghostos
mkdir -p config/hypr/modules
mkdir -p tools
mkdir -p docs

# 3. DESKTOP SUPERVISOR

cat > tools/ghost-shell <<'EOF'
#!/usr/bin/env bash
set -uo pipefail

if [[ ! -f /etc/ghostos-release ]]; then
    echo "GhostShell must run inside GhostOS."
    exit 1
fi

CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/ghostos"
RUNTIME="${XDG_RUNTIME_DIR:?Missing runtime directory}"

mkdir -p "$STATE"

LOG="$STATE/desktop.log"

case "${1:-start}" in

    start)
        exec 9>"$RUNTIME/ghost-shell.lock"
        flock -n 9 || exit 0

        exec >>"$LOG" 2>&1

        echo "=== Session started: $(date -Is) ==="

        if [[ -f "$CONFIG/ghostos/safe-mode" ]]; then
            echo "Safe mode enabled"
            exec waybar
        fi

        QS=""

        if command -v qs >/dev/null; then
            QS="$(command -v qs)"
        elif command -v quickshell >/dev/null; then
            QS="$(command -v quickshell)"
        fi

        if [[ -n "$QS" ]] &&
           [[ -s "$CONFIG/quickshell/ghostos/shell.qml" ]]; then

            echo "Starting GhostShell"

            "$QS" -c ghostos

            STATUS=$?

            echo "GhostShell exited: $STATUS"
        else
            echo "GhostShell unavailable"
        fi

        echo "Starting Waybar fallback"

        notify-send "GhostOS Recovery" \
            "GhostShell stopped. Starting Waybar." \
            2>/dev/null || true

        exec waybar
        ;;

    fallback)
        if ! pgrep -x -u "$(id -u)" waybar >/dev/null; then
            nohup waybar >>"$LOG" 2>&1 </dev/null &
        fi
        ;;

    safe)
        touch "$CONFIG/ghostos/safe-mode"
        notify-send "GhostOS" \
            "Safe mode enabled for next login."
        ;;

    normal)
        rm -f "$CONFIG/ghostos/safe-mode"
        notify-send "GhostOS" \
            "Normal mode enabled for next login."
        ;;

    status)
        echo "=== GhostShell status ==="
        pgrep -a -u "$(id -u)" \
            'quickshell|qs|waybar' || true

        if [[ -f "$CONFIG/ghostos/safe-mode" ]]; then
            echo "Mode: Safe"
        else
            echo "Mode: Normal"
        fi
        ;;

    logs)
        tail -n 100 "$LOG"
        ;;

    *)
        echo "Usage: ghost-shell start|fallback|safe|normal|status|logs"
        exit 1
        ;;
esac
EOF

chmod +x tools/ghost-shell

# 4. VALIDATE THEME DATABASE

python - <<'PY'
import json
import re
from pathlib import Path

path = Path("config/ghostos/themes.json")
themes = json.loads(path.read_text())

assert len(themes) >= 16, "Missing theme definitions"

for name, palette in themes.items():
    for field in (
        "background", "surface", "accent", "foreground"
    ):
        value = palette.get(field, "")

        if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise ValueError(
                f"Invalid theme: {name}/{field}={value}"
            )

    print(f"[OK] Theme: {name}")

active = Path("config/ghostos/active-theme")

if not active.exists() or active.read_text().strip() not in themes:
    active.write_text("phantom\n")
PY

# 5. HYPRLAND STARTUP CLEANUP

python - <<'PY'
from pathlib import Path

p = Path("config/hypr/hyprland.lua")
s = p.read_text()

# Do not launch a terminal automatically.
s = s.replace('    hl.exec_cmd("kitty")\n', '')

# Resolve the configuration directory consistently.
s = s.replace(
    'dofile(os.getenv("HOME") .. "/.config/hypr/modules/motion.lua")',
    'dofile((os.getenv("XDG_CONFIG_HOME") or '
    '(os.getenv("HOME") .. "/.config")) '
    '.. "/hypr/modules/motion.lua")'
)

# Prevent optional modules from breaking the desktop.
s = s.replace(
    'dofile((os.getenv("XDG_CONFIG_HOME") or '
    '(os.getenv("HOME") .. "/.config")) '
    '.. "/hypr/modules/motion.lua")',
    'local motion_ok, motion_error = pcall(dofile, '
    '(os.getenv("XDG_CONFIG_HOME") or '
    '(os.getenv("HOME") .. "/.config")) '
    '.. "/hypr/modules/motion.lua")\n'
    'if not motion_ok then print(motion_error) end'
)

s = s.replace(
    'dofile((os.getenv("XDG_CONFIG_HOME") or\n'
    '    (os.getenv("HOME") .. "/.config")) ..\n'
    '    "/hypr/modules/theme.lua")',
    'local theme_ok, theme_error = pcall(dofile, '
    '(os.getenv("XDG_CONFIG_HOME") or '
    '(os.getenv("HOME") .. "/.config")) '
    '.. "/hypr/modules/theme.lua")\n'
    'if not theme_ok then print(theme_error) end'
)

marker = "-- BEGIN GHOSTOS RECOVERY"

if marker not in s:
    s += '''

-- BEGIN GHOSTOS RECOVERY

hl.bind("SUPER + SHIFT + T",
    hl.dsp.exec_cmd("kitty"))

hl.bind("SUPER + SHIFT + R",
    hl.dsp.exec_cmd("hyprctl reload"))

hl.bind("SUPER + ALT + F",
    hl.dsp.exec_cmd("ghost-shell fallback"))

hl.bind("SUPER + ALT + S",
    hl.dsp.exec_cmd("ghost-shell safe"))

hl.bind("SUPER + ALT + N",
    hl.dsp.exec_cmd("ghost-shell normal"))

hl.bind("SUPER + ALT + L",
    hl.dsp.exec_cmd("kitty ghost-shell logs"))

-- END GHOSTOS RECOVERY
'''

p.write_text(s)
PY

# 6. CONSISTENT BORDER CONFIGURATION

python - <<'PY'
from pathlib import Path
import re

p = Path("tools/ghost-theme")
s = p.read_text()

pattern = (
    r'        col = \{\n'
    r'            active_border = (.*?),\n'
    r'            inactive_border = (.*?),\n'
    r'        \},'
)

s = re.sub(
    pattern,
    lambda m: (
        '        ["col.active_border"] = '
        + m.group(1) + ',\n'
        '        ["col.inactive_border"] = '
        + m.group(2) + ','
    ),
    s
)

p.write_text(s)
PY

./tools/ghost-theme --prepare "$ROOT/config" phantom

# 7. ENABLE SAFE DEFAULT FOR ALPHA

# Waybar starts by default until Quickshell
# is validated inside the GhostOS VM.

touch config/ghostos/safe-mode

# 8. DESKTOP HEALTH CHECK

cat > tools/ghost-health <<'EOF'
#!/usr/bin/env bash

CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}"

echo "================================"
echo " GhostOS Desktop Health"
echo "================================"

echo "=== OS ==="
cat /etc/os-release

echo "=== SESSION ==="
echo "Desktop: ${XDG_CURRENT_DESKTOP:-unknown}"
echo "Session: ${XDG_SESSION_TYPE:-unknown}"

echo "=== HYPRLAND ==="
hyprctl version || true

echo "=== CONFIGURATION ERRORS ==="
hyprctl configerrors || true

echo "=== MONITORS ==="
hyprctl monitors || true

echo "=== DESKTOP PROCESSES ==="

for process in Hyprland quickshell qs waybar \
    dunst hyprpaper pipewire wireplumber; do

    if pgrep -x -u "$(id -u)" "$process" >/dev/null; then
        echo "[RUNNING] $process"
    else
        echo "[STOPPED] $process"
    fi
done

echo "=== ACTIVE THEME ==="
cat "$CONFIG/ghostos/active-theme"

echo "=== NETWORK ==="
nmcli general status || true

echo "=== AUDIO ==="
wpctl status || true

echo "=== FAILED SERVICES ==="
systemctl --failed --no-pager || true
systemctl --user --failed --no-pager || true

echo "=== DESKTOP LOG ==="
ghost-shell logs || true

echo "=== RESOURCE USAGE ==="
free -h
df -h /

echo "================================"
echo " Health check complete"
echo "================================"
EOF

chmod +x tools/ghost-health

# 9. PACKAGE DEPENDENCIES

for pkg in \
    hyprland quickshell waybar kitty \
    rofi dunst hyprpaper dolphin firefox \
    qt6-declarative pipewire wireplumber \
    brightnessctl pavucontrol \
    networkmanager jq python util-linux \
    libnotify cliphist wl-clipboard \
    grim slurp polkit-kde-agent; do

    if ! pacman -Si "$pkg" >/dev/null 2>&1; then
        echo "[ERROR] Missing package: $pkg"
        exit 1
    fi

    grep -Fxq "$pkg" packages/desktop.txt ||
        echo "$pkg" >> packages/desktop.txt

done

# 10. INSTALL UTILITIES INTO ISO

for tool in ghost-shell ghost-health ghost-theme; do

    install -Dm755 "tools/$tool" \
        "$AIROOT/usr/local/bin/$tool"

    permission="file_permissions[\"/usr/local/bin/$tool\"]=\"0:0:755\""

    grep -Fxq "$permission" \
        iso/ghostos/profiledef.sh ||
        printf '%s\n' "$permission" \
        >> iso/ghostos/profiledef.sh

done

# 11. DOCUMENT RECOVERY

cat > docs/DESKTOP-RECOVERY.md <<'EOF'
# GhostOS Desktop Recovery

GhostOS Alpha starts with Waybar safe mode enabled.

## Enable experimental GhostShell

Run:

    ghost-shell normal

Log out and log back in.

## Restore Waybar safe mode

Run:

    ghost-shell safe

Log out and log back in.

## Start emergency Waybar

    ghost-shell fallback

## Reload Hyprland

    hyprctl reload

## Desktop diagnostics

    ghost-health

## Desktop logs

    ghost-shell logs

## Emergency terminal

Press Super + Shift + T.

If the graphical session is unavailable,
switch to a virtual console using Ctrl + Alt + F3
and authenticate using your configured credentials.
EOF

# 12. STATIC VALIDATION

echo "[+] Validating desktop scripts"

for tool in ghost-shell ghost-theme ghost-health; do
    bash -n "tools/$tool"
done

if command -v luac >/dev/null; then

    while IFS= read -r -d '' file; do
        luac -p "$file"
        echo "[OK] Lua: $file"
    done < <(find config/hypr -name '*.lua' -print0)

fi

python -m json.tool \
    config/ghostos/themes.json >/dev/null

# Optional QML static checks.
# Missing Quickshell imports may require runtime testing.

if command -v qmllint >/dev/null; then
    qmllint config/quickshell/ghostos/shell.qml ||
        echo "[WARN] QML validation requires review"
fi

# 13. PREPARE ISO

./scripts/prepare-iso.sh

echo ""
echo "=================================="
echo " Desktop stabilization complete"
echo "=================================="

echo "Backup: $BACKUP"
echo "Default desktop mode: Safe"
echo "Experimental GhostShell: Available"
echo "Themes: Preserved"

git status --short

