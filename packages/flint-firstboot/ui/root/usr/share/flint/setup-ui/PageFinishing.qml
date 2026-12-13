import QtQuick

Question {
    id: page
    readonly property bool restarting: setup.progress.stage === "restart"
    title: restarting ? Texts.restartingTitle : Texts.finishingTitle
    body: restarting ? Texts.restartingBody : Texts.finishingBody
    nextText: ""
    spinning: true

    WindowsNote { now: page.now }
}
