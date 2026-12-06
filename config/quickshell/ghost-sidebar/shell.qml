import QtQuick
import QtQuick.Controls
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

ShellRoot {
    id: root
    readonly property string config: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/ghostos/"
    property var profile: ({label:"THE HAUNT", layout:"gothic", accent:"#C4B6C2", foreground:"#E8E1DA", background:"#080609", radius:3, font:"DejaVu Serif"})
    property bool enabled: true
    property bool pinned: false
    property bool revealed: false
    property bool lightweight: true
    readonly property var actions: [
        {icon:"󰆍",title:"Terminal",cmd:["kitty"]},
        {icon:"󰉋",title:"Files",cmd:["dolphin"]},
        {icon:"󰈹",title:"Browser",cmd:["firefox"]},
        {icon:"󰀻",title:"Applications",cmd:["ghost-command"]},
        {icon:"󰔎",title:"Themes",cmd:["ghost-theme","menu"]},
        {icon:"󰸉",title:"Wallpapers",cmd:["ghost-wallpaper","menu"]},
        {icon:"󰒓",title:"Settings",cmd:["ghost-control"]}
    ]
    FileView {
        path: root.config + "active-appearance.json"
        watchChanges: true
        preload: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: { try { root.profile = JSON.parse(text()) } catch(e) { console.warn("Appearance:", e) } }
    }
    FileView {
        path: root.config + "performance-effective"
        watchChanges: true
        preload: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: root.lightweight = text().trim() === "lightweight"
    }
    Timer { id: closeTimer; interval: 250; onTriggered: if (!root.pinned && !railHover.hovered) root.revealed = false }
    IpcHandler {
        target: "sidebar"
        function state(): string { return JSON.stringify({enabled: root.enabled, revealed: root.revealed, theme: root.profile.label, layout:root.profile.layout}) }
        function reveal(): string { root.pinned=true;root.revealed=true;return "ok" }
        function hide(): string { root.pinned=false;root.revealed=false;return "ok" }
        function enable(): string { root.enabled=true;return "ok" }
        function disable(): string { root.enabled=false;root.pinned=false;root.revealed=false;return "ok" }
    }
    PanelWindow {
        id: rail
        screen: Quickshell.screens[0] || null
        visible: root.enabled
        anchors { left: true; top: true }
        margins.top: Math.max(90, ((screen ? screen.height : 768)-rail.implicitHeight)/2)
        implicitWidth: 76
        implicitHeight: 352
        exclusiveZone: 0
        focusable: false
        color: "transparent"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.namespace: "ghost-sidebar"
        mask: Region { item: dock }
        Item {
            id: dock
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            width: root.revealed ? 72 : 7
            height: 344
            Behavior on width { NumberAnimation { duration: root.lightweight ? 0 : 150; easing.type: Easing.OutCubic } }
            Behavior on height { NumberAnimation { duration: root.lightweight ? 0 : 150; easing.type: Easing.OutCubic } }
            HoverHandler {
                id: railHover
                onHoveredChanged: {
                    if (hovered) { closeTimer.stop(); root.revealed=true }
                    else if (!root.pinned) closeTimer.restart()
                }
            }
            Rectangle {
                anchors.fill: parent
                color: root.revealed ? Qt.rgba(0.035,0.025,0.05,0.94) : "transparent"
                border.color: root.profile.accent
                border.width: root.revealed && !root.profile.referenceArt ? 1 : 0
                radius: root.profile.radius
                Rectangle { width: 3; height: root.revealed ? parent.height * 0.52 : 64; anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter; color: root.profile.accent; opacity: root.revealed ? 0.8 : 0.46 }
            }
            Image {
                anchors.fill: parent
                visible: root.revealed && !!root.profile.referenceArt
                source: visible ? Quickshell.shellDir+"/../../waybar/reference-art/"+root.profile.key+"-sidebar.png" : ""
                fillMode: Image.Stretch
                smooth: true
            }
            Column {
                anchors.centerIn: parent
                spacing: 5
                visible: root.revealed
                Repeater {
                    model: root.actions
                    delegate: Rectangle {
                        required property var modelData
                        width: 52; height: 41
                        color: mouse.containsMouse ? Qt.rgba(1,1,1,0.10) : "transparent"
                        radius: root.profile.radius
                        border.width: mouse.containsMouse || root.profile.layout === "gothic" || root.profile.layout === "field" ? 1 : 0
                        border.color: root.profile.accent
                        Text { anchors.centerIn: parent; text: modelData.icon; font.family: "JetBrainsMono Nerd Font"; font.pixelSize: 23; color: root.profile.foreground }
                        MouseArea {
                            id: mouse; anchors.fill: parent; hoverEnabled: true
                            onClicked: { root.pinned=false; root.revealed=false; Quickshell.execDetached(modelData.cmd) }
                        }
                        ToolTip.visible: mouse.containsMouse
                        ToolTip.delay: 450
                        ToolTip.text: modelData.title
                    }
                }
            }
        }
    }
}
