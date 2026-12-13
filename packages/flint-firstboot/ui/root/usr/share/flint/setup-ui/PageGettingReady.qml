import QtQuick

Question {
    id: page
    readonly property bool restarting: setup.progress.stage === "restart"
    title: restarting ? Texts.restartingTitle : Texts.preparingTitle
    body: restarting ? Texts.restartingBody : Texts.preparingBody
    nextText: ""

    WindowsNote { now: page.now }
}
