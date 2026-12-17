import QtQuick

Question {
    id: page
    title: Texts.restartNeededTitle
    body: Texts.restartNeededBody
    nextText: Texts.restart
    onNext: setup.restart()

    AidsNote { setup: page.setup }
    WindowsNote { now: page.now }
}
