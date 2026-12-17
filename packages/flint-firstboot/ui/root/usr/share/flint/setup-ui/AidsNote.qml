// Before every restart in setup, when the screen reader or the on-screen
// keyboard is on: the start-up password screen has neither (SPEC, "v1
// limits"). Both come back after it: the engine keeps them (RememberChoices).
import QtQuick

Notice {
    required property var setup
    readonly property bool reader: setup.accessibility.reader
    readonly property bool touch: setup.accessibility.touchKeyboard
    visible: reader || touch
    title: Texts.aidsTitle
    body: reader && touch ? Texts.aidsBoth : reader ? Texts.aidsReader : Texts.aidsTouch
}
