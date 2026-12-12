// A long list to choose from, with a box to search it. The arrow keys move the
// mark, from the box too; Enter takes the marked line.
//
// `choices`: [{code, name, search, ...}]. `chosen`: the code of the marked line.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

ColumnLayout {
    id: root
    property var choices: []
    property string chosen: ""
    property string label: ""
    property var detail: choice => choice.english || ""     // the second, dim part of a line
    property var keep: choice => true                       // false: only shown when searched for
    readonly property Item start: searchField.input
    readonly property bool hit: shown.some(c => c.code === chosen)
    signal accepted()

    readonly property var shown: {
        const wanted = searchField.text.trim().toLowerCase()
        if (wanted === "")
            return choices.filter(c => keep(c) || c.code === chosen)
        // What starts with these letters comes first.
        const hits = choices.filter(c => c.search.includes(wanted))
        return hits.filter(c => c.search.startsWith(wanted)).concat(hits.filter(c => !c.search.startsWith(wanted)))
    }

    function mark(index: int) {
        if (index >= 0 && index < shown.length) {
            chosen = shown[index].code
            if (index !== list.currentIndex)
                place(ListView.Contain)
            // With the keyboard in the search box, nothing else says it.
            if (searchField.input.activeFocus)
                list.Accessible.announce(shown[index].name)
        }
    }
    function place(where: int) {
        list.currentIndex = shown.findIndex(c => c.code === chosen)
        if (list.currentIndex >= 0)
            list.positionViewAtIndex(list.currentIndex, where)
    }
    function take() {
        if (hit)
            accepted()
    }
    onShownChanged: Qt.callLater(place, ListView.Center)
    Component.onCompleted: Qt.callLater(place, ListView.Center)

    Layout.fillWidth: true
    Layout.fillHeight: true
    spacing: 8

    AppField {
        id: searchField
        label: Texts.search
        note: root.label
        onAccepted: root.take()
        // Typing marks the best hit, so that Enter takes it.
        onTextChanged: if (text.trim() !== "") Qt.callLater(root.mark, 0)
        input.Keys.onDownPressed: root.mark(list.currentIndex + 1)
        input.Keys.onUpPressed: root.mark(list.currentIndex - 1)
    }

    Rectangle {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 3 * Theme.control
        radius: Theme.radius
        color: Theme.surface
        border.width: list.activeFocus ? 2 : 1
        border.color: list.activeFocus ? Theme.accent : Theme.line

        ListView {
            id: list
            anchors.fill: parent
            anchors.margins: 5
            clip: true
            model: root.shown
            activeFocusOnTab: true
            boundsBehavior: Flickable.StopAtBounds
            highlightMoveDuration: 0
            keyNavigationEnabled: false
            Accessible.role: Accessible.List
            Accessible.name: root.label
            Keys.onDownPressed: root.mark(currentIndex + 1)
            Keys.onUpPressed: root.mark(currentIndex - 1)
            Keys.onReturnPressed: root.take()
            Keys.onEnterPressed: root.take()
            ScrollBar.vertical: ScrollBar {
                policy: list.contentHeight > list.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
                width: 12
            }

            delegate: Rectangle {
                id: line
                required property var modelData
                required property int index
                readonly property bool marked: modelData.code === root.chosen
                width: ListView.view.width - 16
                height: Theme.control - 4
                radius: Theme.radius - 4
                color: marked ? Theme.accent : area.containsMouse ? Theme.raised : "transparent"
                Accessible.role: Accessible.ListItem
                Accessible.name: first.text + (second.text !== "" ? ", " + second.text : "")
                Accessible.selectable: true
                Accessible.selected: marked
                Accessible.focusable: true
                Accessible.focused: marked && list.activeFocus
                Accessible.onPressAction: root.mark(index)

                Text {
                    id: first
                    anchors.left: parent.left
                    anchors.leftMargin: 12
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.min(implicitWidth, parent.width - 24)
                    elide: Text.ElideRight
                    text: line.modelData.name
                    textFormat: Text.PlainText
                    color: line.marked ? Theme.accentText : Theme.text
                    font.family: Theme.font
                    font.pixelSize: Theme.normal
                    Accessible.ignored: true
                }
                Text {
                    id: second
                    anchors.left: first.right
                    anchors.leftMargin: 14
                    anchors.right: parent.right
                    anchors.rightMargin: 12
                    anchors.verticalCenter: parent.verticalCenter
                    elide: Text.ElideRight
                    text: root.detail(line.modelData)
                    textFormat: Text.PlainText
                    color: line.marked ? Theme.accentText : Theme.dim
                    font.family: Theme.font
                    font.pixelSize: Theme.small
                    Accessible.ignored: true
                }
                MouseArea {
                    id: area
                    anchors.fill: parent
                    hoverEnabled: true
                    onClicked: root.mark(line.index)
                    onDoubleClicked: root.take()
                }
            }
        }
        Words {
            anchors.centerIn: parent
            width: parent.width - 40
            horizontalAlignment: Text.AlignHCenter
            visible: list.count === 0 && root.choices.length > 0
            text: Texts.nothingFound
            color: Theme.dim
        }
    }
}
