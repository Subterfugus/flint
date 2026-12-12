import QtQuick

Question {
    id: page
    title: Texts.keyboardTitle
    body: Texts.keyboardBody
    fills: true
    start: list.start
    spinning: list.choices.length === 0
    nextEnabled: list.hit
    onNext: setup.chooseKeyboard(list.chosen)

    function preselect() {
        const all = list.choices
        if (all.length > 0 && !all.some(c => c.code === list.chosen))
            list.chosen = all.some(c => c.code === now.keyboard) ? now.keyboard : all[0].code
    }

    ChoiceList {
        id: list
        label: page.title
        choices: page.setup.keyboards
        keep: choice => every.checked || !choice.more
        onChoicesChanged: page.preselect()
        Component.onCompleted: page.preselect()
        onAccepted: page.goOn()
    }
    Words {
        readonly property string boot: list.chosen !== "" ? page.setup.bootKeyboardFor(list.chosen) : ""
        visible: boot !== ""
        text: Texts.keyboardBoot.arg(boot)
        color: Theme.dim
    }
    Words {
        visible: page.spinning
        text: Texts.keyboardLoading
        color: Theme.dim
    }
    Tick {
        id: every
        text: Texts.keyboardMore
    }
}
