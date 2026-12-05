import QtQuick
import QtQuick.Controls

Slider {
        id: bar
        property color accentColor: "#b5a5d8"
        property color mutedColor: "#a3a4b4"
        property color inkColor: "#e5e5ee"
        property color backgroundColor: "#0d0e13"
        implicitHeight: 28
        padding: 0
        background: Rectangle {
            x: bar.leftPadding
            y: bar.topPadding + bar.availableHeight/2-height/2
            width: bar.availableWidth
            height: 3; radius: 1; color: "#30303e"
            Rectangle { width: bar.visualPosition*parent.width; height: parent.height; radius: 3; color: bar.enabled ? bar.accentColor : bar.mutedColor }
        }
        handle: Rectangle {
            x: bar.leftPadding + bar.visualPosition*(bar.availableWidth-width)
            y: bar.topPadding + bar.availableHeight/2-height/2
            width: 10; height: 15; radius: 2
            color: bar.pressed ? bar.accentColor : bar.inkColor
            border.color: bar.backgroundColor; border.width: 2
        }
    }
