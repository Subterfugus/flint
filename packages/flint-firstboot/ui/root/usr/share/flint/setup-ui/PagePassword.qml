import QtQuick
import QtQuick.Layouts

Question {
    id: page
    title: Texts.passwordTitle
    body: Texts.passwordBody
    start: first.input
    readonly property var verdict: setup.judge(first.text)
    readonly property bool same: first.text === second.text
    nextEnabled: verdict.ok && same
    onNext: setup.choosePassword(first.text)

    Words {
        visible: page.now.again && page.now.problem === ""
        text: Texts.passwordAgainNeeded
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: 8
        AppField {
            id: first
            label: Texts.passwordField
            note: Texts.passwordBody
            secret: true
            typedAtStart: true
            maximumLength: 129          // one more than allowed, so that "too long" is said
            onNumberPadUsed: numberPad.restart()
            onAccepted: second.input.forceActiveFocus()
        }
        AppButton {
            property bool used: false
            Layout.alignment: Qt.AlignBottom
            text: used ? Texts.passwordSuggestAgain : Texts.passwordSuggest
            onClicked: {
                used = true
                suggested.words = page.setup.suggest()
                first.text = suggested.words
                first.shown = true
                second.text = ""
                first.input.Accessible.announce(first.text)
            }
        }
    }
    // How good it is: a bar and a sentence.
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: 8
        radius: 4
        color: Theme.raised
        border.width: 1
        border.color: Theme.line
        Accessible.role: Accessible.ProgressBar
        Accessible.name: Texts.strength
        Accessible.description: page.verdict.message
        Rectangle {
            readonly property int step: ["empty", "refused", "ok", "strong"].indexOf(page.verdict.level)
            width: parent.width * step / 3
            height: parent.height
            radius: 4
            color: step === 1 ? Theme.bad : step === 2 ? Theme.warn : Theme.good
        }
    }
    Words {
        id: sentence
        Layout.minimumHeight: 2 * Theme.normal
        text: page.verdict.message
        // Read out once the typing has stopped.
        onTextChanged: quiet.restart()
        Timer {
            id: quiet
            interval: 1200
            onTriggered: if (sentence.text !== "") sentence.Accessible.announce(sentence.text)
        }
    }
    Words {
        id: suggested
        property string words: ""
        visible: words !== "" && first.text === words
        text: Texts.passwordSuggestNote
        color: Theme.dim
    }
    AppField {
        id: second
        label: Texts.passwordRepeat
        secret: true
        typedAtStart: true
        maximumLength: 129
        onNumberPadUsed: numberPad.restart()
        onAccepted: page.goOn()
    }
    Words {
        readonly property bool typing: first.text.startsWith(second.text) && second.input.activeFocus
        text: numberPad.running ? Texts.numberPad
            : second.text !== "" && !page.same && !typing ? Texts.passwordDifferent
            : page.setup.accessibility.capsLock ? Texts.capsLock : ""
        visible: text !== ""
        color: Theme.warn
        onTextChanged: if (text !== "") Accessible.announce(text)
        Timer {
            id: numberPad
            interval: 6000
        }
    }
    Words {
        text: Texts.passwordKeyboard.arg(page.now.bootKeyboardName)
        color: Theme.dim
        font.pixelSize: Theme.small
    }
}
