import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io

ShellRoot {
    id: shell

    property bool centerOpen: false
    property color background: "#0B1220"
    property color surface: "#172638"
    property color accent: "#66D9E8"
    property color foreground: "#F1F5F9"

    SystemClock {
        id: clock
        precision: SystemClock.Minutes
    }

    function launch(args) {
        Quickshell.execDetached(args)
    }

    Process {
        id: themeReader

        command: [
            "bash", "-c",
            "d=${XDG_CONFIG_HOME:-$HOME/.config}/ghostos; " +
            "t=$(cat \"$d/active-theme\" 2>/dev/null || echo obsidian); " +
            "if [ -s \"$d/wallpaper-palette.json\" ]; then cat \"$d/wallpaper-palette.json\"; else jq -c --arg t \"$t\" '.[$t]' \"$d/themes.json\"; fi"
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
        interval: 5000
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
                        "ddd dd MMM | HH:mm"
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
                    onClicked: shell.launch(["ghost-control"])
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
