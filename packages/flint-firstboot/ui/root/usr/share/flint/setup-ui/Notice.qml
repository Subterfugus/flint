// A framed remark, with an optional button.
import QtQuick
import QtQuick.Layouts

Rectangle {
    id: notice
    property string title: ""
    property string body: ""
    property string button: ""
    signal pressed()

    Layout.fillWidth: true
    implicitHeight: inside.implicitHeight + 32
    radius: Theme.radius
    color: Theme.surface
    border.width: 1
    border.color: Theme.warn

    ColumnLayout {
        id: inside
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 16
        spacing: 10
        Words {
            visible: text !== ""
            text: notice.title
            font.weight: Font.DemiBold
        }
        Words {
            text: notice.body
            color: Theme.dim
        }
        AppButton {
            visible: notice.button !== ""
            text: notice.button
            onClicked: notice.pressed()
        }
    }
}
