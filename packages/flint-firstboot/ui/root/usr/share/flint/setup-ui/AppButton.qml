// A big button. `primary`: the one to press if in doubt. `quiet`: no frame.
import QtQuick
import QtQuick.Controls.Basic

Button {
    id: button
    property bool primary: false
    property bool quiet: false

    implicitHeight: Theme.control
    leftPadding: quiet ? 12 : 24
    rightPadding: leftPadding
    focusPolicy: Qt.StrongFocus
    hoverEnabled: true
    font.family: Theme.font
    font.pixelSize: quiet ? Theme.small : Theme.normal
    font.weight: primary ? Font.DemiBold : Font.Normal
    opacity: enabled ? 1.0 : 0.45
    Accessible.name: text
    Accessible.onPressAction: button.clicked()
    // (The space bar works by itself.)
    Keys.onReturnPressed: button.clicked()
    Keys.onEnterPressed: button.clicked()

    contentItem: Text {
        text: button.text
        font: button.font
        color: button.primary ? Theme.accentText : Theme.text
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    background: Rectangle {
        radius: Theme.radius
        color: button.primary ? Theme.accent : button.quiet ? "transparent" : Theme.raised
        border.width: button.quiet || button.primary ? 0 : 1
        border.color: Theme.line
        Rectangle {
            anchors.fill: parent
            radius: Theme.radius
            color: button.primary ? "#000000" : Theme.text
            opacity: button.down ? 0.2 : button.hovered ? 0.1 : 0
        }
        Rectangle {                     // here is the keyboard
            anchors.fill: parent
            anchors.margins: -4
            radius: Theme.radius + 4
            visible: button.activeFocus
            color: "transparent"
            border.width: 2
            border.color: Theme.text
        }
    }
}
