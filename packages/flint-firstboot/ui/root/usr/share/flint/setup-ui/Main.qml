// The window of first setup: the line about securing at the top, one screen in the
// middle, accessibility and power at the bottom. Which screen it is comes from
// flint-setup-ui (setup.state.page); how each looks is in Page*.qml.
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

ApplicationWindow {
    id: window
    required property var setup
    readonly property var now: setup.state
    readonly property var access: setup.accessibility

    width: 1280
    height: 800
    visible: true
    visibility: Window.FullScreen
    title: Texts.windowTitle
    color: Theme.background
    onClosing: close => close.accepted = false

    Binding { target: Theme; property: "contrast"; value: window.access.contrast }
    Binding { target: Theme; property: "textSize"; value: window.access.text }

    readonly property var pages: ({
        "connecting": "PageConnecting.qml", "language": "PageLanguage.qml", "country": "PageCountry.qml",
        "keyboard": "PageKeyboard.qml", "try-keyboard": "PageTryKeyboard.qml", "password": "PagePassword.qml",
        "check": "PageCheck.qml", "getting-ready": "PageGettingReady.qml", "restart-needed": "PageRestartNeeded.qml",
        "proof-failed": "PageProofFailed.qml", "name": "PageName.qml", "place": "PagePlace.qml",
        "look": "PageLook.qml", "privacy": "PagePrivacy.qml", "waiting": "PageWaiting.qml",
        "passphrase": "PagePassphrase.qml", "trouble": "PageTrouble.qml", "fake-stick": "PageFakeStick.qml",
        "all-set": "PageAllSet.qml", "finishing": "PageFinishing.qml", "finish-failed": "PageFinishFailed.qml",
        "damaged": "PageDamaged.qml"
    })
    readonly property var steps: ({
        "language": 1, "country": 2, "keyboard": 3, "try-keyboard": 3, "password": 4, "check": 5,
        "getting-ready": 5, "restart-needed": 5, "proof-failed": 5, "name": 6, "place": 6, "look": 6, "privacy": 6,
        "waiting": 6
    })

    readonly property string page: now.page
    onPageChanged: show()
    Component.onCompleted: show()
    function show() {
        if (screen.shown === page)
            return
        screen.shown = page
        power.close()
        screen.setSource(pages[page], { "setup": setup })
    }

    // Like Windows' own keys for its screen reader, and KDE's.
    Shortcut {
        sequences: ["Ctrl+Meta+Return", "Ctrl+Meta+Enter", "Meta+Alt+S"]
        context: Qt.ApplicationShortcut
        onActivated: window.setup.toggleReader()
    }

    ColumnLayout {
        id: frame
        anchors.top: parent.top
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.topMargin: window.height > 700 ? 40 : 18
        width: Math.min(window.width - 48, 820 * Math.sqrt(Theme.scale))
        height: window.height - anchors.topMargin - 16 - (touch.item ? (touch.item as TouchKeyboard).room : 0)
        spacing: window.height > 700 ? 24 : 12

        SecuringLine {
            Layout.fillWidth: true
            Layout.leftMargin: 6
            Layout.rightMargin: 6
            compact: window.page === "look" && window.height < 490 * Theme.scale
            visible: window.now.securing && window.page !== "trouble"
            setup: window.setup
        }
        Loader {
            id: screen
            property string shown: ""
            Layout.fillWidth: true
            Layout.fillHeight: true
            focus: true
            onLoaded: (item as Question).begin()
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 4
            AppButton {
                quiet: true
                text: Texts.access
                onClicked: accessPanel.open()
            }
            Item { Layout.fillWidth: true }
            Words {
                readonly property int step: window.steps[window.page] || 0
                Layout.fillWidth: false
                visible: step > 0
                text: Texts.step.arg(step).arg(6)
                color: Theme.dim
                font.pixelSize: Theme.small
            }
            Item { Layout.fillWidth: true }
            AppButton {
                quiet: true
                text: Texts.restart
                onClicked: {
                    power.restarting = true
                    power.open()
                }
            }
            AppButton {
                quiet: true
                text: Texts.shutDown
                onClicked: {
                    power.restarting = false
                    power.open()
                }
            }
        }
    }

    AccessPanel {
        id: accessPanel
        setup: window.setup
    }
    PowerPanel {
        id: power
        setup: window.setup
    }
    Loader {
        id: touch
        active: window.access.touchKeyboard
        source: "TouchKeyboard.qml"
        width: window.width
        parent: Overlay.overlay         // also above the panels
        onLoaded: item.width = Qt.binding(() => window.width)
        z: 10
    }
}
