import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io

PanelWindow {
    id: bar

    anchors {
        top: true
        left: true
        right: true
    }

    margins {
        top: 8
        left: 14
        right: 14
    }

    implicitHeight: 42
    color: "transparent"

    SystemClock {
        id: clock
        precision: SystemClock.Seconds
    }

    Rectangle {
        anchors.fill: parent
        radius: 14
        color: "#111118"
        border.color: "#30303d"
        border.width: 1

        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 16
            anchors.rightMargin: 16

            Text {
                text: "GHOST OS"
                color: "#a78bfa"
                font.pixelSize: 15
                font.bold: true

                MouseArea {
                    anchors.fill: parent
                    onClicked: launcher.running = true
                }
            }

            Item {
                Layout.fillWidth: true
            }

            Text {
                text: Qt.formatDateTime(
                    clock.date, "ddd, dd MMM | HH:mm:ss"
                )
                color: "#f4f4f5"
                font.pixelSize: 13
            }

            Item {
                Layout.fillWidth: true
            }

            Text {
                text: "SPECTRE"
                color: "#a78bfa"
                font.pixelSize: 12
            }

            Text {
                text: "⏻"
                color: "#f4f4f5"
                font.pixelSize: 20

                MouseArea {
                    anchors.fill: parent
                    onClicked: powerMenu.running = true
                }
            }
        }
    }

    Process {
        id: launcher
        command: ["rofi", "-show", "drun"]
    }

    Process {
        id: powerMenu
        command: ["ghost-power"]
    }
}
