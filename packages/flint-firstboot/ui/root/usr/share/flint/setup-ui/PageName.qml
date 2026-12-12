import QtQuick

Question {
    id: page
    title: Texts.nameTitle
    body: now.secured ? Texts.nameBodySecured : Texts.nameBody
    start: full.input
    // What Flint would call the account, until the person says otherwise.
    readonly property var guess: setup.nameFor(full.text)
    property bool own: now.userName !== "" && now.userName !== setup.nameFor(now.fullName).user
    nextEnabled: full.text.trim() !== "" && (!own || user.text !== "")
    onNext: setup.setName(full.text, own ? user.text : guess.user)

    AppField {
        id: full
        label: Texts.nameField
        maximumLength: 64
        Component.onCompleted: text = page.now.fullName
        onAccepted: page.goOn()
    }
    AppButton {
        visible: page.now.severalKeyboards
        property int layout: 0
        text: Texts.nameKeyboard
        onClicked: {
            layout = 1 - layout
            page.setup.set_layout(layout)
            full.input.forceActiveFocus()
        }
    }
    Words {
        visible: !page.own && full.text.trim() !== ""
        text: Texts.nameAccount.arg(page.guess.user)
        color: Theme.dim
    }
    AppButton {
        visible: !page.own && full.text.trim() !== ""
        quiet: true
        text: Texts.nameChange
        onClicked: {
            user.text = page.guess.user
            page.own = true
            page.setup.set_layout(0)
            user.input.forceActiveFocus()
        }
    }
    AppField {
        id: user
        visible: page.own
        label: Texts.nameUser
        maximumLength: 31
        Component.onCompleted: text = page.now.userName
        onAccepted: page.goOn()
    }
}
