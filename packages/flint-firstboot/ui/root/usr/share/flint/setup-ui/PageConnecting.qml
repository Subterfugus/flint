import QtQuick

Question {
    title: Texts.connectingTitle
    body: now.lost ? Texts.lostBody : Texts.connectingBody
    spinning: true
    nextText: now.lost ? Texts.restart : ""
    onNext: setup.restart()
}
