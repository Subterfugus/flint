// The line at the top while the stick is being secured: what is going on, how far
// it is and how long it still takes.
import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: line
    required property var setup
    // Leave room for a whole choice at large text sizes on short screens.
    property bool compact: false
    readonly property var now: setup.state
    readonly property var progress: setup.progress

    readonly property string words: {
        switch (progress.id) {
        case "securing": {
            const what = now.interrupted ? Texts.securingAgain : Texts.securing
            const left = progress.seconds >= 0 ? Texts.timeLeft(progress.seconds)
                : now.interrupted ? "" : now.slowPort ? Texts.guessSlow : Texts.guess
            return what + (progress.percent >= 0 ? ": " + progress.percent + "%" : "") + (left !== "" ? ", " + left : "")
        }
        case "securing-end": return Texts.securingEnd
        case "checking": return Texts.securingChecking
        case "testing-stick": return Texts.securingTesting
        case "growing": return Texts.securingGrowing
        case "secured": return Texts.secured
        default: return Texts.securingStarting
        }
    }
    // Read out when something changes, but not every second.
    readonly property int tenth: Math.floor(progress.percent / 10)
    onTenthChanged: line.Accessible.announce(words)

    spacing: 6
    Accessible.role: Accessible.ProgressBar
    Accessible.name: words

    Words {
        text: line.words
        font.pixelSize: line.compact ? Theme.small : Theme.normal
        font.weight: Font.DemiBold
        Accessible.ignored: true
    }
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: 10
        radius: 5
        color: Theme.raised
        border.width: 1
        border.color: Theme.line
        clip: true
        Rectangle {
            visible: line.progress.percent >= 0
            width: parent.width * Math.max(0.02, line.progress.percent / 100)
            height: parent.height
            radius: 5
            color: Theme.accent
        }
        Rectangle {                     // no number: something moves (cheaply: twice a second)
            id: runner
            visible: line.progress.percent < 0
            width: parent.width / 8
            height: parent.height
            radius: 5
            color: Theme.accent
            Timer {
                interval: 500
                repeat: true
                running: runner.visible
                onTriggered: runner.x = (runner.x + runner.width) % runner.parent.width
            }
        }
    }
    Words {
        visible: line.progress.id !== "secured" && !line.compact
        text: Texts.pullIsSafe
        color: Theme.dim
        font.pixelSize: Theme.small
    }
}
