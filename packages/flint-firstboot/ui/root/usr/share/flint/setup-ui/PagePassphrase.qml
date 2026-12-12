import QtQuick

Question {
    id: page
    title: Texts.againTitle
    body: Texts.againBody
    start: field.input
    nextText: Texts.againButton
    nextEnabled: field.text !== ""
    onNext: setup.supplyPassword(field.text)

    AppField {
        id: field
        label: Texts.passwordField
        secret: true
        maximumLength: 129
        onAccepted: page.goOn()
    }
    Words {
        visible: page.setup.accessibility.capsLock
        text: Texts.capsLock
        color: Theme.warn
    }
    Words {
        text: Texts.tryName.arg(page.now.bootKeyboardName)
        color: Theme.dim
        font.pixelSize: Theme.small
    }
}
