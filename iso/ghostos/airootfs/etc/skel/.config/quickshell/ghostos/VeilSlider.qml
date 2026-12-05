import QtQuick
import QtQuick.Controls

Slider {
        id: bar
        property color accentColor: "#b9a9d4"
        property color mutedColor: "#a7a6b5"
        property color inkColor: "#e8e8ef"
        property color backgroundColor: "#090a0f"
        implicitHeight: 28
        padding: 0
        background: Rectangle {
            x: bar.leftPadding
            y: bar.topPadding + bar.availableHeight/2-height/2
            width: bar.availableWidth
            height: 3; radius: 1; color: "#2b2935"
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
