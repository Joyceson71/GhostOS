import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

ShellRoot {
    id: root
    property string requested: ""
    property string settled: ""
    property string failure: ""
    property real motionPhase: 0
    property int motionFrames: 0
    IpcHandler {
        target: "wallpaper"
        function status(): string { return root.settled }
        function select(path: string): string {
            root.failure = ""
            root.requested = path
            return "accepted"
        }
        function error(): string { return root.failure }
        function motion(): string { return root.motionFrames + ":" + root.motionPhase.toFixed(3) }
    }
    readonly property var verses: ({
        "luna-drift": ["Be still, and know that I am God:", "PSALM 46:10 · KJV (EXCERPT)"],
        "faithful-witness": ["And the light shineth in darkness; and the darkness comprehended it not.", "JOHN 1:5 · KJV"],
        "lesser-light": ["And the lesser light to rule the night:", "GENESIS 1:16 · KJV (EXCERPT)"],
        "moonlit-refuge": ["I will say of the LORD, He is my refuge and my fortress: my God; in him will I trust.", "PSALM 91:2 · KJV"],
        "night-of-praise": ["The heavens declare the glory of God; and the firmament sheweth his handywork.", "PSALM 19:1 · KJV"],
        "eternal-light": ["But the LORD shall be unto thee an everlasting light, and thy God thy glory.", "ISAIAH 60:19 · KJV (EXCERPT)"]
    })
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
            Item {
                id: scene
                anchors.fill: parent
                clip: true
                property string latest: root.requested
                property int active: -1
                property int loading: -1
                property int transitionKind: 0
                property real blend: 0
                property real phase: 0
                property string current: ""
                property string failedPath: ""
                readonly property var front: active === 0 ? first : second
                readonly property var back: loading === 0 ? first : second
                readonly property string visibleKey: transition.running && blend >= .5 ? back.themeKey
                    : active >= 0 ? front.themeKey : ""
                function advance() {
                    if (transition.running || loading >= 0 || !latest || latest === current || latest === failedPath) return
                    loading = active === 0 ? 1 : 0
                    back.load(latest)
                }
                function discard() {
                    const item = back
                    loading = -1
                    item.clear()
                }
                function imageReady(index, path) {
                    if (index !== loading) return
                    if (path !== latest) { discard(); debounce.restart(); return }
                    if (active < 0) { finish(); return }
                    blend = 0
                    transition.start()
                }
                function imageFailed(index, path) {
                    if (index !== loading) return
                    failedPath = path
                    root.failure = "Cannot load " + path
                    discard()
                    if (latest !== path) debounce.restart()
                }
                function finish() {
                    const previous = active < 0 ? null : front
                    const chosen = back
                    active = loading
                    loading = -1
                    current = chosen.requestedPath
                    root.settled = current
                    blend = 0
                    transitionKind = (transitionKind + 1) % 3
                    if (previous) previous.clear()
                    if (latest !== current) debounce.restart()
                }
                onLatestChanged: { failedPath = ""; debounce.restart() }
                Timer {
                    id: debounce
                    interval: 180
                    repeat: false
                    onTriggered: scene.advance()
                }
                Timer {
                    interval: 33
                    running: scene.active >= 0
                    repeat: true
                    onTriggered: {
                        // Ten-second seamless loop with multiple faster moving flows.
                        scene.phase = (Date.now() % 10000) * 2 * Math.PI / 10000
                        root.motionPhase = scene.phase
                        root.motionFrames = (root.motionFrames + 1) % 1000000
                    }
                }
                CinematicScene {
                    id: first
                    anchors.fill: parent
                    phase: scene.phase
                    visible: scene.active === 0 || (scene.loading === 0 && transition.running)
                    z: scene.loading === 0 ? 2 : 1
                    reveal: scene.loading === 0 ? scene.blend : 1
                    effect: scene.transitionKind
                    onReady: path => scene.imageReady(0, path)
                    onFailed: path => scene.imageFailed(0, path)
                }
                CinematicScene {
                    id: second
                    anchors.fill: parent
                    phase: scene.phase
                    visible: scene.active === 1 || (scene.loading === 1 && transition.running)
                    z: scene.loading === 1 ? 2 : 1
                    reveal: scene.loading === 1 ? scene.blend : 1
                    effect: scene.transitionKind
                    onReady: path => scene.imageReady(1, path)
                    onFailed: path => scene.imageFailed(1, path)
                }
                // Scripture is a single fixed, independent typography layer.
                Column {
                    id: scripture
                    z: 3
                    x: scene.width * .115
                    width: scene.width * .48
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: Math.max(13, scene.height * .025)
                    property var verse: root.verses[scene.visibleKey] || ["", ""]
                    opacity: transition.running ? Math.abs(2 * scene.blend - 1) : 1
                    visible: scene.visibleKey !== ""
                    Text {
                        width: parent.width
                        text: scripture.verse[0]
                        wrapMode: Text.WordWrap
                        color: "#f7f1e8"
                        font.family: "Noto Serif Display"
                        font.weight: Font.Medium
                        font.pixelSize: Math.round(Math.max(20, Math.min(48, scene.width * .025)))
                        lineHeight: 1.23
                        style: Text.Outline
                        styleColor: "#50000000"
                    }
                    Text {
                        width: parent.width
                        text: scripture.verse[1]
                        color: "#e9d4ad"
                        font.family: "Noto Sans"
                        font.weight: Font.DemiBold
                        font.letterSpacing: 1.6
                        font.pixelSize: Math.round(Math.max(10, Math.min(17, scene.width * .0087)))
                    }
                }
                NumberAnimation {
                    id: transition
                    target: scene
                    property: "blend"
                    from: 0
                    to: 1
                    duration: 780
                    easing.type: Easing.InOutCubic
                    onFinished: scene.finish()
                }
                Component.onCompleted: debounce.restart()
            }
        }
    }
}
