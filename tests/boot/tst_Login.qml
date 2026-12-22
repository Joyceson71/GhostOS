// Mock SDDM; never authenticate against the host or issue real power requests.
import QtQuick
import QtTest

Item {
    id: harness
    width: 1280
    height: 720

    QtObject {
        id: sddm
        property bool canReboot: true
        property bool canPowerOff: true
        property int loginCalls: 0
        property string selectedUser: ""
        property int selectedSession: -1
        property bool passwordProvided: false
        property int rebootCalls: 0
        property int shutdownCalls: 0
        signal loginFailed()
        signal loginSucceeded()
        function login(user, password, session) {
            loginCalls++
            selectedUser = user
            selectedSession = session
            passwordProvided = password.length > 0
        }
        function reboot() { rebootCalls++ }
        function powerOff() { shutdownCalls++ }
    }

    QtObject {
        id: userModel
        property string lastUser: "fixture"
    }

    ListModel {
        id: sessionModel
        property int lastIndex: 0
        ListElement { name: "Luna OS" }
        ListElement { name: "Recovery desktop" }
    }

    Loader {
        id: loader
        width: harness.width
        height: harness.height
        source: "../../branding/sddm/ghostos/Main.qml"
    }

    TestCase {
        name: "LunaLogin"
        when: windowShown && loader.status === Loader.Ready

        function item(name) {
            return findChild(loader.item, name)
        }

        function init() {
            loader.active = false
            harness.width = 1280
            harness.height = 720
            userModel.lastUser = "fixture"
            sessionModel.clear()
            sessionModel.append({name: "Luna OS"})
            sessionModel.append({name: "Recovery desktop"})
            sessionModel.lastIndex = 0
            sddm.loginCalls = 0
            sddm.rebootCalls = 0
            sddm.shutdownCalls = 0
            sddm.canReboot = true
            sddm.canPowerOff = true
            loader.active = true
            tryCompare(loader, "status", Loader.Ready)
            wait(0)
        }

        function test_pendingAndRetry() {
            let user = item("username")
            let pass = item("password")
            let button = item("signIn")
            let sessions = item("sessions")
            verify(user !== null && pass !== null && button !== null)
            pass.text = "not-a-real-password"
            sessions.currentIndex = 1
            mouseClick(button)
            loader.item.authenticate()
            compare(sddm.loginCalls, 1)
            compare(sddm.selectedUser, "fixture")
            compare(sddm.selectedSession, 1)
            verify(sddm.passwordProvided)
            verify(loader.item.authenticationPending)
            verify(!button.enabled && !user.enabled && !pass.enabled)
            verify(!item("restart").enabled && !item("shutdown").enabled)
            sddm.loginFailed()
            tryCompare(loader.item, "authenticationPending", false)
            compare(pass.text, "")
            verify(button.enabled)
            pass.text = "mock-retry"
            pass.forceActiveFocus()
            tryVerify(function() { return pass.activeFocus })
            keyClick(Qt.Key_Return)
            compare(sddm.loginCalls, 2)
            sddm.loginSucceeded()
            compare(pass.text, "")
            verify(loader.item.authenticationPending)
            compare(item("loginStatus").text, "Signing in…")
        }

        function test_invalidCredentialsAndSession() {
            let user = item("username")
            let sessions = item("sessions")
            user.text = " "
            verify(!item("signIn").enabled)
            loader.item.authenticate()
            compare(sddm.loginCalls, 0)
            user.text = "fixture"
            sessionModel.clear()
            tryCompare(sessions, "count", 0)
            verify(!item("signIn").enabled)
            loader.item.authenticate()
            compare(sddm.loginCalls, 0)
            compare(item("loginStatus").text, "No desktop session available.")
        }

        function test_powerCapability() {
            sddm.canPowerOff = false
            sddm.canReboot = false
            verify(!item("restart").enabled && !item("shutdown").enabled)
            compare(sddm.rebootCalls, 0)
            compare(sddm.shutdownCalls, 0)
        }

        function test_layoutSizes() {
            for (let dimensions of [[640,480], [800,600], [1280,720], [1920,1080], [360,640], [800,360]]) {
                harness.width = dimensions[0]
                harness.height = dimensions[1]
                wait(30)
                let scroll = item("loginScroll")
                let form = item("loginForm")
                verify(scroll.x >= 0 && scroll.x + scroll.width <= harness.width, "Scroll horizontal bounds " + dimensions)
                verify(form.x >= 0 && form.x + form.width <= scroll.width, "Form horizontal bounds " + dimensions)
                verify(form.y >= 0 && form.y + form.height <= scroll.contentHeight + 1, "Form vertical bounds " + dimensions)
                verify(scroll.contentHeight >= scroll.height)
                let power = item("shutdown")
                loader.item.ensureVisible(power)
                let bottom = power.mapToItem(scroll.contentItem, 0, power.height).y
                verify(bottom <= scroll.contentY + scroll.height + 1, "Power control must scroll into view " + dimensions)
            }
        }
    }
}
