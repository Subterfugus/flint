pragma ComponentBehavior: Bound

// A small drawing of the desktop in one of the two looks, to choose it.
import QtQuick
import QtQuick.Layouts

Rectangle {
    id: card
    property string name: ""
    property bool light: false
    property bool checked: false
    signal chosen()
    signal taken()

    Layout.fillWidth: true
    Layout.maximumWidth: 360
    implicitHeight: width * 0.62 + Theme.control
    radius: Theme.radius
    color: Theme.surface
    border.width: checked ? 4 : 1
    border.color: checked ? Theme.accent : Theme.line
    activeFocusOnTab: true
    Accessible.role: Accessible.RadioButton
    Accessible.name: name
    Accessible.checkable: true
    Accessible.checked: checked
    Accessible.focusable: true
    Accessible.onPressAction: chosen()
    onActiveFocusChanged: if (activeFocus) chosen()
    Keys.onSpacePressed: chosen()
    Keys.onReturnPressed: taken()
    Keys.onEnterPressed: taken()

    Rectangle {
        anchors.fill: parent
        anchors.margins: -5
        radius: Theme.radius + 5
        visible: card.activeFocus
        color: "transparent"
        border.width: 2
        border.color: Theme.text
    }
    Rectangle {
        id: desktop
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: 12
        height: width * 0.58
        radius: 6
        color: card.light ? "#d9cfc7" : "#141210"
        Rectangle {                     // a window
            x: parent.width * 0.16
            y: parent.height * 0.14
            width: parent.width * 0.6
            height: parent.height * 0.56
            radius: 4
            color: card.light ? "#f2efec" : "#211e1c"
            Column {
                anchors.fill: parent
                anchors.margins: parent.height * 0.12
                spacing: parent.height * 0.1
                Repeater {
                    model: [0.5, 0.9, 0.75]
                    Rectangle {
                        required property real modelData
                        width: parent.width * modelData
                        height: desktop.height * 0.06
                        radius: height / 2
                        color: card.light ? "#675e57" : "#c9bfb8"
                    }
                }
            }
        }
        Rectangle {                     // the taskbar
            anchors.bottom: parent.bottom
            width: parent.width
            height: parent.height * 0.13
            color: card.light ? "#ffffff" : "#1a1816"
            Rectangle {
                anchors.centerIn: parent
                width: parent.height * 0.6
                height: width
                radius: 3
                color: card.light ? "#c2410c" : "#f26b3a"
            }
        }
    }
    Words {
        anchors.top: desktop.bottom
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        text: (card.checked ? "✓  " : "") + card.name
        font.weight: card.checked ? Font.DemiBold : Font.Normal
        Accessible.ignored: true
    }
    MouseArea {
        anchors.fill: parent
        onClicked: card.forceActiveFocus()
    }
}
