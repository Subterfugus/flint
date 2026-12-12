import QtQuick
import QtQuick.Layouts

Question {
    id: page
    title: Texts.lookTitle
    body: Texts.lookBody
    property string look: now.look
    start: look === "light" ? lightCard : darkCard
    onNext: setup.setLook(look)
    // These screens show it at once.
    onLookChanged: Theme.light = look === "light"

    RowLayout {
        Layout.fillWidth: true
        spacing: 24
        LookCard {
            id: darkCard
            name: Texts.lookDark
            light: false
            checked: page.look === "dark"
            onChosen: page.look = "dark"
            onTaken: page.goOn()
            KeyNavigation.right: lightCard
        }
        LookCard {
            id: lightCard
            name: Texts.lookLight
            light: true
            checked: page.look === "light"
            onChosen: page.look = "light"
            onTaken: page.goOn()
            KeyNavigation.left: darkCard
        }
    }
}
