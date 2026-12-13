import QtQuick

Question {
    title: Texts.troubleTitle
    body: Texts.finishFailedBody + (now.keepsFailing ? "\n\n" + Texts.troubleAgain : "")
    nextText: Texts.tryAgain
    onNext: setup.finish()
    otherText: Texts.restart
    onOther: setup.restart()
}
