import QtQuick

Question {
    id: page
    title: Texts.waitingTitle
    body: Texts.waitingBody
    nextText: ""
    otherText: Texts.waitingChange
    onOther: setup.changeAnswers()

    Words {
        visible: page.now.slowPort && !page.now.slowStick
        text: Texts.waitingSlow
        color: Theme.dim
    }
    Words {
        text: Texts.waitingSlowly
        color: Theme.dim
    }
}
