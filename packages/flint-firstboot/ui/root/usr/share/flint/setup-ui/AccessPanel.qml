// What makes these screens easier to see, hear and use.
import QtQuick
import QtQuick.Layouts

Panel {
    id: panel
    required property var setup
    readonly property var access: setup.accessibility
    title: Texts.accessTitle
    start: firstSize

    Words { text: Texts.textSize }
    RowLayout {
        spacing: 12
        AppButton {
            id: firstSize
            text: Texts.textNormal
            primary: panel.access.text === 0
            onClicked: panel.setup.setTextSize(0)
        }
        AppButton {
            text: Texts.textLarge
            primary: panel.access.text === 1
            onClicked: panel.setup.setTextSize(1)
        }
        AppButton {
            text: Texts.textLargest
            primary: panel.access.text === 2
            onClicked: panel.setup.setTextSize(2)
        }
    }
    Tick {
        text: Texts.highContrast
        checked: panel.access.contrast
        onToggled: panel.setup.setContrast(checked)
    }
    Tick {
        text: Texts.screenReader
        checked: panel.access.reader
        onToggled: panel.setup.setReader(checked)
    }
    Words {
        text: Texts.screenReaderKeys
        color: Theme.dim
        font.pixelSize: Theme.small
    }
    Tick {
        text: Texts.touchKeyboard
        checked: panel.access.touchKeyboard
        onToggled: panel.setup.setTouchKeyboard(checked)
    }
    Words {
        text: Texts.touchKeyboardNote
        color: Theme.dim
        font.pixelSize: Theme.small
    }
    AppButton {
        Layout.alignment: Qt.AlignRight
        text: Texts.close
        onClicked: panel.close()
    }
}
