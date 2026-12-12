// A line to type in, with its name above it.
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

ColumnLayout {
    id: field
    property alias text: input.text
    property alias input: input
    property string label: ""
    property string note: ""            // read out together with the label
    property bool secret: false         // a password: dots, and a "Show" button
    property bool shown: false
    property bool typedAtStart: false   // will be typed at start-up, where the number pad doesn't work
    property int maximumLength: 256
    signal accepted()
    signal numberPadUsed()

    Layout.fillWidth: true
    spacing: 6

    Words {
        text: field.label
        visible: text !== ""
        font.pixelSize: Theme.small
        color: Theme.dim
        Accessible.ignored: true        // the line itself says it
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: 8

        TextField {
            id: input
            Layout.fillWidth: true
            implicitHeight: Theme.control
            leftPadding: 14
            rightPadding: 14
            maximumLength: field.maximumLength
            echoMode: field.secret && !field.shown ? TextInput.Password : TextInput.Normal
            passwordCharacter: "•"
            inputMethodHints: field.secret
                ? Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase : Qt.ImhNoPredictiveText
            color: Theme.text
            selectionColor: Theme.accent
            selectedTextColor: Theme.accentText
            selectByMouse: true
            font.family: Theme.font
            font.pixelSize: Theme.normal
            Accessible.name: field.label
            Accessible.description: field.note
            background: Rectangle {
                radius: Theme.radius
                color: Theme.surface
                border.width: input.activeFocus ? 2 : 1
                border.color: input.activeFocus ? Theme.accent : Theme.line
            }
            onAccepted: field.accepted()
            Keys.onPressed: event => {
                if (field.typedAtStart && (event.modifiers & Qt.KeypadModifier) && event.text !== ""
                        && event.key !== Qt.Key_Enter && event.key !== Qt.Key_Return) {
                    field.numberPadUsed()
                    event.accepted = true
                }
            }
        }
        AppButton {
            visible: field.secret
            text: field.shown ? Texts.passwordHide : Texts.passwordShow
            Accessible.name: text + ": " + field.label
            onClicked: field.shown = !field.shown
        }
    }
}
