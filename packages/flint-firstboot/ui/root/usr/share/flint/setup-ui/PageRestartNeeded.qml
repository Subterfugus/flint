import QtQuick

Question {
    title: Texts.restartNeededTitle
    body: Texts.restartNeededBody
    nextText: Texts.restart
    onNext: setup.restart()
}
