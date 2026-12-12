// A question or settings on top of the screen. Esc closes it.
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Popup {
    id: panel
    property string title: ""
    property string body: ""
    property Item start: null
    default property alias content: inside.data

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(parent.width - 40, 620 * Math.sqrt(Theme.scale))
    padding: 28
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape
    onOpened: {
        (start || inside).forceActiveFocus()
        inside.Accessible.announce([title, body].filter(t => t !== "").join(" "))
    }
    background: Rectangle {
        radius: Theme.radius + 4
        color: Theme.background
        border.width: 1
        border.color: Theme.line
    }
    Overlay.modal: Rectangle { color: "#b0000000" }

    contentItem: ColumnLayout {
        id: inside
        spacing: Theme.gap
        Accessible.role: Accessible.Dialog
        Accessible.name: panel.title
        Accessible.description: panel.body
        Words {
            text: panel.title
            font.pixelSize: Math.round(Theme.title * 0.8)
            font.weight: Font.DemiBold
        }
        Words {
            visible: text !== ""
            text: panel.body
            color: Theme.dim
        }
    }
}
