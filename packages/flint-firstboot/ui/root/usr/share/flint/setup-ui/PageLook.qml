import QtQuick
import QtQuick.Layouts

Question {
    id: page
    title: Texts.lookTitle
    showTitle: height >= 360 * Theme.scale
    body: height < 550 * Theme.scale ? "" : Texts.lookBody
    readonly property bool compact: height < 505 * Theme.scale
    property string look: now.look
    property string startupLook: now.startupLook
    readonly property Item startupCard: startupLook === "afterglow" ? afterglowCard : obsidianCard
    start: look === "light" ? lightCard : darkCard
    onNext: setup.setLook(look, startupLook)
    // These screens show it at once.
    onLookChanged: Theme.light = look === "light"

    Words {
        text: Texts.lookDesktop
        font.weight: Font.DemiBold
        Accessible.role: Accessible.Heading
    }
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
            KeyNavigation.down: page.startupCard
        }
        LookCard {
            id: lightCard
            name: Texts.lookLight
            light: true
            checked: page.look === "light"
            onChosen: page.look = "light"
            onTaken: page.goOn()
            KeyNavigation.left: darkCard
            KeyNavigation.down: page.startupCard
        }
    }
    Words {
        text: Texts.lookStartup
        font.weight: Font.DemiBold
        Accessible.role: Accessible.Heading
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: 24
        LookCard {
            id: obsidianCard
            name: Texts.lookObsidian
            picture: "file:///usr/share/flint/startup/obsidian.png"
            wide: !page.compact
            checked: page.startupLook === "obsidian"
            onChosen: page.startupLook = "obsidian"
            onTaken: page.goOn()
            KeyNavigation.right: afterglowCard
            KeyNavigation.up: page.start
        }
        LookCard {
            id: afterglowCard
            name: Texts.lookAfterglow
            picture: "file:///usr/share/flint/startup/afterglow.png"
            wide: !page.compact
            checked: page.startupLook === "afterglow"
            onChosen: page.startupLook = "afterglow"
            onTaken: page.goOn()
            KeyNavigation.left: obsidianCard
            KeyNavigation.up: page.start
        }
    }
}
