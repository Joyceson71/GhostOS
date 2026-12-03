import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: root
    width: 1920
    height: 1080
    color: "#171124"

    property color accent: "#886DB9"
    property color foreground: "#B9A5DC"
    property real s: Math.min(width / 1920, height / 1080)
    property string statusMessage: ""
    property var currentTime: new Date()

    Image {
        anchors.fill: parent
        source: "visitor.png"
        fillMode: Image.Stretch
    }

    Timer {
        interval: 1000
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
        Layout.preferredHeight: 70 * root.s

        font.family: "Noto Sans"
        font.pixelSize: 25 * root.s

        color: root.foreground
        placeholderTextColor: root.accent
        leftPadding: 24 * root.s

        background: Rectangle {
            radius: 9 * root.s
            color: "#E6171124"
            border.width: 1
            border.color: parent.activeFocus
                ? root.foreground : root.accent
        }
    }

    component VisitorButton: Button {
        property bool primary: false

        Layout.fillWidth: true
        Layout.preferredHeight: 70 * root.s

        font.family: "Noto Sans"
        font.pixelSize: 25 * root.s

        contentItem: Text {
            text: parent.text
            font: parent.font

            color: parent.primary
                ? "#251E31" : root.foreground

            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }

        background: Rectangle {
            radius: 9 * root.s

            color: parent.primary
                ? "#B9A5DC" : "#E6171124"

            border.color: root.accent
            opacity: parent.down ? 0.7 : 1
        }
    }

    ColumnLayout {
        x: root.width * 0.047
        y: root.height * 0.16
        width: root.width * 0.286
        spacing: 12 * root.s

        Text {
            text: Qt.formatTime(
                root.currentTime, "HH:mm"
            )

            font.family: "Noto Sans"
            font.pixelSize: 100 * root.s
            color: root.accent
        }

        Text {
            text: "GhostOS"
            font.family: "Noto Sans"
            font.pixelSize: 96 * root.s
            color: root.accent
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
            Layout.preferredHeight: 70 * root.s

            model: sessionModel
            textRole: "name"

            currentIndex: sessionModel.lastIndex >= 0
                ? sessionModel.lastIndex : 0

            font.family: "Noto Sans"
            font.pixelSize: 25 * root.s

            palette.text: root.foreground
            palette.buttonText: root.foreground
            palette.base: "#171124"
            palette.window: "#171124"
            palette.highlight: root.accent

            background: Rectangle {
                radius: 9 * root.s
                color: "#E6171124"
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
            color: "#E8A0BB"
            font.pixelSize: 20 * root.s
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
        }
    }
}
