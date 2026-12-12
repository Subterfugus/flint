import QtQuick

Question {
    readonly property bool restarting: setup.progress.stage === "restart"
    title: restarting ? Texts.restartingTitle : Texts.finishingTitle
    body: restarting ? Texts.restartingBody : Texts.finishingBody
    nextText: ""
    spinning: true
}
