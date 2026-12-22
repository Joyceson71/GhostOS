import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: root
    width: 1920
    height: 1080
    color: "#101923"

    property color accent: "#EBD4A3"
    property color foreground: "#F4EEE3"
    property real s: Math.max(0.52, Math.min(width / 1920, height / 1080))
    property string statusMessage: ""
    property var currentTime: new Date()

    Image {
        anchors.fill: parent
        source: "visitor.png"
        fillMode: Image.PreserveAspectCrop
        opacity: 0
        NumberAnimation on opacity { from: 0; to: 1; duration: 500 }
    }

    Timer {
        interval: 30000
        running: true
        repeat: true
        onTriggered: root.currentTime = new Date()
    }

    function authenticate() {
        if (username.text.length > 0 &&
            sessions.currentIndex >= 0) {
            statusMessage = "Authenticating..."
            sddm.login(
                username.text,
                password.text,
                sessions.currentIndex
            )
        }
    }

    Connections {
        target: sddm

        function onLoginFailed() {
            root.statusMessage = "Authentication failed"
            password.clear()
            password.forceActiveFocus()
        }
    }

    component VisitorField: TextField {
        Layout.fillWidth: true
        Layout.preferredHeight: 56 * root.s

        font.family: "Noto Sans"
        font.pixelSize: 24 * root.s

        color: root.foreground
        placeholderTextColor: root.accent
        leftPadding: 24 * root.s

        background: Rectangle {
            radius: 9 * root.s
            color: "#E6101923"
            border.width: 1
            border.color: parent.activeFocus
                ? root.foreground : root.accent
        }
    }

    component VisitorButton: Button {
        property bool primary: false

        Layout.fillWidth: true
        Layout.preferredHeight: 56 * root.s

        font.family: "Noto Sans"
        font.pixelSize: 24 * root.s

        contentItem: Text {
            text: parent.text
            font: parent.font

            color: parent.primary
                ? "#101923" : root.foreground

            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }

        background: Rectangle {
            radius: 9 * root.s

            color: parent.primary
                ? root.accent : "#E6101923"

            border.color: root.accent
            opacity: parent.down ? 0.7 : 1
        }
    }

    ColumnLayout {
        x: root.width * 0.047
        y: Math.max(12, (root.height - height) / 2)
        width: Math.min(root.width * 0.46, 640 * root.s)
        spacing: 12 * root.s

        Text {
            text: Qt.formatTime(
                root.currentTime, "HH:mm"
            )

            font.family: "Noto Sans"
            font.pixelSize: 54 * root.s
            color: root.accent
        }

        Text {
            text: "Luna OS"
            font.family: "Noto Sans"
            font.pixelSize: 58 * root.s
            color: root.accent
        }

        Text {
            text: "And the light shineth in darkness;"
            font.family: "Noto Sans"
            font.pixelSize: 27 * root.s
            color: root.foreground
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
        }

        Text {
            text: "John 1:5 | KJV (excerpt)"
            font.family: "Noto Sans"
            font.pixelSize: 20 * root.s
            color: root.accent
            Layout.bottomMargin: 14 * root.s
        }

        VisitorField {
            id: username

            text: userModel.lastUser || ""
            placeholderText: "Username"

            onAccepted: password.forceActiveFocus()
        }

        VisitorField {
            id: password

            placeholderText: "Password"
            echoMode: TextInput.Password
            focus: true

            onAccepted: root.authenticate()
        }

        ComboBox {
            id: sessions

            Layout.fillWidth: true
            Layout.preferredHeight: 56 * root.s

            model: sessionModel
            textRole: "name"

            currentIndex: sessionModel.lastIndex >= 0
                ? sessionModel.lastIndex : 0

            font.family: "Noto Sans"
            font.pixelSize: 24 * root.s

            palette.text: root.foreground
            palette.buttonText: root.foreground
            palette.base: "#101923"
            palette.window: "#101923"
            palette.highlight: root.accent

            background: Rectangle {
                radius: 9 * root.s
                color: "#E6101923"
                border.color: root.accent
            }
        }

        VisitorButton {
            text: "Sign in"
            primary: true
            onClicked: root.authenticate()
        }

        VisitorButton {
            text: "Restart"
            enabled: sddm.canReboot
            onClicked: sddm.reboot()
        }

        VisitorButton {
            text: "Shut down"
            enabled: sddm.canPowerOff
            onClicked: sddm.powerOff()
        }

        Text {
            text: root.statusMessage
            color: "#FFB2A8"
            font.pixelSize: 20 * root.s
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
        }
    }
}
