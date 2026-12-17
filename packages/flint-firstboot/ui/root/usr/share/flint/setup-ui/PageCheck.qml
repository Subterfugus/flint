import QtQuick

Question {
    id: page
    title: Texts.checkTitle
    body: Texts.checkBody
    nextText: Texts.checkButton
    onNext: setup.restartNow()

    AidsNote { setup: page.setup }
    Notice {
        visible: page.now.slowPort && !page.now.slowStick
        title: Texts.slowPortTitle
        body: Texts.slowPortBody
        button: Texts.slowPortButton
        onPressed: page.setup.powerOff()
    }
    Notice {
        visible: page.now.slowPort && page.now.slowStick
        title: Texts.slowStickTitle
        body: Texts.slowStickBody
    }
    WindowsNote { now: page.now }
}
