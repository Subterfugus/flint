import QtQuick
import QtQuick.Layouts

Question {
    id: page
    title: Texts.privacyTitle
    body: Texts.privacyBody
    nextText: Texts.privacyButton
    onNext: setup.privacyRead()

    Repeater {
        model: Texts.privacyPoints
        RowLayout {
            id: point
            required property string modelData
            Layout.fillWidth: true
            spacing: 14
            Rectangle {
                Layout.alignment: Qt.AlignTop
                Layout.topMargin: Theme.normal * 0.45
                implicitWidth: 8
                implicitHeight: 8
                radius: 4
                color: Theme.accent
            }
            Words { text: point.modelData }
        }
    }
}
