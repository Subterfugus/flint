// "Shut down now?" and "Restart now?"
import QtQuick
import QtQuick.Layouts

Panel {
    id: panel
    required property var setup
    property bool restarting: false
    title: restarting ? Texts.restartTitle : Texts.shutDownTitle
    body: setup.state.early ? Texts.powerBodyEarly : Texts.powerBody
    start: yes

    RowLayout {
        Layout.alignment: Qt.AlignRight
        spacing: 12
        AppButton {
            text: Texts.cancel
            onClicked: panel.close()
        }
        AppButton {
            id: yes
            primary: true
            text: panel.restarting ? Texts.restart : Texts.shutDown
            onClicked: {
                panel.close()
                if (panel.restarting)
                    panel.setup.restart()
                else
                    panel.setup.powerOff()
            }
        }
    }
}
