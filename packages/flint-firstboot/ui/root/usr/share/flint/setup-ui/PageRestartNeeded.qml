import QtQuick

Question {
    id: page
    title: Texts.restartNeededTitle
    body: Texts.restartNeededBody
    nextText: Texts.restart
    onNext: setup.restart()

    WindowsNote { now: page.now }
}
