import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: root
    width: 1280
    height: 720
    color: "#0B1220"

    
    // GhostOS animation system
    opacity: 0

    NumberAnimation on opacity {
        from: 0
        to: 1
        duration: 850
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
        font.pixelSize: 42 * root.uiScale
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
        width: Math.min(420, parent.width - 40)
        spacing: 10 * root.uiScale

        Image {
            Layout.alignment: Qt.AlignHCenter
            source: "logo.png"
            Layout.preferredWidth: 220 * root.uiScale
            Layout.preferredHeight: 110 * root.uiScale
            fillMode: Image.PreserveAspectFit
        }

        Text {
            Layout.alignment: Qt.AlignHCenter
            text: "Welcome to GhostOS"
            font.pixelSize: 22 * root.uiScale
            color: "#F4F4F5"
        }

        TextField {
            id: username

            Layout.fillWidth: true
            Layout.preferredHeight: 44 * root.uiScale

            text: userModel.lastUser || ""
            placeholderText: "Username"
            placeholderTextColor: "#A3B5CD"
            color: "#F4F4F5"

            background: Rectangle {
                radius: 10
                color: "#17263B"
                border.color: "#415673"
            }

            onAccepted: password.forceActiveFocus()
        }

        TextField {
            id: password

            Layout.fillWidth: true
            Layout.preferredHeight: 44 * root.uiScale

            placeholderText: "Password"
            placeholderTextColor: "#A3B5CD"
            echoMode: TextInput.Password
            color: "#F4F4F5"

            background: Rectangle {
                radius: 10
                color: "#17263B"
                border.color: "#66D9E8"
            }

            onAccepted: root.authenticate()
        }

        ComboBox {
            id: sessions
            Layout.fillWidth: true
            Layout.preferredHeight: 42 * root.uiScale
            palette.base: "#17263B"
            palette.window: "#17263B"
            palette.button: "#17263B"
            palette.text: "#F1F5FA"
            palette.buttonText: "#F1F5FA"
            palette.highlight: "#217F90"
            palette.highlightedText: "#FFFFFF"
            model: sessionModel
            textRole: "name"
            currentIndex: sessionModel.lastIndex >= 0
                ? sessionModel.lastIndex : 0
        }

        Button {
            Layout.fillWidth: true
            Layout.preferredHeight: 44 * root.uiScale
            text: "Enter GhostOS"

            contentItem: Text {
                text: parent.text
                color: "#0B1220"
                font.bold: true
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
            }

            background: Rectangle {
                radius: 10
                color: parent.down ? "#35B6C9" :
                parent.hovered ? "#A5F3FC" : "#66D9E8"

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
        anchors.bottomMargin: 18 * root.uiScale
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

        text: "GhostOS 0.5.2 Alpha | Obsidian"
        color: "#A3B5CD"
        font.pixelSize: 12
    }
}
