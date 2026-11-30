import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: root
    width: 1920
    height: 1080
    color: "#09090B"

    
    // GhostOS animation system
    opacity: 0

    NumberAnimation on opacity {
        from: 0
        to: 1
        duration: 850
        easing.type: Easing.OutCubic
    }

    property string statusMessage: ""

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
        anchors.topMargin: 40
        anchors.horizontalCenter: parent.horizontalCenter

        text: Qt.formatTime(root.currentTime, "HH:mm")
        font.pixelSize: 58
        font.weight: Font.Light
        color: "#F4F4F5"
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
                duration: 750
                easing.type: Easing.OutCubic
            }
        }
        width: Math.min(380, parent.width - 40)
        spacing: 16

        Image {
            Layout.alignment: Qt.AlignHCenter
            source: "logo.png"
            Layout.preferredWidth: 280
            Layout.preferredHeight: 174
            fillMode: Image.PreserveAspectFit
        }

        Text {
            Layout.alignment: Qt.AlignHCenter
            text: "Welcome to GhostOS"
            font.pixelSize: 22
            color: "#F4F4F5"
        }

        TextField {
            id: username

            Layout.fillWidth: true
            Layout.preferredHeight: 48

            text: userModel.lastUser || ""
            placeholderText: "Username"
            color: "#F4F4F5"

            background: Rectangle {
                radius: 10
                color: "#18181B"
                border.color: "#3F3F46"
            }

            onAccepted: password.forceActiveFocus()
        }

        TextField {
            id: password

            Layout.fillWidth: true
            Layout.preferredHeight: 48

            placeholderText: "Password"
            echoMode: TextInput.Password
            color: "#F4F4F5"

            background: Rectangle {
                radius: 10
                color: "#18181B"
                border.color: "#A78BFA"
            }

            onAccepted: root.authenticate()
        }

        ComboBox {
            id: sessions
            Layout.fillWidth: true
            model: sessionModel
            textRole: "name"
            currentIndex: sessionModel.lastIndex >= 0
                ? sessionModel.lastIndex : 0
        }

        Button {
            Layout.fillWidth: true
            Layout.preferredHeight: 48
            text: "Enter GhostOS"

            contentItem: Text {
                text: parent.text
                color: "#09090B"
                font.bold: true
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
            }

            background: Rectangle {
                radius: 10
                color: parent.down ? "#8B5CF6" :
                parent.hovered ? "#C4B5FD" : "#A78BFA"

                Behavior on color {
                    ColorAnimation {
                        duration: 180
                    }
                }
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
        anchors.bottomMargin: 30
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: 20

        Button {
            text: "Restart"
            enabled: sddm.canReboot
            onClicked: sddm.reboot()
        }

        Button {
            text: "Shutdown"
            enabled: sddm.canPowerOff
            onClicked: sddm.powerOff()
        }
    }

    Text {
        anchors.bottom: parent.bottom
        anchors.right: parent.right
        anchors.margins: 20

        text: "GhostOS 0.2.2 | Phantom"
        color: "#71717A"
        font.pixelSize: 12
    }
}
