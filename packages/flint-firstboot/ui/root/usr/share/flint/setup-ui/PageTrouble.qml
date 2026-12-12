import QtQuick

Question {
    title: Texts.troubleTitle
    body: now.error === "grow" ? Texts.troubleGrow : now.error === "boot-partition" ? Texts.troubleBoot : Texts.troubleSecure
    nextText: Texts.tryAgain
    onNext: setup.tryAgain()
    otherText: Texts.restart
    onOther: setup.restart()
}
