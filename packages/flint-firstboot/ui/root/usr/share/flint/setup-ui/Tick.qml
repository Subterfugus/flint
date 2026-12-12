// A box to tick, with its name.
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

CheckBox {
    id: tick
    Layout.fillWidth: true
    implicitHeight: Theme.control
    focusPolicy: Qt.StrongFocus
    font.family: Theme.font
    font.pixelSize: Theme.normal
    Accessible.name: text

    indicator: Rectangle {
        x: 6
        anchors.verticalCenter: parent.verticalCenter
        width: Math.round(Theme.control * 0.55)
        height: width
        radius: 5
        color: tick.checked ? Theme.accent : Theme.surface
        border.width: tick.activeFocus ? 2 : 1
        border.color: tick.activeFocus ? Theme.text : Theme.line
        Text {
            anchors.centerIn: parent
            visible: tick.checked
            text: "✓"
            color: Theme.accentText
            font.pixelSize: parent.height * 0.8
            font.weight: Font.Bold
            Accessible.ignored: true
        }
    }
    contentItem: Text {
        leftPadding: tick.indicator.width + 18
        text: tick.text
        font: tick.font
        color: Theme.text
        verticalAlignment: Text.AlignVCenter
        wrapMode: Text.Wrap
    }
}
