// The frame of every screen: one question at the top, what belongs to it in the
// middle (it scrolls if it has to), the buttons at the bottom.
//
// A screen puts its things in here and sets `start` to what the keyboard should be
// on first. `fills`: the middle uses all the room there is (for lists).
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

FocusScope {
    id: page
    required property var setup
    readonly property var now: setup.state
    property string title: ""
    property bool showTitle: true       // still announced when the section headings suffice
    property string body: ""
    property string nextText: Texts.next        // "": no such button
    property bool nextEnabled: true
    property string otherText: ""               // a second way, left of "Next"
    property Item start: null
    property bool fills: false
    property bool spinning: false
    default property alias content: middle.data
    signal next()
    signal other()

    readonly property string problemText: Texts.problem(now.problem)

    // Called by Main.qml when the screen is shown.
    function begin() {
        const first = start && start.visible && start.enabled ? start
            : nextButton.visible && nextButton.enabled ? nextButton : page
        first.forceActiveFocus()
        speakLater.restart()
    }
    function goOn() {
        if (nextButton.visible && nextButton.enabled)
            page.next()
    }
    onProblemTextChanged: if (problemText !== "") page.Accessible.announce(problemText, Accessible.Assertive)

    Accessible.role: Accessible.Pane
    Accessible.name: title
    Accessible.description: body

    Timer {
        // For the screen reader: the new question, after it has read what has the keyboard.
        id: speakLater
        interval: 300
        onTriggered: page.Accessible.announce([page.title, page.body, page.problemText].filter(t => t !== "").join(" "))
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: Theme.gap

        Words {
            Layout.leftMargin: 6
            visible: page.showTitle
            text: page.title
            font.pixelSize: Theme.title
            font.weight: Font.DemiBold
            Accessible.role: Accessible.Heading
        }
        Flickable {
            id: flick
            readonly property bool scrolls: contentHeight > height + 1
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: width
            contentHeight: page.fills ? Math.max(height, middle.implicitHeight + 12) : middle.implicitHeight + 12
            interactive: scrolls
            boundsBehavior: Flickable.StopAtBounds
            clip: scrolls
            ScrollBar.vertical: ScrollBar {
                policy: flick.scrolls ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
            }
            // Keep what has the keyboard in sight.
            readonly property Item busyItem: page.Window.activeFocusItem
            onBusyItemChanged: {
                let up = busyItem
                while (up && up !== middle)
                    up = up.parent
                if (!up || !scrolls)
                    return
                const y = busyItem.mapToItem(middle, 0, 0).y
                if (y < contentY)
                    contentY = Math.max(0, y - (page.showTitle ? 30 : Theme.control))
                else if (y + busyItem.height > contentY + height)
                    contentY = Math.min(contentHeight - height, y + busyItem.height + 30 - height)
            }
            ColumnLayout {
                id: middle
                // (6 to the sides: room for the frame around what has the keyboard.)
                x: 6
                width: flick.width - 12 - (flick.scrolls ? 14 : 0)
                height: page.fills ? Math.max(flick.height, implicitHeight) : implicitHeight
                spacing: Theme.gap
                Words {
                    visible: text !== ""
                    text: page.body
                    color: Theme.dim
                }
            }
        }
        Words {
            Layout.leftMargin: 6
            visible: text !== ""
            text: page.problemText
            color: Theme.bad
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.margins: 6
            spacing: 12
            AppButton {
                visible: page.now.canGoBack
                enabled: !page.now.busy
                text: Texts.back
                onClicked: page.setup.back()
            }
            BusyIndicator {
                visible: page.now.busy || page.spinning
                running: visible
                implicitHeight: Theme.control
                implicitWidth: Theme.control
                palette.dark: Theme.accent
                Accessible.ignored: true
            }
            Item { Layout.fillWidth: true }
            AppButton {
                visible: page.otherText !== ""
                enabled: !page.now.busy
                text: page.otherText
                onClicked: page.other()
            }
            AppButton {
                id: nextButton
                visible: page.nextText !== ""
                enabled: page.nextEnabled && !page.now.busy
                primary: true
                text: page.now.busy ? Texts.oneMoment : page.nextText
                onClicked: page.goOn()
            }
        }
    }
}
