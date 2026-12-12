import QtQuick

Question {
    title: Texts.troubleTitle
    body: Texts.finishFailedBody
    nextText: Texts.tryAgain
    onNext: setup.finish()
    otherText: Texts.restart
    onOther: setup.restart()
}
