import QtQuick

Question {
    id: page
    title: now.fullName !== "" ? Texts.allSetTitleName.arg(now.fullName) : Texts.allSetTitle
    body: Texts.allSetBody
    nextText: Texts.allSetButton
    onNext: setup.finish()
    otherText: Texts.waitingChange
    onOther: setup.changeAnswers()

    Words {
        visible: page.setup.accessibility.reader
        text: Texts.allSetReader
    }
}
