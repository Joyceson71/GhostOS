import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: root
    width: 1920
    height: 1080
    color: "#101923"

    readonly property color accent: "#EBD4A3"
    readonly property color foreground: "#F4EEE3"
    readonly property real s: Math.max(0.52, Math.min(width / 1920, height / 1080))
    readonly property real inset: Math.max(16, 34 * s)
    readonly property bool canAuthenticate: !authenticationPending
        && username.text.trim().length > 0
        && sessions.currentIndex >= 0 && sessions.currentIndex < sessions.count
    property bool authenticationPending: false
    property string statusMessage: ""
    property var currentTime: new Date()

    Image {
        anchors.fill: parent
        source: "visitor.png"
        fillMode: Image.PreserveAspectCrop
        horizontalAlignment: Image.AlignRight
        opacity: 0
        NumberAnimation on opacity { from: 0; to: 1; duration: 500 }
    }

    // Maintain contrast even when the artwork is cropped on narrow displays.
    Rectangle {
        width: Math.min(root.width, loginScroll.width + root.inset * 2)
        height: root.height
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "#F2101923" }
            GradientStop { position: 0.8; color: "#CB101923" }
            GradientStop { position: 1; color: "#00101923" }
        }
    }

    Timer {
        interval: 1000 * 15
        running: true
        repeat: true
        onTriggered: root.currentTime = new Date()
    }

    function ensureVisible(control) {
        let y = control.mapToItem(loginScroll.contentItem, 0, 0).y
        let low = Math.max(0, y - root.inset)
        let high = Math.max(0, y + control.height + root.inset - loginScroll.height)
        let maximum = Math.max(0, loginScroll.contentHeight - loginScroll.height)
        if (y < loginScroll.contentY + root.inset)
            loginScroll.contentY = Math.min(low, maximum)
        else if (y + control.height > loginScroll.contentY + loginScroll.height - root.inset)
            loginScroll.contentY = Math.min(high, maximum)
    }

    function focusCredentials() {
        if (username.text.trim().length > 0)
            password.forceActiveFocus()
        else
            username.forceActiveFocus()
    }

    function authenticate() {
        if (!canAuthenticate)
            return
        authenticationPending = true
        statusMessage = "Authenticating…"
        sddm.login(username.text, password.text, sessions.currentIndex)
    }

    Component.onCompleted: Qt.callLater(focusCredentials)

    Connections {
        target: sddm

        function onLoginFailed() {
            root.authenticationPending = false
            root.statusMessage = "Authentication failed. Please try again."
            password.clear()
            root.focusCredentials()
        }

        function onLoginSucceeded() {
            root.statusMessage = "Signing in…"
            password.clear()
        }
    }

    component LunaField: TextField {
        id: fieldControl
        Layout.fillWidth: true
        Layout.preferredHeight: Math.max(36, 56 * root.s)
        font.family: "Noto Sans"
        font.pixelSize: Math.max(14, 24 * root.s)
        enabled: !root.authenticationPending
        color: root.foreground
        placeholderTextColor: "#D8CDBB"
        leftPadding: 18 * root.s
        selectByMouse: true
        onActiveFocusChanged: if (activeFocus) root.ensureVisible(fieldControl)

        background: Rectangle {
            radius: 8 * root.s
            color: "#ED101923"
            border.width: parent.activeFocus ? 2 : 1
            border.color: parent.activeFocus ? root.foreground : root.accent
        }
    }

    component LunaButton: Button {
        id: buttonControl
        property bool primary: false
        Layout.fillWidth: true
        Layout.preferredHeight: Math.max(36, 54 * root.s)
        font.family: "Noto Sans"
        font.pixelSize: Math.max(14, 23 * root.s)
        onActiveFocusChanged: if (activeFocus) root.ensureVisible(buttonControl)

        contentItem: Text {
            text: parent.text
            font: parent.font
            color: parent.primary ? "#101923" : root.foreground
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }

        background: Rectangle {
            radius: 8 * root.s
            color: parent.primary ? root.accent : "#ED101923"
            border.width: parent.activeFocus ? 2 : 1
            border.color: parent.activeFocus ? root.foreground : root.accent
        }

        opacity: !enabled ? 0.45 : (down ? 0.75 : 1)
    }

    Flickable {
        id: loginScroll
        objectName: "loginScroll"
        x: Math.max(12, root.width * 0.035)
        width: Math.min(root.width - x - 12, Math.max(324, 680 * root.s))
        height: root.height
        contentWidth: width
        contentHeight: Math.max(height, loginForm.implicitHeight + root.inset * 2)
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

        ColumnLayout {
            id: loginForm
            objectName: "loginForm"
            x: root.inset
            y: Math.max(root.inset, (loginScroll.contentHeight - implicitHeight) / 2)
            width: Math.max(1, loginScroll.width - root.inset * 2)
            spacing: 10 * root.s

            Text {
                text: Qt.formatTime(root.currentTime, "HH:mm")
                font.family: "Noto Sans"
                font.pixelSize: 50 * root.s
                color: root.accent
            }

            Text {
                text: "Luna OS"
                font.family: "Noto Sans"
                font.pixelSize: 58 * root.s
                font.weight: Font.DemiBold
                color: root.foreground
            }

            Text {
                text: "And the light shineth in darkness;"
                font.family: "Noto Sans"
                font.pixelSize: Math.max(15, 26 * root.s)
                color: root.foreground
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
            }

            Text {
                text: "John 1:5 | KJV (excerpt)"
                font.family: "Noto Sans"
                font.pixelSize: Math.max(12, 20 * root.s)
                color: root.accent
                Layout.bottomMargin: 12 * root.s
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
            }

            LunaField {
                id: username
                objectName: "username"
                text: userModel.lastUser || ""
                placeholderText: "Username"
                Accessible.name: "Username"
                onAccepted: password.forceActiveFocus()
            }

            LunaField {
                id: password
                objectName: "password"
                placeholderText: "Password"
                Accessible.name: "Password"
                echoMode: TextInput.Password
                onAccepted: root.authenticate()
            }

            ComboBox {
                id: sessions
                objectName: "sessions"
                Layout.fillWidth: true
                Layout.preferredHeight: Math.max(36, 54 * root.s)
                model: sessionModel
                textRole: "name"
                currentIndex: count > 0 ? (sessionModel.lastIndex >= 0
                    && sessionModel.lastIndex < count ? sessionModel.lastIndex : 0) : -1
                enabled: !root.authenticationPending && count > 0
                Accessible.name: "Desktop session"
                font.family: "Noto Sans"
                font.pixelSize: Math.max(14, 23 * root.s)
                palette.text: root.foreground
                palette.buttonText: root.foreground
                palette.base: "#101923"
                palette.window: "#101923"
                palette.highlight: root.accent
                palette.highlightedText: "#101923"
                onActiveFocusChanged: if (activeFocus) root.ensureVisible(sessions)

                background: Rectangle {
                    radius: 8 * root.s
                    color: "#ED101923"
                    border.width: parent.activeFocus ? 2 : 1
                    border.color: parent.activeFocus ? root.foreground : root.accent
                }
            }

            LunaButton {
                objectName: "signIn"
                text: "Sign in"
                primary: true
                enabled: root.canAuthenticate
                onClicked: root.authenticate()
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8 * root.s

                LunaButton {
                    objectName: "restart"
                    text: "Restart"
                    enabled: sddm.canReboot && !root.authenticationPending
                    onClicked: sddm.reboot()
                }

                LunaButton {
                    objectName: "shutdown"
                    text: "Shut down"
                    enabled: sddm.canPowerOff && !root.authenticationPending
                    onClicked: sddm.powerOff()
                }
            }

            Text {
                objectName: "loginStatus"
                text: root.statusMessage || (sessions.count === 0 ? "No desktop session available." : "")
                color: root.authenticationPending || sessions.count === 0 ? root.accent : "#FFB2A8"
                font.pixelSize: Math.max(12, 20 * root.s)
                Layout.fillWidth: true
                Layout.minimumHeight: Math.max(20, 26 * root.s)
                wrapMode: Text.WordWrap
                Accessible.name: text
            }
        }
    }
}
