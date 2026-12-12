import QtQuick

Question {
    title: Texts.damagedTitle
    body: Texts.damagedBody
    nextText: Texts.shutDown
    onNext: setup.powerOff()
}
