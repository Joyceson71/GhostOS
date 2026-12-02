#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "======================================"
echo " GhostOS v0.3.0 Spectre Desktop"
echo " Unified Desktop Upgrade"
echo "======================================"

test -f iso/ghostos/profiledef.sh
test -f config/hypr/hyprland.lua

BACKUP="/tmp/ghostos-spectre-$(date +%s)"
mkdir -p "$BACKUP"
cp -a config "$BACKUP/"
cp -a tools "$BACKUP/"
cp -a packages "$BACKUP/"

echo "[+] Backup: $BACKUP"

mkdir -p config/hypr/modules
mkdir -p config/ghostos
mkdir -p config/quickshell/ghostos
mkdir -p branding/themes
mkdir -p tools

# =====================================
# 1. DESKTOP DEPENDENCIES
# =====================================

echo "[+] Checking desktop dependencies"

for pkg in quickshell qt6-declarative \
    cliphist wl-clipboard grim slurp \
    brightnessctl playerctl pavucontrol \
    libnotify rofi waybar kitty dolphin \
    firefox dunst hyprpaper pipewire \
    wireplumber jq python; do

    if ! pacman -Si "$pkg" >/dev/null 2>&1; then
        echo "[ERROR] Missing package: $pkg"
        exit 1
    fi

    grep -Fxq "$pkg" packages/desktop.txt ||
        echo "$pkg" >> packages/desktop.txt
done

# =====================================
# 2. GHOSTMOTION
# =====================================

echo "[+] Creating GhostMotion"

cat > config/hypr/modules/motion.lua <<'EOF'
hl.config({
    animations = {
        enabled = true,
    },
})

hl.curve("ghostSmooth", {
    type = "bezier",
    points = {{0.16, 1.0}, {0.30, 1.0}}
})

hl.curve("ghostWorkspace", {
    type = "bezier",
    points = {{0.65, 0.05}, {0.36, 1.0}}
})

hl.animation({
    leaf = "windowsIn",
    enabled = true,
    speed = 4,
    bezier = "ghostSmooth",
    style = "popin 85%"
})

hl.animation({
    leaf = "windowsOut",
    enabled = true,
    speed = 3,
    bezier = "ghostSmooth",
    style = "popin 85%"
})

hl.animation({
    leaf = "windowsMove",
    enabled = true,
    speed = 4,
    bezier = "ghostSmooth"
})

hl.animation({
    leaf = "workspaces",
    enabled = true,
    speed = 5,
    bezier = "ghostWorkspace",
    style = "slidefade"
})

hl.animation({
    leaf = "fade",
    enabled = true,
    speed = 3,
    bezier = "ghostSmooth"
})

hl.animation({
    leaf = "border",
    enabled = true,
    speed = 5,
    bezier = "ghostSmooth"
})
EOF

# =====================================
# 3. GHOSTTHEME
# =====================================

echo "[+] Creating theme engine"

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
    }
}
EOF

echo phantom > config/ghostos/active-theme

cat > tools/ghost-theme <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

DIR="${XDG_CONFIG_HOME:-$HOME/.config}/ghostos"
FILE="$DIR/themes.json"

case "${1:-menu}" in
    list)
        jq -r 'keys[]' "$FILE"
        exit
        ;;
    menu)
        theme=$(jq -r 'keys[]' "$FILE" |
            rofi -dmenu -i -p "GhostOS Theme") || exit 0
        ;;
    *)
        theme="$1"
        ;;
esac

[[ -n "$theme" ]] || exit 0

jq -e --arg t "$theme" \
    'has($t)' "$FILE" >/dev/null

printf '%s\n' "$theme" > "$DIR/active-theme"

notify-send "GhostTheme" \
    "Activated $theme"
EOF

chmod +x tools/ghost-theme

# =====================================
# 4. GHOSTSHELL
# =====================================

echo "[+] Creating GhostShell"

cat > config/quickshell/ghostos/shell.qml <<'EOF'
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io

ShellRoot {
    id: shell

    property bool centerOpen: false
    property color background: "#09090B"
    property color surface: "#18181B"
    property color accent: "#A78BFA"
    property color foreground: "#F4F4F5"

    SystemClock {
        id: clock
        precision: SystemClock.Seconds
    }

    function launch(args) {
        Quickshell.execDetached(args)
    }

    Process {
        id: themeReader

        command: [
            "bash", "-c",
            "d=${XDG_CONFIG_HOME:-$HOME/.config}/ghostos; " +
            "t=$(cat \"$d/active-theme\" 2>/dev/null || echo phantom); " +
            "jq -c --arg t \"$t\" '.[$t]' \"$d/themes.json\""
        ]

        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    let t = JSON.parse(text)
                    shell.background = t.background
                    shell.surface = t.surface
                    shell.accent = t.accent
                    shell.foreground = t.foreground
                } catch (e) {
                    console.warn("GhostTheme:", e)
                }
            }
        }
    }

    Timer {
        interval: 2000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: {
            if (!themeReader.running)
                themeReader.running = true
        }
    }

    component GhostButton: Rectangle {
        id: button

        property string label: ""
        signal clicked()

        implicitWidth: 100
        implicitHeight: 36
        radius: 10

        color: mouse.containsMouse
            ? shell.accent : shell.surface

        scale: mouse.pressed ? 0.93 : 1.0

        Behavior on color {
            ColorAnimation { duration: 180 }
        }

        Behavior on scale {
            NumberAnimation {
                duration: 150
                easing.type: Easing.OutCubic
            }
        }

        Text {
            anchors.centerIn: parent
            text: button.label
            color: mouse.containsMouse
                ? shell.background : shell.foreground
            font.pixelSize: 13
        }

        MouseArea {
            id: mouse
            anchors.fill: parent
            hoverEnabled: true
            onClicked: button.clicked()
        }
    }

    // GHOSTSHELL TOP BAR

    PanelWindow {
        anchors {
            top: true
            left: true
            right: true
        }

        margins {
            top: 8
            left: 12
            right: 12
        }

        implicitHeight: 48
        color: "transparent"

        Rectangle {
            anchors.fill: parent
            radius: 14
            color: shell.background
            border.color: shell.accent

            RowLayout {
                anchors.fill: parent
                anchors.margins: 6
                spacing: 10

                GhostButton {
                    label: "GHOSTOS"
                    onClicked: shell.launch(
                        ["rofi", "-show", "drun"]
                    )
                }

                Item { Layout.fillWidth: true }

                Text {
                    text: Qt.formatDateTime(
                        clock.date,
                        "ddd dd MMM | HH:mm:ss"
                    )
                    color: shell.foreground
                    font.pixelSize: 14
                }

                Item { Layout.fillWidth: true }

                GhostButton {
                    label: "Themes"
                    onClicked: shell.launch(
                        ["ghost-theme", "menu"]
                    )
                }

                GhostButton {
                    label: "Settings"
                    onClicked: shell.centerOpen =
                        !shell.centerOpen
                }

                GhostButton {
                    label: "Power"
                    onClicked: shell.launch(
                        ["ghost-power"]
                    )
                }
            }
        }
    }

    // GHOSTDOCK

    PanelWindow {
        anchors {
            bottom: true
        }

        margins.bottom: 14
        implicitWidth: 500
        implicitHeight: 65
        color: "transparent"

        Rectangle {
            anchors.fill: parent
            radius: 20
            color: shell.background
            border.color: shell.accent

            Row {
                anchors.centerIn: parent
                spacing: 12

                Repeater {
                    model: [
                        { title: "Terminal", cmd: "kitty" },
                        { title: "Browser", cmd: "firefox" },
                        { title: "Files", cmd: "dolphin" },
                        { title: "Apps", cmd: "rofi -show drun" },
                        { title: "Theme", cmd: "ghost-theme menu" }
                    ]

                    Rectangle {
                        required property var modelData

                        width: 85
                        height: 44
                        radius: 12

                        color: hover.containsMouse
                            ? shell.accent : shell.surface

                        scale: hover.containsMouse ? 1.1 : 1.0

                        Behavior on scale {
                            NumberAnimation {
                                duration: 180
                                easing.type: Easing.OutCubic
                            }
                        }

                        Behavior on color {
                            ColorAnimation { duration: 180 }
                        }

                        Text {
                            anchors.centerIn: parent
                            text: modelData.title
                            font.pixelSize: 12
                            color: hover.containsMouse
                                ? shell.background
                                : shell.foreground
                        }

                        MouseArea {
                            id: hover
                            anchors.fill: parent
                            hoverEnabled: true

                            onClicked: shell.launch(
                                ["bash", "-c", modelData.cmd]
                            )
                        }
                    }
                }
            }
        }
    }

    // GHOSTCENTER

    PanelWindow {
        visible: shell.centerOpen

        anchors {
            top: true
            right: true
        }

        margins {
            top: 65
            right: 12
        }

        implicitWidth: 330
        implicitHeight: 400
        exclusiveZone: 0
        color: "transparent"

        Rectangle {
            anchors.fill: parent
            radius: 20
            color: shell.background
            border.color: shell.accent

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 20
                spacing: 12

                Text {
                    text: "GhostCenter"
                    font.pixelSize: 24
                    font.bold: true
                    color: shell.accent
                }

                GhostButton {
                    Layout.fillWidth: true
                    label: "Network"
                    onClicked: shell.launch(
                        ["kitty", "nmtui"]
                    )
                }

                GhostButton {
                    Layout.fillWidth: true
                    label: "Audio Settings"
                    onClicked: shell.launch(
                        ["pavucontrol"]
                    )
                }

                Text {
                    text: "Set volume"
                    color: shell.foreground
                }

                Slider {
                    Layout.fillWidth: true
                    from: 0
                    to: 100
                    value: 50

                    onMoved: shell.launch([
                        "wpctl", "set-volume",
                        "@DEFAULT_AUDIO_SINK@",
                        Math.round(value) + "%"
                    ])
                }

                Text {
                    text: "Set brightness"
                    color: shell.foreground
                }

                Slider {
                    Layout.fillWidth: true
                    from: 5
                    to: 100
                    value: 70

                    onMoved: shell.launch([
                        "brightnessctl", "set",
                        Math.round(value) + "%"
                    ])
                }

                GhostButton {
                    Layout.fillWidth: true
                    label: "Change Theme"
                    onClicked: shell.launch(
                        ["ghost-theme", "menu"]
                    )
                }

                GhostButton {
                    Layout.fillWidth: true
                    label: "Close"
                    onClicked: shell.centerOpen = false
                }
            }
        }
    }
}
EOF

# =====================================
# 5. SHELL LAUNCHER AND FALLBACK
# =====================================

echo "[+] Creating shell launcher"

cat > tools/ghost-shell <<'EOF'
#!/usr/bin/env bash

CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/quickshell/ghostos/shell.qml"

case "${1:-start}" in
    start)
        if command -v qs >/dev/null 2>&1; then
            qs -p "$CONFIG"
        elif command -v quickshell >/dev/null 2>&1; then
            quickshell -p "$CONFIG"
        fi

        # Recovery bar if GhostShell exits.
        exec waybar
        ;;

    fallback)
        exec waybar
        ;;

    *)
        echo "Usage: ghost-shell start|fallback"
        exit 1
        ;;
esac
EOF

chmod +x tools/ghost-shell

# =====================================
# 6. HYPRLAND INTEGRATION
# =====================================

echo "[+] Integrating desktop components"

python - <<'PY'
from pathlib import Path

p = Path("config/hypr/hyprland.lua")
s = p.read_text()

if 'modules/motion.lua' not in s:
    s += '''

-- GhostMotion
dofile(os.getenv("HOME") ..
    "/.config/hypr/modules/motion.lua")
'''

if 'hl.exec_cmd("waybar")' in s:
    s = s.replace(
        'hl.exec_cmd("waybar")',
        'hl.exec_cmd("ghost-shell start")'
    )

marker = "-- Spectre integration"

if marker not in s:
    s += '''

-- Spectre integration
hl.bind("SUPER + T",
    hl.dsp.exec_cmd("ghost-theme menu"))

hl.bind("SUPER + SHIFT + B",
    hl.dsp.exec_cmd("ghost-shell fallback"))
'''

p.write_text(s)
PY

# =====================================
# 7. ISO DEPLOYMENT
# =====================================

echo "[+] Deploying GhostOS utilities"

AIROOT="iso/ghostos/airootfs"

for tool in ghost-theme ghost-shell; do
    install -Dm755 "tools/$tool" \
        "$AIROOT/usr/local/bin/$tool"

    permission="file_permissions[\"/usr/local/bin/$tool\"]=\"0:0:755\""

    grep -Fxq "$permission" \
        iso/ghostos/profiledef.sh ||
        printf '%s\n' "$permission" \
        >> iso/ghostos/profiledef.sh
done

# Preserve existing Plymouth and SDDM.
# All existing login and boot assets remain intact.

# =====================================
# 8. RELEASE METADATA
# =====================================

echo "[+] Updating Spectre release metadata"

sed -i \
    -e 's/^iso_version=.*/iso_version="0.3.0"/' \
    -e 's/^iso_label=.*/iso_label="GHOSTOS_030"/' \
    -e 's/^iso_application=.*/iso_application="GhostOS Spectre Live ISO"/' \
    iso/ghostos/profiledef.sh

cat > "$AIROOT/etc/ghostos-release" <<'EOF'
NAME="GhostOS"
PRETTY_NAME="GhostOS 0.3.0 Spectre"
ID=ghostos
ID_LIKE=arch
VERSION="0.3.0"
VERSION_ID="0.3.0"
VERSION_CODENAME=spectre
BUILD_ID=rolling
EOF

cat > "$AIROOT/etc/os-release" <<'EOF'
NAME="GhostOS"
PRETTY_NAME="GhostOS 0.3.0 Spectre"
ID=ghostos
ID_LIKE=arch
VERSION_ID="0.3.0"
VERSION_CODENAME=spectre
BUILD_ID=rolling
ANSI_COLOR="38;2;167;139;250"
EOF

cat > "$AIROOT/etc/motd" <<'EOF'

     G H O S T O S

     0.3.0 | SPECTRE

 Minimal. Powerful. Independent.

EOF

sed -i -E \
    -e 's/Version 0\.[0-9]+\.[0-9]+/Version 0.3.0/g' \
    -e 's/work-phantom[^"]*"/work-spectre-030"/g' \
    -e 's/Phantom Build System/Spectre Build System/g' \
    scripts/build-iso.sh

# =====================================
# 9. VALIDATION
# =====================================

echo "[+] Validating scripts and configuration"

bash -n tools/ghost-theme
bash -n tools/ghost-shell
bash -n scripts/build-iso.sh

if command -v luac >/dev/null 2>&1; then
    luac -p config/hypr/hyprland.lua
    luac -p config/hypr/modules/motion.lua
fi

python -m json.tool \
    config/ghostos/themes.json >/dev/null

./scripts/prepare-iso.sh

echo ""
echo "======================================"
echo " GhostOS Spectre source upgrade done"
echo "======================================"

echo "Backup: $BACKUP"
echo ""
echo "Empty configuration files:"
find config -type f -empty

echo ""
echo "Git changes:"
git status --short

echo ""
echo "Review and test before building."
