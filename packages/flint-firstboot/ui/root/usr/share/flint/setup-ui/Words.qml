// Text on the screen, wrapped.
import QtQuick
import QtQuick.Layouts

Text {
    Layout.fillWidth: true
    color: Theme.text
    font.family: Theme.font
    font.pixelSize: Theme.normal
    lineHeight: 1.15
    wrapMode: Text.Wrap
    textFormat: Text.PlainText
    horizontalAlignment: Text.AlignLeft
    Accessible.role: Accessible.StaticText
    Accessible.name: text
}
