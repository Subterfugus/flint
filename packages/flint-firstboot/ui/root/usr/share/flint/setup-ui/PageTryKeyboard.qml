import QtQuick

Question {
    id: page
    title: Texts.tryTitle
    body: Texts.tryBody
    start: field.input
    nextText: Texts.tryYes
    onNext: setup.keyboardIsRight()
    otherText: Texts.tryNo
    onOther: setup.back()

    AppField {
        id: field
        label: Texts.tryField
        onAccepted: page.goOn()
    }
    Words {
        text: Texts.tryName.arg(page.now.keyboardName)
        color: Theme.dim
    }
    AppButton {
        visible: page.now.severalKeyboards
        property int layout: 0
        text: Texts.nameKeyboard
        onClicked: {
            layout = 1 - layout
            page.setup.set_layout(layout)
            field.input.forceActiveFocus()
        }
    }
}
