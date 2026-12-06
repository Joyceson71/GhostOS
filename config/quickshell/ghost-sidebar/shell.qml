import QtQuick
import QtQuick.Controls
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Services.Mpris

ShellRoot {
    id: root
    readonly property string config: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/ghostos/"
    property var profile: ({label:"THE HAUNT", layout:"gothic", accent:"#C4B6C2", foreground:"#E8E1DA", background:"#080609", radius:3, font:"DejaVu Serif"})
    property bool enabled: true
    property bool pinned: false
    property bool revealed: false
    property bool lightweight: true
    property int cpu: 0
    property int ram: 0
    property var history: []
    property real priorTotal: -1
    property real priorIdle: -1
    property var player: Mpris.players.values.find(p => p.isPlaying) || Mpris.players.values.find(p => p.trackTitle) || null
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
    // The dashboard belongs to the desktop layer, not the foreground application.
    PanelWindow {
        id: dashboard
        screen: Quickshell.screens[0] || null
        anchors { right: true; top: true }
        margins.right: 23
        margins.top: 124
        implicitWidth: root.profile.layout === "minimal" ? 160 : 194
        implicitHeight: root.profile.layout === "minimal" ? 72 : (root.profile.layout === "instrument" ? 198 : 174)
        exclusiveZone: 0
        focusable: false
        visible: root.enabled && root.profile.layout !== "ritual"
        color: "transparent"
        WlrLayershell.layer: WlrLayer.Bottom
        WlrLayershell.namespace: "ghost-dashboard"
        // The card is below normal application windows. Only the media controls accept input.
        mask: Region { item: root.profile.layout === "gothic" ? mediaControls : null }
        Rectangle {
            id: card
            anchors.fill: parent
            color: root.profile.layout === "minimal" ? "transparent" : Qt.rgba(0.025,0.018,0.035,0.84)
            border.width: root.profile.layout === "minimal" || root.profile.referenceArt ? 0 : 1
            border.color: root.profile.accent
            radius: root.profile.radius
            Image {
                anchors.fill: parent
                visible: !!root.profile.referenceArt && root.profile.layout !== "minimal"
                source: visible ? Quickshell.shellDir+"/../../waybar/reference-art/"+root.profile.key+"-widget.png" : ""
                fillMode: Image.Stretch
                smooth: true
            }
            Column {
                anchors.fill: parent
                anchors.margins: 13
                spacing: 8
                Text {
                    width: parent.width
                    text: root.profile.layout === "minimal" ? "GhostOS" :
                          root.profile.layout === "gothic" ? "NOW PLAYING" :
                          root.profile.layout === "field" ? "SYSTEM" :
                          root.profile.layout === "astral" ? "CELESTIAL PHANTOM" : "SPECTRE CORE"
                    color: root.profile.foreground
                    font.family: root.profile.font
                    font.pixelSize: 13
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    elide: Text.ElideRight
                }
                Rectangle { width: parent.width; height: 1; color: root.profile.accent; opacity: 0.65 }
                Text {
                    visible: root.profile.layout === "gothic"
                    width: parent.width; height: 38
                    text: root.player && root.player.trackTitle ? root.player.trackTitle : "No media playing"
                    color: root.profile.foreground
                    font.family: root.profile.font
                    font.pixelSize: 14
                    wrapMode: Text.Wrap
                    horizontalAlignment: Text.AlignHCenter
                    elide: Text.ElideRight
                }
                Row {
                    id: mediaControls
                    visible: root.profile.layout === "gothic"
                    anchors.horizontalCenter: parent.horizontalCenter
                    spacing: 12
                    Repeater {
                        model: ["󰒮", root.player && root.player.isPlaying ? "󰏤" : "󰐊", "󰒭"]
                        delegate: Text {
                            required property string modelData
                            required property int index
                            width: 35; height: 35
                            text: modelData
                            font.family: "JetBrainsMono Nerd Font"; font.pixelSize: 23
                            color: root.profile.accent
                            opacity: root.player ? 1 : 0.4
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                            MouseArea {
                                anchors.fill: parent
                                enabled: !!root.player
                                onClicked: {
                                    if(index===0 && root.player.canGoPrevious)root.player.previous()
                                    else if(index===1 && root.player.canTogglePlaying)root.player.togglePlaying()
                                    else if(index===2 && root.player.canGoNext)root.player.next()
                                }
                            }
                        }
                    }
                }
                Row {
                    visible: root.profile.layout === "instrument"
                    anchors.horizontalCenter: parent.horizontalCenter
                    spacing: 12
                    Repeater {
                        model: [{name:"CPU",amount:root.cpu},{name:"RAM",amount:root.ram}]
                        delegate: Item {
                            required property var modelData
                            width: 72; height: 72
                            Rectangle { anchors.fill:parent;radius:36;color:"transparent";border.width:1;border.color:Qt.rgba(1,1,1,0.18) }
                            Canvas {
                                id: gauge
                                anchors.fill: parent
                                property int amount: modelData.amount
                                property color accent: root.profile.accent
                                onAmountChanged: requestPaint()
                                onAccentChanged: requestPaint()
                                onPaint: {
                                    let ctx=getContext("2d");ctx.reset()
                                    ctx.strokeStyle=accent;ctx.lineWidth=3
                                    ctx.beginPath();ctx.arc(width/2,height/2,width/2-3,-Math.PI/2,-Math.PI/2+Math.PI*2*amount/100,false);ctx.stroke()
                                }
                            }
                            Column {
                                anchors.centerIn: parent;spacing:2
                                Text { anchors.horizontalCenter:parent.horizontalCenter;text:modelData.name;color:root.profile.foreground;font.pixelSize:10 }
                                Text { anchors.horizontalCenter:parent.horizontalCenter;text:modelData.amount+"%";color:root.profile.accent;font.pixelSize:17;font.bold:true }
                            }
                        }
                    }
                }
                Image {
                    visible:root.profile.layout==="field"
                    anchors.horizontalCenter:parent.horizontalCenter
                    width:54;height:54
                    source:Quickshell.shellDir+"/../../waybar/identities/corpsefield.png"
                    fillMode:Image.PreserveAspectFit
                }
                Text {
                    visible: root.profile.layout === "astral"
                    width:parent.width
                    text:"☾   ◐   ○   ◑   ☽"
                    horizontalAlignment:Text.AlignHCenter
                    font.pixelSize:19;color:root.profile.accent
                }
                Text {
                    visible:root.profile.layout==="field" || root.profile.layout==="astral"
                    width:parent.width
                    text:"CPU "+root.cpu+"%   RAM "+root.ram+"%"
                    horizontalAlignment:Text.AlignHCenter
                    font.family:"JetBrainsMono Nerd Font";font.pixelSize:11;color:root.profile.foreground
                }
                Row {
                    visible:root.profile.layout==="instrument" || root.profile.layout==="field" || root.profile.layout==="astral"
                    width:parent.width;height:32;spacing:2
                    Repeater {
                        model:root.history
                        delegate:Rectangle {
                            required property int modelData
                            anchors.bottom:parent.bottom
                            width:Math.max(2,(parent.width-34)/18)
                            height:Math.max(2,Math.round(modelData*parent.height/100))
                            color:root.profile.accent;opacity:0.8
                        }
                    }
                }
                Text {
                    visible:root.profile.layout==="instrument" || root.profile.layout==="field" || root.profile.layout==="astral"
                    text:"CPU HISTORY";font.pixelSize:9;color:root.profile.accent
                }
            }
        }
    }
    Process {
        id: sample
        command: ["python3",Quickshell.shellDir+"/../ghostos/telemetry.py"]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const p=JSON.parse(text)
                    const delta=p.cpuTotal-root.priorTotal
                    if(root.priorTotal>=0 && delta>0)root.cpu=Math.max(0,Math.min(100,Math.round(100*(1-(p.cpuIdle-root.priorIdle)/delta))))
                    root.priorTotal=p.cpuTotal;root.priorIdle=p.cpuIdle;root.ram=p.ram
                    root.history=root.history.concat([root.cpu]).slice(-18)
                }catch(e){}
            }
        }
    }
    Timer { interval: 10000; repeat:true; running:root.enabled && ["instrument","field","astral"].includes(root.profile.layout); triggeredOnStart:true; onTriggered:if(!sample.running)sample.running=true }
}
