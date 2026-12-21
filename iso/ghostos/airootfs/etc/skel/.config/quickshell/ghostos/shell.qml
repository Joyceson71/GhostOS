import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import Quickshell.Wayland
import Quickshell.Services.Mpris
import Quickshell.Services.Pipewire
import Quickshell.Services.UPower
import Quickshell.Services.SystemTray

ShellRoot {
    id: shell
    property string openPanel: ""
    property string hoverPanel: ""
    property bool previewPinned: false
    property bool keepAwake: false
    property bool dnd: false
    property bool brightnessDragging: false
    property bool tallSurface: false
    property bool voidActive: false
    property bool voidExplicit: false
    readonly property string motionConfig: (Quickshell.env("XDG_CONFIG_HOME") || (Quickshell.env("HOME") + "/.config")) + "/ghostos/"
    property string performanceMode: "balanced"
    property string performanceEffective: "balanced"
    property string motionPreference: "auto"
    readonly property bool lightweight: (performanceMode === "auto" ? performanceEffective : performanceMode) === "lightweight"
    readonly property bool motionEnabled: motionPreference === "on" || (motionPreference !== "off" && !lightweight)
    function motionDuration(ms) { return motionEnabled ? (lightweight ? Math.round(ms * 0.72) : ms) : 0 }
    FileView {
        path: shell.motionConfig + "performance-mode"
        watchChanges: true; preload: true; printErrors: false
        onFileChanged: reload()
        onLoaded: shell.performanceMode = text().trim()
        onLoadFailed: shell.performanceMode = "balanced"
    }
    FileView {
        path: shell.motionConfig + "performance-effective"
        watchChanges: true; preload: true; printErrors: false
        onFileChanged: reload()
        onLoaded: shell.performanceEffective = text().trim()
        onLoadFailed: shell.performanceEffective = "balanced"
    }
    FileView {
        path: shell.motionConfig + "phantom-motion"
        watchChanges: true; preload: true; printErrors: false
        onFileChanged: reload()
        onLoaded: shell.motionPreference = text().trim()
        onLoadFailed: shell.motionPreference = "auto"
    }
    property int trayMenus: 0
    property color accent: "#b9a9d4"
    Behavior on accent {
        ColorAnimation { duration: shell.motionDuration(440); easing.type: Easing.InOutCubic }
    }
    readonly property color bg: "#090a0f"
    readonly property color surface: "#171821"
    readonly property color ink: "#e8e8ef"
    readonly property color muted: "#a7a6b5"
    property var sink: Pipewire.defaultAudioSink
    property var player: {
        let players = Mpris.players.values.filter(p => p.canControl && (p.trackTitle || p.isPlaying))
        return players.find(p => p.isPlaying) || players[0] || null
    }
    property int cpuLoad: -1
    property int ramLoad: -1
    property int diskLoad: -1
    property int brightness: -1
    property real priorTotal: -1
    property real priorIdle: -1
    property var trace: []
    property var workspaceTrail: []
    property var spaces: Hyprland.workspaces.values.filter(w => w.id > 0).sort((a,b) => a.id-b.id)
    readonly property string actionsScript: Quickshell.shellDir + "/../../ghostos/desktop-actions.sh"
    property var actions: [
        {icon:"󰆍", tip:"Terminal", cmd:["kitty"]},
        {icon:"󰉋", tip:"Files", cmd:["dolphin"]},
        {icon:"󰈹", tip:"Browser", cmd:["firefox"]},
        {icon:"󰀻", tip:"GhostCommand", cmd:["ghost-command"]},
        {icon:"󰸉", tip:"Wallpaper library", shortName:"Wallpapers", cmd:["ghost-wallpaper","menu"]},
        {icon:"󰒓", tip:"Settings", cmd:["ghost-control"]},
        {icon:"󰄀", tip:"Area screenshot", shortName:"Copy region", cmd:["bash","-c","region=$(slurp) && grim -g \"$region\" - | wl-copy"]},
        {icon:"󰅌", tip:"Clipboard history", shortName:"Clipboard", cmd:["bash",shell.actionsScript,"clipboard"]},
        {icon:"󰖲", tip:"Find an open window", shortName:"Windows", cmd:["bash",shell.actionsScript,"windows"]},
        {icon:"󰄁", tip:"Save area screenshot", shortName:"Save region", cmd:["bash",shell.actionsScript,"capture-save"]}
    ]

    function launch(args) {
        closePanels()
        Quickshell.execDetached(args)
    }
    function enter(name) {
        if (previewPinned || voidActive) return
        hoverPanel = name
        leaveTimer.stop()
        revealTimer.restart()
    }
    function leave(name) {
        if (previewPinned) return
        if (hoverPanel === name) hoverPanel = ""
        revealTimer.stop()
        leaveTimer.restart()
    }
    function closePanels() {
        previewPinned = false
        previewTimer.stop()
        openPanel = ""
        hoverPanel = ""
        revealTimer.stop()
        leaveTimer.stop()
    }
    function toggle(name) {
        if (voidActive) return
        if (openPanel === name) closePanels()
        else {
            revealTimer.stop()
            leaveTimer.stop()
            openPanel = name
            previewPinned = false
        }
    }
    function pct(n) { return n < 0 ? "–" : Math.round(n) + "%" }
    function recordWorkspace() {
        let w = Hyprland.focusedWorkspace
        if (w && w.id > 0) {
            trace = [w.id].concat(trace.filter(n => n !== w.id)).slice(0, 5)
            if (workspaceTrail.length === 0 || workspaceTrail[0].id !== w.id)
                workspaceTrail = [{id: w.id, at: Date.now()}].concat(workspaceTrail).slice(0, 40)
        }
    }
    Component.onCompleted: recordWorkspace()
    Connections {
        target: Hyprland
        function onFocusedWorkspaceChanged() { shell.recordWorkspace() }
    }
    PwObjectTracker { objects: shell.sink ? [shell.sink] : [] }
    SystemClock { id: clock; precision: SystemClock.Minutes }
    Timer { id: revealTimer; interval: 160; onTriggered: if(shell.hoverPanel !== "") shell.openPanel = shell.hoverPanel }
    Timer { id: leaveTimer; interval: 280; onTriggered: if(shell.hoverPanel === "" && shell.trayMenus === 0) shell.openPanel = "" }
    Timer { id: previewTimer; interval: 20000; onTriggered: shell.closePanels() }
    IdleInhibitor { window: stage; enabled: shell.keepAwake && !shell.voidActive }
    onVoidActiveChanged: if (voidActive) closePanels()
    Process {
        command: ["ghost-void","state"]
        running: true
        stdout: StdioCollector {
            onStreamFinished: if (!shell.voidExplicit) shell.voidActive = text.trim() === "on"
        }
    }
    Process {
        id: dndReader
        command: ["dunstctl","is-paused"]
        stdout: StdioCollector { onStreamFinished: shell.dnd = text.trim() === "true" }
    }
    Process {
        id: dndToggle
        command: ["dunstctl","set-paused","toggle"]
        onExited: if (!dndReader.running) dndReader.running = true
    }
    Process {
        id: reader
        command: ["python3", Quickshell.shellDir + "/telemetry.py"]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const v = JSON.parse(text)
                    const delta = v.cpuTotal-shell.priorTotal
                    if (shell.priorTotal >= 0 && delta > 0)
                        shell.cpuLoad = Math.max(0,Math.min(100,Math.round(100*(1-(v.cpuIdle-shell.priorIdle)/delta))))
                    shell.priorTotal = v.cpuTotal
                    shell.priorIdle = v.cpuIdle
                    shell.ramLoad = v.ram
                    shell.diskLoad = v.disk
                    if (!shell.brightnessDragging) shell.brightness = v.brightness
                } catch(e) { console.warn("Presence telemetry:", e) }
            }
        }
    }
    Timer {
        interval: 2200; repeat: true; running: shell.openPanel === "control"
        triggeredOnStart: true
        onTriggered: if (!reader.running) reader.running = true
    }
    Timer {
        id: shrinkSurface
        interval: 300
        onTriggered: if (shell.openPanel === "" || shell.openPanel === "media") shell.tallSurface = false
    }
    onOpenPanelChanged: {
        if (openPanel !== "" && openPanel !== "media") {
            shrinkSurface.stop()
            tallSurface = true
        } else {
            shrinkSurface.restart()
        }
        if (openPanel !== "control") brightnessDragging = false
        if (openPanel === "control") {
            priorTotal = -1
            cpuLoad = -1
            if (!dndReader.running) dndReader.running = true
        }
    }
    // Watch the atomically published appearance; the existing IPC refresh
    // remains a fallback. Animate the shared color itself, not each frame
    // of the wallpaper or a resident overlay.
    FileView {
        path: shell.motionConfig + "active-appearance.json"
        watchChanges: true; preload: true; printErrors: false
        onFileChanged: reload()
        onLoaded: {
            try {
                const p = JSON.parse(text())
                if (/^#[0-9A-Fa-f]{6}$/.test(p.accent)) shell.accent = p.accent
            } catch(e) {}
        }
    }
    // Palette reads are on demand and at startup, never a permanent polling loop.
    Process {
        id: themeReader
        running: true
        command: ["bash","-c","d=${XDG_CONFIG_HOME:-$HOME/.config}/ghostos; if [ -s \"$d/active-appearance.json\" ]; then cat \"$d/active-appearance.json\"; elif [ -s \"$d/wallpaper-palette.json\" ]; then cat \"$d/wallpaper-palette.json\"; else t=$(cat \"$d/active-theme\" 2>/dev/null || echo luna-drift); jq -c --arg t \"$t\" '.[$t]' \"$d/themes.json\"; fi"]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const p = JSON.parse(text)
                    if (/^#[0-9A-Fa-f]{6}$/.test(p.accent)) shell.accent = p.accent
                } catch(e) {}
            }
        }
    }
    IpcHandler {
        target: "presence"
        function status(): string { return "GhostPresence: " + (shell.voidActive ? "void" : (shell.openPanel || "idle")) }
        function motionState(): string { return JSON.stringify({lightweight: shell.lightweight, enabled: shell.motionEnabled, panelDuration: shell.motionDuration(210)}) }
        function voidState(): string { return shell.voidActive ? "on" : "off" }
        function setVoid(mode: string): string {
            if (mode !== "on" && mode !== "off") return "invalid"
            shell.voidExplicit = true
            shell.voidActive = mode === "on"
            if (shell.voidActive) shell.closePanels()
            return "ok"
        }
        function preview(panel: string): string {
            if (shell.voidActive) return "focus mode active"
            if (["launcher","workspaces","control","media"].indexOf(panel) < 0) return "invalid panel"
            if (panel === "media" && !shell.player) return "no active media player"
            shell.previewPinned = true
            previewTimer.restart()
            shell.openPanel = panel
            return panel
        }
        function close() { shell.closePanels() }
        function traceHistory(): string { return JSON.stringify(shell.workspaceTrail) }
        function clearTrace(): string {
            shell.workspaceTrail = []
            shell.trace = []
            shell.recordWorkspace()
            return "ok"
        }
        function refreshTheme() { if (!themeReader.running) themeReader.running = true }
    }

    component Glyph: Text {
        color: shell.ink
        font.family: "JetBrainsMono Nerd Font"
        font.pixelSize: 20
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
    }
    component Action: Rectangle {
        id: tile
        property string icon: ""
        property string tip: ""
        property var cmd: []
        signal triggered()
        implicitWidth: 42; implicitHeight: 42
        radius: 5
        color: mouse.containsMouse ? "#282532" : shell.surface
        border.width: 1
        border.color: mouse.containsMouse ? shell.accent : "#2b2935"
        scale: mouse.pressed ? 0.94 : 1
        Behavior on color { ColorAnimation { duration: shell.motionDuration(150) } }
        Behavior on scale { NumberAnimation { duration: shell.motionDuration(100) } }
        Glyph { anchors.centerIn: parent; text: tile.icon }
        MouseArea {
            id: mouse
            anchors.fill: parent; hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: {
                if (tile.cmd.length) shell.launch(tile.cmd)
                else tile.triggered()
            }
        }
        ToolTip.visible: mouse.containsMouse && tile.tip.length > 0
        ToolTip.delay: 450
        ToolTip.text: tile.tip
    }
    component Meter: Column {
        property string title: ""
        property int amount: -1
        width: 86; spacing: 6
        Text { text: parent.title; color: shell.muted; font.pixelSize: 11 }
        Text { text: shell.pct(parent.amount); color: shell.ink; font.pixelSize: 19; font.bold: true }
        Rectangle {
            width: parent.width; height: 4; radius: 2; color: "#2b2935"
            Rectangle { width: parent.width*Math.max(0, Math.min(100, parent.parent.amount))/100; height: 4; radius: 2; color: shell.accent; Behavior on width { NumberAnimation { duration: shell.motionDuration(180) } } }
        }
    }

    PanelWindow {
        id: stage
        screen: Quickshell.screens[0] || null
        anchors { top: true; left: true; right: true }
        implicitHeight: shell.tallSurface ? 386 : 60
        visible: !shell.voidActive
        exclusiveZone: shell.voidActive ? 0 : 60
        color: "transparent"
        focusable: false
        // All transparent space passes pointer events through to normal apps.
        mask: Region {
            Region { item: launcher }
            Region { item: workspace }
            Region { item: controls }
        }

        Rectangle {
            id: launcher
            x: 12; y: 8
            width: shell.openPanel === "launcher" ? 316 : 46
            height: shell.openPanel === "launcher" ? 332 : 46
            radius: 8
            color: shell.bg; border.width: 1; border.color: "#363342"
            clip: true
            Behavior on width { NumberAnimation { duration: shell.motionDuration(210); easing.type: Easing.OutCubic } }
            Behavior on height { NumberAnimation { duration: shell.motionDuration(210); easing.type: Easing.OutCubic } }
            Rectangle {
                x: 8; y: 0; width: parent.width-16; height: 1
                color: shell.accent; opacity: 0.45
            }
            HoverHandler { onHoveredChanged: hovered ? shell.enter("launcher") : shell.leave("launcher") }
            Loader {
                id: launcherContent
                anchors.fill: parent
                active: shell.openPanel === "launcher"
                sourceComponent: Item {
                opacity: launcher.width > 200 ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: shell.motionDuration(160) } }
                Text {
                    x: 58; y: 10
                    text: "GHOST / EIDOLON"
                    font.family: "Cantarell"; font.pixelSize: 15; font.weight: Font.DemiBold
                    color: shell.ink
                }
                Text {
                    x: 58; y: 30
                    text: "COMMAND INTERFACE"
                    font.family: "JetBrainsMono Nerd Font"; font.pixelSize: 9
                    color: shell.muted
                }
                Rectangle { x: 14; y: 50; width: 288; height: 1; color: "#363342" }
                Grid {
                    x: 14; y: 60; columns: 2; spacing: 6
                    Repeater {
                        model: shell.actions
                        Rectangle {
                            id: commandTile
                            required property var modelData
                            width: 141; height: 42; radius: 3
                            color: actionMouse.containsMouse ? "#282532" : shell.surface
                            border.width: 1
                            border.color: actionMouse.containsMouse ? shell.accent : "#2b2935"
                            Rectangle { x: 0; y: 8; width: 2; height: parent.height-16; color: actionMouse.containsMouse ? shell.accent : "#464150" }
                            Glyph { x: 10; anchors.verticalCenter: parent.verticalCenter; text: commandTile.modelData.icon; font.pixelSize: 18; color: shell.accent }
                            Text {
                                x: 37; width: parent.width-43; anchors.verticalCenter: parent.verticalCenter
                                text: commandTile.modelData.shortName || commandTile.modelData.tip
                                color: shell.ink; font.family: "Cantarell"; font.pixelSize: 12
                                elide: Text.ElideRight
                            }
                            MouseArea {
                                id: actionMouse
                                anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: shell.launch(commandTile.modelData.cmd)
                            }
                            ToolTip.visible: actionMouse.containsMouse
                            ToolTip.delay: 450
                            ToolTip.text: commandTile.modelData.tip
                        }
                    }
                }
                Text {
                    x: 14; y: 307; text: "SUPER + SHIFT + D"
                    color: shell.muted; font.family: "JetBrainsMono Nerd Font"; font.pixelSize: 10
                }
                Action {
                    x: 274; y: 297; width: 28; height: 28; radius: 5
                    icon: "󰌾"; tip: "Lock screen"; cmd: ["hyprlock"]
                }
                            }
            }
            Rectangle {
                x: 3
                y: 3
                width: 40
                height: width; radius: 3; color: "#11121a"
                border.color: "#363342"; border.width: 1
                Behavior on x { NumberAnimation { duration: shell.motionDuration(190) } }
                Behavior on y { NumberAnimation { duration: shell.motionDuration(190) } }
                Image { anchors.centerIn: parent; width: parent.width-6; height: width; source: "ghost-logo.png"; sourceSize.width: 64; sourceSize.height: 64; fillMode: Image.PreserveAspectFit; smooth: true }
                MouseArea {
                    anchors.fill: parent; acceptedButtons: Qt.LeftButton | Qt.RightButton
                    cursorShape: Qt.PointingHandCursor
                    onClicked: mouse => shell.launch(mouse.button === Qt.RightButton ? ["ghost-control"] : ["ghost-command"])
                }
            }
        }

        Rectangle {
            id: workspace
            x: (stage.width-width)/2; y: 8
            width: shell.openPanel === "workspaces" ? Math.min(454,stage.width-30) : 176
            height: shell.openPanel === "workspaces" ? 294 : 46
            color: shell.bg; radius: 8
            border.color: "#363342"; border.width: 1; clip: true
            Behavior on width { NumberAnimation { duration: shell.motionDuration(210); easing.type: Easing.OutCubic } }
            Behavior on height { NumberAnimation { duration: shell.motionDuration(210); easing.type: Easing.OutCubic } }
            Rectangle {
                x: 8; y: 0; width: parent.width-16; height: 1
                color: shell.accent; opacity: 0.45
            }
            HoverHandler { onHoveredChanged: hovered ? shell.enter("workspaces") : shell.leave("workspaces") }
            Row {
                anchors.horizontalCenter: parent.horizontalCenter; y: 12; spacing: 7
                Glyph { text: "󰕰"; font.pixelSize: 18; color: shell.accent }
                Text { text: Hyprland.focusedWorkspace ? String(Hyprland.focusedWorkspace.id) : "–"; font.pixelSize: 17; font.bold: true; color: shell.ink }
                Rectangle { width: 1; height: 19; color: "#363342" }
                Repeater {
                    model: shell.trace.slice(1,4)
                    Rectangle {
                        required property var modelData
                        width: 22; height: 20; radius: 2; color: "#20202b"; border.width: 1; border.color: "#363342"
                        Text { anchors.centerIn: parent; text: parent.modelData; font.pixelSize: 10; color: shell.muted }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                const w = shell.spaces.find(w => w.id === parent.modelData)
                                if (w) { w.activate(); shell.closePanels() }
                            }
                        }
                    }
                }
            }
            Action {
                anchors.right: parent.right; anchors.rightMargin: 8; y: 7
                width: 32; height: 32; radius: 10
                visible: shell.openPanel === "workspaces" && workspace.width > 360
                icon: "󰋚"; tip: "GhostTrace workspace history"; cmd: ["ghost-trace"]
            }
            Loader {
                id: workspaceContent
                x: 14; y: 50; width: parent.width-28; height: 228
                active: shell.openPanel === "workspaces"
                visible: active && workspace.width>270
                sourceComponent: Flickable {
                clip: true; contentHeight: cards.implicitHeight; boundsBehavior: Flickable.StopAtBounds
                Grid {
                    id: cards
                    columns: Math.max(1, Math.floor((workspace.width-28)/135)); spacing: 8
                    Repeater {
                        model: shell.spaces
                        Rectangle {
                            id: card
                            required property var modelData
                            width: (workspace.width-28-(cards.columns-1)*cards.spacing)/cards.columns
                            height: 102; radius: 3; color: "#15161e"; border.width: 1
                            border.color: modelData.focused ? shell.accent : "#343540"
                            Text { x: 9; y: 7; text: card.modelData.name; color: shell.ink; font.bold: true; font.pixelSize: 12 }
                            Text { anchors.right: parent.right; anchors.rightMargin: 8; y: 7; text: card.modelData.toplevels.values.length; color: shell.muted; font.pixelSize: 11 }
                            Rectangle {
                                id: mini
                                x: 8; y: 27; width: parent.width-16; height: 66; radius: 5; color: "#090a0f"; clip: true
                                Repeater {
                                    model: card.modelData.toplevels.values
                                    Rectangle {
                                        required property var modelData
                                        readonly property var geom: modelData.lastIpcObject || ({})
                                        readonly property var mon: modelData.monitor
                                        x: geom.at && mon ? Math.max(0, (geom.at[0]-mon.x)*mini.width/(mon.width/mon.scale)) : 4
                                        y: geom.at && mon ? Math.max(0, (geom.at[1]-mon.y)*mini.height/(mon.height/mon.scale)) : 4
                                        width: geom.size && mon ? Math.max(4,geom.size[0]*mini.width/(mon.width/mon.scale)) : mini.width-8
                                        height: geom.size && mon ? Math.max(4,geom.size[1]*mini.height/(mon.height/mon.scale)) : mini.height-8
                                        radius: 3; color: modelData.activated ? "#50465f" : "#2c2d38"; border.color: "#77738a"
                                        Text { anchors.fill: parent; anchors.margins: 3; text: parent.modelData.title || ""; color: shell.ink; font.pixelSize: 8; elide: Text.ElideRight; clip: true }
                                    }
                                }
                            }
                            MouseArea { anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { card.modelData.activate(); shell.closePanels() } }
                        }
                    }
                }
                            }
            }
        }

        Rectangle {
            id: controls
            x: stage.width-width-12; y: 8
            width: shell.openPanel === "control" ? 304 : 174
            height: shell.openPanel === "control" ? 366 : 46
            radius: 8
            color: shell.bg; border.color: "#363342"; border.width: 1; clip: true
            Behavior on width { NumberAnimation { duration: shell.motionDuration(210); easing.type: Easing.OutCubic } }
            Behavior on height { NumberAnimation { duration: shell.motionDuration(210); easing.type: Easing.OutCubic } }
            Rectangle {
                x: 8; y: 0; width: parent.width-16; height: 1
                color: shell.accent; opacity: 0.45
            }
            HoverHandler { onHoveredChanged: hovered ? shell.enter("control") : shell.leave("control") }
            Row {
                anchors.horizontalCenter: parent.horizontalCenter; y: 12; spacing: 10
                Glyph { text: shell.sink && shell.sink.audio && shell.sink.audio.muted ? "󰝟" : "󰕾"; font.pixelSize: 17 }
                Glyph { text: shell.keepAwake ? "󰈈" : "󰂄"; font.pixelSize: 17; color: shell.keepAwake ? "#e9bd83" : shell.accent }
                Text { text: UPower.displayDevice && UPower.displayDevice.isPresent ? Math.round(UPower.displayDevice.percentage*100)+"%" : "–"; font.pixelSize: 11; color: shell.muted; topPadding: 3 }
                Text { text: Qt.formatDateTime(clock.date,"HH:mm"); font.pixelSize: 14; font.bold: true; color: shell.ink; topPadding: 1 }
            }
            Loader {
                id: controlContent
                x: 16; y: 53; width: 272; height: 308
                active: shell.openPanel === "control"
                visible: active && controls.width > 270
                sourceComponent: Column {
                    spacing: 7
                RowLayout {
                    width: parent.width
                    Text { text: Qt.formatDateTime(clock.date,"ddd, dd MMM"); color: shell.muted; font.pixelSize: 12; Layout.fillWidth: true }
                    Action { width: 28; height: 28; radius: 8; icon: "󰌿"; tip: "GhostVoid focus mode · Ctrl+Alt+Z to exit"; cmd: ["ghost-void","on"] }
                }
                Row {
                    spacing: 7
                    Meter { title: "CPU"; amount: shell.cpuLoad }
                    Meter { title: "RAM"; amount: shell.ramLoad }
                    Meter { title: "Disk"; amount: shell.diskLoad }
                }
                RowLayout {
                    width: parent.width; spacing: 8
                    Glyph { text: "󰕾"; font.pixelSize: 18 }
                    VeilSlider {
                        id: volumeSlider
                        accentColor: shell.accent; mutedColor: shell.muted; inkColor: shell.ink; backgroundColor: shell.bg
                        Layout.fillWidth: true; from: 0; to: 1
                        enabled: !!(shell.sink && shell.sink.audio)
                        value: enabled ? Math.min(1,shell.sink.audio.volume) : 0
                        onMoved: if (enabled) shell.sink.audio.volume = value
                    }
                    Action { implicitWidth: 34; implicitHeight: 32; icon: shell.sink && shell.sink.audio && shell.sink.audio.muted ? "󰝟" : "󰕾"; tip: "Mute"; onTriggered: if(shell.sink && shell.sink.audio) shell.sink.audio.muted = !shell.sink.audio.muted }
                }
                RowLayout {
                    width: parent.width; spacing: 8
                    Glyph { text: "󰃠"; font.pixelSize: 18 }
                    VeilSlider {
                        id: brightnessSlider
                        accentColor: shell.accent; mutedColor: shell.muted; inkColor: shell.ink; backgroundColor: shell.bg
                        Layout.fillWidth: true; from: 5; to: 100
                        enabled: shell.brightness >= 0
                        value: Math.max(5,shell.brightness)
                        onPressedChanged: {
                            shell.brightnessDragging = pressed
                            if (!pressed && enabled && Math.round(value)!==shell.brightness)
                                Quickshell.execDetached(["brightnessctl","set",Math.round(value)+"%"])
                        }
                        Component.onDestruction: shell.brightnessDragging = false
                    }
                    Text { text: shell.pct(shell.brightness); color: shell.muted; font.pixelSize: 11 }
                }
                Row {
                    spacing: 4
                    Action { icon: "󰖩"; tip: "GhostEye network monitor"; cmd: ["ghost-eye"] }
                    Action { icon: "󰂯"; tip: "Bluetooth"; cmd: ["blueman-manager"] }
                    Action { icon: shell.dnd ? "󰂛" : "󰂚"; tip: shell.dnd ? "Do not disturb on" : "Do not disturb off"; onTriggered: if (!dndToggle.running) dndToggle.running = true }
                    Action { icon: "󰓅"; tip: "System monitor"; cmd: ["kitty","btop"] }
                    Action { icon: "󰌾"; tip: "Lock"; cmd: ["hyprlock"] }
                    Action { icon: "󰐥"; tip: "Power menu"; cmd: ["ghost-power"] }
                }
                Row {
                    spacing: 4
                    Action { icon: shell.keepAwake ? "󰈈" : "󰈉"; tip: shell.keepAwake ? "Keep awake on (click to restore idle locking)" : "Keep awake off"; onTriggered: shell.keepAwake = !shell.keepAwake }
                    Action { icon: "󰸉"; tip: "Next wallpaper"; cmd: ["ghost-wallpaper","next"] }
                    Action { icon: "󰒓"; tip: "Quick settings"; cmd: ["ghost-control"] }
                    Action { icon: "󰂚"; tip: "Notification center"; cmd: ["ghost-command","--notifications"] }
                    Action { icon: "󰍬"; tip: "Toggle microphone mute"; cmd: ["bash",shell.actionsScript,"mic-toggle"] }
                    Action { icon: "󰒃"; tip: "GhostShield security review"; cmd: ["ghost-shield"] }
                }
                Row {
                    spacing: 7
                    Repeater {
                        model: SystemTray.items
                        Item {
                            id: trayItem
                            required property var modelData
                            width: 24; height: 24
                            Image { anchors.fill: parent; anchors.margins: 2; source: trayItem.modelData.icon; sourceSize.width: 24; sourceSize.height: 24; fillMode: Image.PreserveAspectFit }
                            QsMenuAnchor {
                                id: trayMenu; menu: trayItem.modelData.menu; anchor.item: trayItem
                                onOpened: shell.trayMenus++
                                onClosed: { shell.trayMenus = Math.max(0,shell.trayMenus-1); if (shell.hoverPanel === "") leaveTimer.restart() }
                            }
                            MouseArea {
                                anchors.fill: parent; acceptedButtons: Qt.LeftButton | Qt.RightButton; hoverEnabled: true
                                onClicked: mouse => {
                                    if ((mouse.button === Qt.RightButton || trayItem.modelData.onlyMenu) && trayItem.modelData.hasMenu) trayMenu.open()
                                    else trayItem.modelData.activate()
                                }
                            }
                        }
                    }
                }
                            }
            }
        }
    }

    PanelWindow {
        id: media
        screen: Quickshell.screens[0] || null
        visible: !shell.voidActive && !!shell.player
        anchors.bottom: true
        margins.bottom: 12
        implicitWidth: shell.openPanel === "media" ? 322 : 106
        implicitHeight: shell.openPanel === "media" ? 116 : 40
        exclusiveZone: 0
        color: "transparent"
        Rectangle {
            anchors.fill: parent; radius: 8; color: shell.bg; border.color: "#363342"; border.width: 1
            HoverHandler { onHoveredChanged: hovered ? shell.enter("media") : shell.leave("media") }
            Row {
                anchors.centerIn: parent; spacing: 10
                Rectangle {
                    width: shell.openPanel === "media" ? 72 : 28; height: width; radius: 10; color: shell.surface; clip: true
                    Glyph { anchors.centerIn: parent; text: "󰎆" }
                    Image { anchors.fill: parent; source: shell.openPanel === "media" && shell.player && String(shell.player.trackArtUrl).startsWith("file:") ? shell.player.trackArtUrl : ""; sourceSize.width: 144; sourceSize.height: 144; cache: false; asynchronous: true; fillMode: Image.PreserveAspectCrop }
                }
                Column {
                    visible: shell.openPanel === "media"; width: 212; spacing: 6
                    Text { width: parent.width; text: shell.player ? shell.player.trackTitle : ""; color: shell.ink; elide: Text.ElideRight; font.bold: true }
                    Text { width: parent.width; text: shell.player ? shell.player.trackArtist : ""; color: shell.muted; elide: Text.ElideRight }
                    Row {
                        spacing: 5
                        Action { icon: "󰒮"; tip: "Previous"; onTriggered: if(shell.player && shell.player.canGoPrevious) shell.player.previous() }
                        Action { icon: shell.player && shell.player.isPlaying ? "󰏤" : "󰐊"; tip: "Play / pause"; onTriggered: if(shell.player && shell.player.canTogglePlaying) shell.player.togglePlaying() }
                        Action { icon: "󰒭"; tip: "Next"; onTriggered: if(shell.player && shell.player.canGoNext) shell.player.next() }
                    }
                }
                Glyph { visible: shell.openPanel !== "media"; text: shell.player && shell.player.isPlaying ? "󰏤" : "󰐊" }
            }
        }
    }
}
