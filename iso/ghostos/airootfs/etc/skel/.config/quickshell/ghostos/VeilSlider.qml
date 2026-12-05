import QtQuick
import QtQuick.Controls

Slider {
        id: bar
        property color accentColor: "#bda0ff"
        property color mutedColor: "#a99bb9"
        property color inkColor: "#eee6fa"
        property color backgroundColor: "#100c19"
        implicitHeight: 28
        padding: 0
        background: Rectangle {
            x: bar.leftPadding
            y: bar.topPadding + bar.availableHeight/2-height/2
            width: bar.availableWidth
            height: 5; radius: 3; color: "#372c48"
            Rectangle { width: bar.visualPosition*parent.width; height: parent.height; radius: 3; color: bar.enabled ? bar.accentColor : bar.mutedColor }
        }
        handle: Rectangle {
            x: bar.leftPadding + bar.visualPosition*(bar.availableWidth-width)
            y: bar.topPadding + bar.availableHeight/2-height/2
            width: 15; height: 15; radius: 8
            color: bar.pressed ? bar.accentColor : bar.inkColor
            border.color: bar.backgroundColor; border.width: 2
        }
    }
