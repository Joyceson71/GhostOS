import QtQuick
import QtMultimedia
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
ShellRoot {
    id: root
    property string requested: ""
    property string settled: ""
    property string videoState: ""
    IpcHandler {
        target: "wallpaper"
        function status(): string { return root.settled }
        function videoStatus(): string { return root.videoState }
        function select(path: string): string {
            root.requested = path
            return "accepted"
        }
    }
    Variants {
        model: Quickshell.screens
        delegate: PanelWindow {
            required property var modelData
            screen: modelData
            anchors { top: true; bottom: true; left: true; right: true }
            exclusionMode: ExclusionMode.Ignore
            WlrLayershell.layer: WlrLayer.Background
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
            color: "black"
            mask: Region {}
            MediaPlayer {
                id: player
                source: root.requested === "" ? "" : "file://" + Quickshell.env("HOME") + "/.local/share/luna-wallpapers/" + (
                    root.requested.includes("lesser-light") ? "event-horizon" :
                    root.requested.includes("luna-drift") ? "lost-dimension" :
                    root.requested.includes("faithful-witness") ? "silent-abyss" :
                    root.requested.includes("moonlit-refuge") ? "phantom-valley" :
                    root.requested.includes("night-of-praise") ? "fractured-reality" : "celestial-sanctuary") + ".mp4"
                loops: MediaPlayer.Infinite
                onPositionChanged: root.videoState = playbackState + ":" + position
                videoOutput: video
                onSourceChanged: { if (source.toString() !== "") play(); else stop() }
                onErrorOccurred: (error, errorString) => console.warn("Wallpaper video:", errorString)
            }
            VideoOutput {
                id: video
                anchors.fill: parent
                fillMode: VideoOutput.PreserveAspectCrop
            }
            Item {
                id: scene
                visible: player.playbackState !== MediaPlayer.PlayingState || player.mediaStatus === MediaPlayer.InvalidMedia
                anchors.fill: parent
                clip: true
                property string current: ""
                onCurrentChanged: root.settled = current
                readonly property int style: current.includes("faithful-witness") ? 1 : current.includes("lesser-light") ? 2 : current.includes("moonlit-refuge") ? 3 : current.includes("night-of-praise") ? 4 : current.includes("eternal-light") ? 5 : 0
                property string pending: root.requested
                property int effect: 0
                property real phase: 0
                property real blend: 0
                function advance() {
                    if (transition.running || incoming.status === Image.Loading || pending === "" || pending === current) return
                    incoming.source = "file://" + pending
                }
                onPendingChanged: advance()
                NumberAnimation on phase { from: 0; to: 6.283185; duration: 14000; loops: Animation.Infinite }
                Image {
                    id: base
                    anchors.centerIn: parent
                    width: parent.width * 1.06
                    height: parent.height * 1.06
                    fillMode: Image.PreserveAspectCrop
                    source: scene.current ? "file://" + scene.current : ""
                    asynchronous: false
                    transform: Translate { x: Math.sin(scene.phase) * (scene.style === 3 ? 22 : 8); y: Math.cos(scene.phase) * (scene.style === 0 ? 12 : 4) }
                }
                Image {
                    id: incoming
                    anchors.centerIn: parent
                    width: parent.width * 1.06
                    height: parent.height * 1.06
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true
                    opacity: scene.blend
                    scale: scene.effect === 1 ? 1.12 - scene.blend * 0.12 : 1
                    transform: Translate { x: scene.effect === 2 ? (1-scene.blend)*scene.width*0.12 : Math.sin(scene.phase)*10; y: Math.cos(scene.phase)*6 }
                    onStatusChanged: {
                        if (status === Image.Ready && !transition.running) {
                            if (scene.current === "") { scene.current = decodeURIComponent(incoming.source.toString().substring(7)); scene.advance() }
                            else transition.start()
                        }
                    }
                }
                Rectangle {
                    anchors.fill: parent
                    opacity: 0.025 + (scene.style === 2 || scene.style === 5 ? 0.045 : 0.02) * Math.sin(scene.phase)
                    gradient: Gradient {
                        GradientStop { position: 0; color: "#b4c6ff" }
                        GradientStop { position: 1; color: "transparent" }
                    }
                }
                // Procedural ambient effects, independent of the original artwork.
                Repeater {
                    model: scene.style === 4 ? 24 : 0
                    delegate: Rectangle {
                        required property int index
                        width: 2 + index % 4; height: width; radius: width / 2
                        color: "#e7dcff"
                        x: scene.width * ((index * 0.618033 + 0.025 * Math.sin(scene.phase + index)) % 1)
                        y: scene.height * (0.5 + 0.45 * Math.sin(scene.phase + index * 1.7))
                        opacity: 0.18 + 0.28 * (0.5 + 0.5 * Math.sin(scene.phase + index))
                    }
                }
                Repeater {
                    model: scene.style === 0 ? 3 : 0
                    delegate: Rectangle {
                        required property int index
                        width: scene.width * 1.4; height: scene.height * 0.32
                        x: -scene.width * 0.2 + Math.sin(scene.phase + index) * scene.width * 0.12
                        y: scene.height * (0.35 + index * 0.18) + 20 * Math.cos(scene.phase + index)
                        opacity: 0.12
                        gradient: Gradient {
                            GradientStop { position: 0; color: "transparent" }
                            GradientStop { position: 0.5; color: "#b6a9d5" }
                            GradientStop { position: 1; color: "transparent" }
                        }
                    }
                }
                Rectangle {
                    visible: scene.style === 1 || scene.style === 5
                    width: scene.width * 0.38; height: scene.height * 1.8
                    x: scene.width * (0.3 + 0.25 * Math.sin(scene.phase))
                    y: -scene.height * 0.4
                    rotation: 28
                    opacity: 0.09 + 0.04 * Math.sin(scene.phase)
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: "transparent" }
                        GradientStop { position: 0.5; color: "#fff0c9" }
                        GradientStop { position: 1; color: "transparent" }
                    }
                }
                // Surreal floating geometry: bounded scene graph, no video decoder.
                Item {
                    anchors.fill: parent
                    opacity: 0.72
                    Repeater {
                        model: 3
                        delegate: Item {
                            required property int index
                            width: Math.min(scene.width, scene.height) * (0.12 + index * 0.055)
                            height: width
                            x: scene.width * (0.23 + index * 0.26) - width/2 + 24 * Math.sin(scene.phase + index * 2)
                            y: scene.height * (0.38 + 0.13 * Math.cos(scene.phase + index * 2)) - height/2
                            rotation: scene.phase * 57.29578 + index * 40
                            Rectangle {
                                anchors.fill: parent
                                radius: scene.style % 2 === 0 ? width/2 : 8
                                color: "transparent"
                                border.width: 1
                                border.color: scene.style === 5 ? "#d8bc80" : "#a49bd7"
                                opacity: 0.45
                            }
                            Rectangle {
                                anchors.centerIn: parent
                                width: parent.width * 0.65; height: width
                                rotation: 45
                                color: "transparent"
                                border.width: 1
                                border.color: "#d2c8ed"
                                opacity: 0.35
                            }
                        }
                    }
                }
                NumberAnimation {
                    id: transition
                    target: scene; property: "blend"; from: 0; to: 1
                    duration: 850; easing.type: Easing.InOutCubic
                    onFinished: {
                        scene.current = decodeURIComponent(incoming.source.toString().substring(7))
                        scene.blend = 0
                        scene.effect = (scene.effect + 1) % 3
                        scene.advance()
                    }
                }
                Component.onCompleted: advance()
            }
        }
    }
}
