#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

test -f iso/ghostos/profiledef.sh
test -f config/hypr/hyprland.lua

echo "================================"
echo " GhostTheme 2.0"
echo " GhostOS Spectre Theme Engine"
echo "================================"

BACKUP="/tmp/ghosttheme-$(date +%s)"
mkdir -p "$BACKUP"
cp -a config tools "$BACKUP/"

mkdir -p config/ghostos
mkdir -p config/hypr/modules
mkdir -p branding/wallpapers/themes
mkdir -p tools

# =================================
# THEME DATABASE
# =================================

cat > config/ghostos/themes.json <<'EOF'
{
    "phantom": {
        "background": "#09090B",
        "surface": "#18181B",
        "accent": "#A78BFA",
        "foreground": "#F4F4F5"
    },
    "spectre": {
        "background": "#080810",
        "surface": "#111118",
        "accent": "#22D3EE",
        "foreground": "#F4F4F5"
    },
    "void": {
        "background": "#000000",
        "surface": "#141414",
        "accent": "#FFFFFF",
        "foreground": "#FFFFFF"
    },
    "crimson": {
        "background": "#100608",
        "surface": "#200D13",
        "accent": "#F43F5E",
        "foreground": "#FFF1F2"
    },
    "emerald": {
        "background": "#06100B",
        "surface": "#102019",
        "accent": "#34D399",
        "foreground": "#ECFDF5"
    },
    "eclipse": {
        "background": "#100B20",
        "surface": "#211632",
        "accent": "#C084FC",
        "foreground": "#F3E8FF"
    },
    "obsidian": {
        "background": "#141414",
        "surface": "#242424",
        "accent": "#D4AF37",
        "foreground": "#FFF8DC"
    },
    "frost": {
        "background": "#101C2C",
        "surface": "#243447",
        "accent": "#88C0D0",
        "foreground": "#ECEFF4"
    },
    "sakura": {
        "background": "#20131D",
        "surface": "#352030",
        "accent": "#F5A9C9",
        "foreground": "#FFF0F6"
    },
    "solar": {
        "background": "#21180F",
        "surface": "#352716",
        "accent": "#FBBF24",
        "foreground": "#FFF7ED"
    },
    "ocean": {
        "background": "#071A26",
        "surface": "#102C3D",
        "accent": "#38BDF8",
        "foreground": "#E0F2FE"
    },
    "bloodmoon": {
        "background": "#170509",
        "surface": "#2C0A12",
        "accent": "#DC2626",
        "foreground": "#FFE4E6"
    },
    "neon": {
        "background": "#100C24",
        "surface": "#22163D",
        "accent": "#FF00CC",
        "foreground": "#F8E8FF"
    },
    "aurora": {
        "background": "#0B1820",
        "surface": "#16303B",
        "accent": "#5EEAD4",
        "foreground": "#ECFEFF"
    },
    "porcelain": {
        "background": "#F5F5F4",
        "surface": "#E7E5E4",
        "accent": "#6366F1",
        "foreground": "#18181B"
    },
    "terminal": {
        "background": "#080D08",
        "surface": "#122012",
        "accent": "#39FF14",
        "foreground": "#D7FFD0"
    }
}
EOF

echo "[OK] 16 themes created"

# =================================
# WALLPAPER GENERATOR
# =================================

cat > scripts/generate-theme-wallpapers.py <<'EOF'
import json
from pathlib import Path
from PIL import Image, ImageDraw

themes = json.loads(
    Path("config/ghostos/themes.json").read_text()
)

output = Path("branding/wallpapers/themes")
output.mkdir(parents=True, exist_ok=True)

def rgb(value):
    return tuple(bytes.fromhex(value.lstrip("#")))

width, height = 1920, 1080

for name, theme in themes.items():
    bg = rgb(theme["background"])
    surface = rgb(theme["surface"])
    accent = rgb(theme["accent"])

    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)

    for y in range(height):
        t = y / (height - 1)
        color = tuple(
            int(bg[i] * (1 - t) + surface[i] * t)
            for i in range(3)
        )
        draw.line((0, y, width, y), fill=color)

    cx, cy = width // 2, height // 2

    for radius in (220, 180, 140):
        draw.polygon(
            [
                (cx, cy - radius),
                (cx + radius, cy),
                (cx, cy + radius),
                (cx - radius, cy)
            ],
            outline=accent,
            width=2
        )

    img.save(output / f"{name}.png")
    print(f"[OK] Wallpaper: {name}")
EOF

python scripts/generate-theme-wallpapers.py

# =================================
# THEME SWITCHING ENGINE
# =================================

cat > tools/ghost-theme <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

if [[ ! -f /etc/ghostos-release ]] &&
   [[ "${1:-}" != "--prepare" ]]; then
    echo "Run this utility inside GhostOS."
    exit 1
fi

if [[ "${1:-}" == "--prepare" ]]; then
    CONFIG="${2:?Missing configuration directory}"
    shift 2
    PREPARE=1
else
    CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}"
    PREPARE=0
fi

DIR="$CONFIG/ghostos"
FILE="$DIR/themes.json"
ACTIVE="$DIR/active-theme"

mkdir -p "$DIR"

test -f "$FILE"

current=$(cat "$ACTIVE" 2>/dev/null || echo phantom)

mapfile -t themes < <(jq -r 'keys[]' "$FILE")

case "${1:-menu}" in
    list)
        printf '%s\n' "${themes[@]}"
        exit 0
        ;;

    current)
        echo "$current"
        exit 0
        ;;

    menu)
        theme=$(
            printf '%s\n' "${themes[@]}" |
            rofi -dmenu -i -p "GhostTheme"
        ) || exit 0
        ;;

    next|prev)
        index=0

        for i in "${!themes[@]}"; do
            if [[ "${themes[$i]}" == "$current" ]]; then
                index=$i
                break
            fi
        done

        count=${#themes[@]}

        if [[ "$1" == "next" ]]; then
            index=$(( (index + 1) % count ))
        else
            index=$(( (index + count - 1) % count ))
        fi

        theme="${themes[$index]}"
        ;;

    random)
        theme=$(printf '%s\n' "${themes[@]}" | shuf -n 1)
        ;;

    reset)
        theme="phantom"
        ;;

    *)
        theme="$1"
        ;;
esac

[[ -n "$theme" ]] || exit 0

if ! jq -e --arg t "$theme" 'has($t)' "$FILE" >/dev/null; then
    echo "Unknown theme: $theme"
    exit 1
fi

BG=$(jq -r --arg t "$theme" '.[$t].background' "$FILE")
SURFACE=$(jq -r --arg t "$theme" '.[$t].surface' "$FILE")
ACCENT=$(jq -r --arg t "$theme" '.[$t].accent' "$FILE")
FG=$(jq -r --arg t "$theme" '.[$t].foreground' "$FILE")

mkdir -p "$CONFIG"/{kitty,rofi,waybar,dunst,hypr/modules}

# KITTY

cat > "$CONFIG/kitty/ghost-theme.conf" <<KITTY
background $BG
foreground $FG
cursor $ACCENT
selection_background $ACCENT
selection_foreground $BG
KITTY

touch "$CONFIG/kitty/kitty.conf"

grep -Fxq 'include ghost-theme.conf' \
    "$CONFIG/kitty/kitty.conf" ||
    echo 'include ghost-theme.conf' \
    >> "$CONFIG/kitty/kitty.conf"

# ROFI

cat > "$CONFIG/rofi/ghost-theme.rasi" <<ROFI
* {
    background-color: $BG;
    text-color: $FG;
}

window {
    border-color: $ACCENT;
}

inputbar {
    background-color: $SURFACE;
}

element selected {
    background-color: $ACCENT;
    text-color: $BG;
}
ROFI

touch "$CONFIG/rofi/config.rasi"

grep -Fxq '@import "ghost-theme.rasi"' \
    "$CONFIG/rofi/config.rasi" ||
    echo '@import "ghost-theme.rasi"' \
    >> "$CONFIG/rofi/config.rasi"

# WAYBAR

cat > "$CONFIG/waybar/ghost-theme.css" <<CSS
window#waybar {
    color: $FG;
}

.modules-left,
.modules-center,
.modules-right {
    background: $BG;
    border-color: $SURFACE;
}

#clock,
#custom-ghost {
    color: $ACCENT;
}

#workspaces button {
    color: $FG;
}

#workspaces button.active {
    background: $ACCENT;
    color: $BG;
}

tooltip {
    background: $SURFACE;
    color: $FG;
    border-color: $ACCENT;
}
CSS

# GTK CSS imports must precede style rules.

python - "$CONFIG/waybar/style.css" <<'PY'
from pathlib import Path
import sys

p = Path(sys.argv[1])
s = p.read_text() if p.exists() else ""

line = '@import "ghost-theme.css";'

s = s.replace(line, "").strip()

p.write_text(s + "\n")
PY

# Append generated rules so they override the base styles.

python - "$CONFIG/waybar" <<'PY'
from pathlib import Path
import sys

d = Path(sys.argv[1])
p = d / "style.css"
s = p.read_text()

marker = "/* BEGIN GHOSTTHEME */"
s = s.split(marker)[0].rstrip()

p.write_text(
    s + "\n\n" + marker + "\n" +
    (d / "ghost-theme.css").read_text() +
    "\n/* END GHOSTTHEME */\n"
)
PY

# DUNST

cat > "$CONFIG/dunst/dunstrc" <<DUNST
[global]
    width = 340
    origin = top-right
    offset = (16, 60)
    padding = 14
    horizontal_padding = 16
    corner_radius = 12
    frame_width = 2
    frame_color = "$ACCENT"
    font = JetBrainsMono Nerd Font 11

[urgency_low]
    background = "$SURFACE"
    foreground = "$FG"
    timeout = 3

[urgency_normal]
    background = "$SURFACE"
    foreground = "$FG"
    timeout = 5

[urgency_critical]
    background = "$SURFACE"
    foreground = "$FG"
    frame_color = "#EF4444"
    timeout = 0
DUNST

# HYPRLAND

cat > "$CONFIG/hypr/modules/theme.lua" <<LUA
hl.config({
    general = {
        col = {
            active_border = "rgba(${ACCENT#\#}ff)",
            inactive_border = "rgba(${SURFACE#\#}ff)",
        },
    },
})
LUA

# WALLPAPER

WALL="/usr/share/backgrounds/ghostos/themes/$theme.png"

cat > "$CONFIG/hypr/hyprpaper.conf" <<PAPER
wallpaper {
    monitor =
    path = $WALL
    fit_mode = cover
}

splash = false
PAPER

printf '%s\n' "$theme" > "$ACTIVE"

if [[ "$PREPARE" == 1 ]]; then
    echo "[OK] Default theme prepared: $theme"
    exit 0
fi

# REFRESH RUNNING DESKTOP

hyprctl reload >/dev/null 2>&1 || true

pkill -USR1 -x -u "$(id -u)" kitty || true
pkill -USR2 -x -u "$(id -u)" waybar || true

if pgrep -x -u "$(id -u)" dunst >/dev/null; then
    pkill -x -u "$(id -u)" dunst || true
    nohup dunst >/dev/null 2>&1 </dev/null &
fi

if [[ -f "$WALL" ]]; then
    hyprctl hyprpaper wallpaper ",$WALL,cover" \
        >/dev/null 2>&1 || {
        pkill -x -u "$(id -u)" hyprpaper || true
        nohup hyprpaper >/dev/null 2>&1 </dev/null &
    }
fi

notify-send "GhostTheme" "Activated: $theme" || true

echo "[OK] Active theme: $theme"
EOF

chmod +x tools/ghost-theme

# =================================
# HYPRLAND SHORTCUTS
# =================================

python - <<'PY'
from pathlib import Path

p = Path("config/hypr/hyprland.lua")
s = p.read_text()

marker = "-- BEGIN GHOSTTHEME 2"

if marker not in s:
    s += '''

-- BEGIN GHOSTTHEME 2

dofile((os.getenv("XDG_CONFIG_HOME") or
    (os.getenv("HOME") .. "/.config")) ..
    "/hypr/modules/theme.lua")

hl.bind("SUPER + ALT + RIGHT",
    hl.dsp.exec_cmd("ghost-theme next"))

hl.bind("SUPER + ALT + LEFT",
    hl.dsp.exec_cmd("ghost-theme prev"))

hl.bind("SUPER + ALT + R",
    hl.dsp.exec_cmd("ghost-theme random"))

hl.bind("SUPER + ALT + T",
    hl.dsp.exec_cmd("ghost-theme menu"))

-- END GHOSTTHEME 2

'''

p.write_text(s)
PY

# =================================
# INITIAL DEFAULT THEME
# =================================

./tools/ghost-theme --prepare "$ROOT/config" phantom

# =================================
# ISO INTEGRATION
# =================================

AIROOT="iso/ghostos/airootfs"

mkdir -p "$AIROOT/usr/share/backgrounds/ghostos/themes"

cp -a branding/wallpapers/themes/. \
    "$AIROOT/usr/share/backgrounds/ghostos/themes/"

install -Dm755 tools/ghost-theme \
    "$AIROOT/usr/local/bin/ghost-theme"

PERMISSION='file_permissions["/usr/local/bin/ghost-theme"]="0:0:755"'

grep -Fxq "$PERMISSION" iso/ghostos/profiledef.sh ||
    printf '%s\n' "$PERMISSION" \
    >> iso/ghostos/profiledef.sh

for pkg in python jq rofi libnotify hyprpaper; do
    grep -Fxq "$pkg" packages/desktop.txt ||
        echo "$pkg" >> packages/desktop.txt
done

# =================================
# VALIDATION
# =================================

bash -n tools/ghost-theme

python -m json.tool config/ghostos/themes.json >/dev/null

if command -v luac >/dev/null 2>&1; then
    luac -p config/hypr/modules/theme.lua
    luac -p config/hypr/hyprland.lua
fi

./scripts/prepare-iso.sh

echo ""
echo "================================"
echo " GhostTheme 2.0 installed"
echo "================================"

echo "Backup: $BACKUP"
echo "Themes available:"

jq -r 'keys[]' config/ghostos/themes.json

echo ""
echo "Generated wallpapers:"
ls branding/wallpapers/themes/

echo ""
git status --short

