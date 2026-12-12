import QtQuick

Question {
    id: page
    title: Texts.languageTitle
    body: Texts.languageBody
    fills: true
    start: list.start
    nextEnabled: list.hit
    onNext: setup.chooseLanguage(list.chosen)

    ChoiceList {
        id: list
        label: page.title
        choices: page.setup.languages
        chosen: page.now.language || "en"
        detail: choice => choice.english + (choice.partly && choice.code === list.chosen
                                            ? (choice.english ? ". " : "") + Texts.languagePartly : "")
        onAccepted: page.goOn()
        onChosenChanged: if (chosen !== (page.now.language || "en")) hint.stop()
    }
    Timer {
        // Someone who can't see the screen has to learn that it can speak.
        id: hint
        interval: 20000
        running: true
        onTriggered: page.setup.say(Texts.readerHint)
    }
}
