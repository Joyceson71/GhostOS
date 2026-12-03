import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: root
    width: 1280
    height: 720
    color: "#050509"

    
    Image {
        anchors.fill: parent
        source: "celestial.png"
        fillMode: Image.PreserveAspectCrop
        cache: true
    }

    // GhostOS animation system
    opacity: 0

    NumberAnimation on opacity {
        from: 0
        to: 1
        duration: 350
        easing.type: Easing.OutCubic
    }

    property string statusMessage: ""
    property real uiScale: Math.min(1, height / 740)

    property var currentTime: new Date()

    Timer {
        interval: 1000
        running: true
        repeat: true
        onTriggered: root.currentTime = new Date()
    }

    function authenticate() {
        if (username.text.length > 0 &&
            sessions.currentIndex >= 0) {
            root.statusMessage = "Authenticating..."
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

    Text {
        anchors.top: parent.top
        anchors.topMargin: 18 * root.uiScale
        anchors.horizontalCenter: parent.horizontalCenter

        text: Qt.formatTime(root.currentTime, "HH:mm")
        font.family: "JetBrainsMono Nerd Font"
        font.pixelSize: 36 * root.uiScale
        font.weight: Font.Light
        color: "#F4F4F5"
    }

    Rectangle {
        anchors.fill: loginPanel
        anchors.margins: -18 * root.uiScale
        radius: 22
        color: "#F00D0D13"
        border.color: "#302E3C"
    }

    ColumnLayout {
        id: loginPanel

        anchors.centerIn: parent

        transform: Translate {
            id: entrance
            y: 35

            NumberAnimation on y {
                from: 35
                to: 0
                duration: 350
                easing.type: Easing.OutCubic
            }
        }
        width: Math.min(460, parent.width - 64)
        spacing: 10 * root.uiScale

        Image {
            Layout.alignment: Qt.AlignHCenter
            source: "celestial-emblem.png"
            Layout.preferredWidth: 220 * root.uiScale
            Layout.preferredHeight: 110 * root.uiScale
            fillMode: Image.PreserveAspectFit
        }

        Text {
            Layout.alignment: Qt.AlignHCenter
            text: "GhostOS"
            font.family: "Noto Sans"
            font.weight: Font.Medium
            font.pixelSize: 28 * root.uiScale
            color: "#F4F4F5"
        }

        TextField {
            font.family: "JetBrainsMono Nerd Font"

            id: username

            Layout.fillWidth: true
            Layout.preferredHeight: 44 * root.uiScale

            text: userModel.lastUser || ""
            placeholderText: "Username"
            placeholderTextColor: "#9593A2"
            color: "#F4F4F5"

            background: Rectangle {
                radius: 10
                color: "#111118"
                border.color: username.activeFocus ? "#8B7AB8" : "#34323F"
            }

            onAccepted: password.forceActiveFocus()
        }

        TextField {
            font.family: "JetBrainsMono Nerd Font"

            id: password

            Layout.fillWidth: true
            Layout.preferredHeight: 44 * root.uiScale

            placeholderText: "Password"
            placeholderTextColor: "#9593A2"
            echoMode: TextInput.Password
            color: "#F4F4F5"

            background: Rectangle {
                radius: 10
                color: "#111118"
                border.color: password.activeFocus ? "#8B7AB8" : "#34323F"
            }

            onAccepted: root.authenticate()
        }

        ComboBox {
            font.family: "JetBrainsMono Nerd Font"

            id: sessions
            Layout.fillWidth: true
            Layout.preferredHeight: 42 * root.uiScale
            palette.base: "#15151D"
            palette.window: "#15151D"
            palette.button: "#15151D"
            palette.text: "#F1F5FA"
            palette.buttonText: "#F1F5FA"
            palette.highlight: "#514666"
            palette.highlightedText: "#FFFFFF"
            model: sessionModel
            textRole: "name"
            currentIndex: sessionModel.lastIndex >= 0
                ? sessionModel.lastIndex : 0
        }

        Button {
            font.family: "JetBrainsMono Nerd Font"

            Layout.fillWidth: true
            Layout.preferredHeight: 44 * root.uiScale
            text: "Enter GhostOS"

            contentItem: Text {
                text: parent.text
                color: "#FFFFFF"
                font.bold: true
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
            }

            background: Rectangle {
                radius: 10
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: "#8B7AB8" }
                    GradientStop { position: 1; color: "#8B7AB8" }
                }
                opacity: parent.down ? 0.8 : 1.0
            }

            onClicked: root.authenticate()
        }

        Text {
            Layout.alignment: Qt.AlignHCenter
            text: root.statusMessage
            color: "#FCA5A5"
        }
    }

    RowLayout {
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 18 * root.uiScale
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: 20

        Button {
            font.family: "JetBrainsMono Nerd Font"

            text: "Restart"
            implicitWidth: 120
            implicitHeight: 36
            contentItem: Text {
                text: parent.text
                color: parent.enabled ? "#D6D6DF" : "#69778F"
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
            }
            background: Rectangle {
                radius: 12
                color: parent.hovered ? "#25232E" : "#121219"
                border.color: "#34323F"
            }
            enabled: sddm.canReboot
            onClicked: sddm.reboot()
        }

        Button {
            font.family: "JetBrainsMono Nerd Font"

            text: "Shutdown"
            implicitWidth: 120
            implicitHeight: 36
            contentItem: Text {
                text: parent.text
                color: parent.enabled ? "#D6D6DF" : "#69778F"
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
            }
            background: Rectangle {
                radius: 12
                color: parent.hovered ? "#25232E" : "#121219"
                border.color: "#34323F"
            }
            enabled: sddm.canPowerOff
            onClicked: sddm.powerOff()
        }
    }

    Text {
        anchors.bottom: parent.bottom
        anchors.right: parent.right
        anchors.margins: 20

        text: "GhostOS 0.5.2 Alpha | Eclipse"
        color: "#9593A2"
        font.pixelSize: 12
    }
}
