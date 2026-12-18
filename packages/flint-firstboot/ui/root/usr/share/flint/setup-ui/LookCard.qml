pragma ComponentBehavior: Bound

// One option for the desktop (a small drawing) or the start-up screen (a picture).
import QtQuick
import QtQuick.Layouts

Rectangle {
    id: card
    property string name: ""
    property bool light: false
    property url picture
    property bool wide: false
    readonly property bool startup: picture.toString() !== ""
    // Reserve enough space for the check and "Afterglow" beside the picture.
    readonly property real thumbnailWidth: Math.max(0, Math.min(width * 0.32, (height - 24) * 16 / 9,
                                                               width - 7.5 * Theme.normal))
    property bool checked: false
    signal chosen()
    signal taken()

    Layout.fillWidth: true
    Layout.maximumWidth: 400
    implicitHeight: wide ? wallpaper.height + Theme.control + 12 : Theme.control + 30
    radius: Theme.radius
    color: Theme.surface
    border.width: checked ? 4 : 1
    border.color: checked ? Theme.accent : Theme.line
    // Tab moves between groups without changing the other choice. Arrow keys
    // and clicks can still focus any option.
    activeFocusOnTab: checked
    Accessible.role: Accessible.RadioButton
    Accessible.name: (startup ? Texts.lookStartup : Texts.lookDesktop) + ", " + name
    Accessible.checkable: true
    Accessible.checked: checked
    Accessible.focusable: true
    Accessible.onPressAction: chosen()
    onActiveFocusChanged: if (activeFocus) chosen()
    Keys.onSpacePressed: chosen()
    Keys.onReturnPressed: taken()
    Keys.onEnterPressed: taken()

    Rectangle {
        anchors.fill: parent
        anchors.margins: -5
        radius: Theme.radius + 5
        visible: card.activeFocus
        color: "transparent"
        border.width: 2
        border.color: Theme.text
    }
    Image {
        id: wallpaper
        visible: card.startup
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.leftMargin: 12
        anchors.topMargin: card.wide ? 12 : (parent.height - height) / 2
        width: card.wide ? parent.width - 24 : card.thumbnailWidth
        height: card.wide ? Math.min(140, width * 9 / 16) : width * 9 / 16
        source: card.picture
        sourceSize.width: 384
        fillMode: Image.PreserveAspectCrop
        Accessible.ignored: true
    }
    Rectangle {
        id: desktop
        visible: !card.startup
        anchors.verticalCenter: parent.verticalCenter
        anchors.left: parent.left
        anchors.leftMargin: 12
        width: card.thumbnailWidth
        height: width * 9 / 16
        radius: 6
        color: card.light ? "#d9cfc7" : "#141210"
        Rectangle {                     // a window
            x: parent.width * 0.16
            y: parent.height * 0.14
            width: parent.width * 0.6
            height: parent.height * 0.56
            radius: 4
            color: card.light ? "#f2efec" : "#211e1c"
            Column {
                anchors.fill: parent
                anchors.margins: parent.height * 0.12
                spacing: parent.height * 0.1
                Repeater {
                    model: [0.5, 0.9, 0.75]
                    Rectangle {
                        required property real modelData
                        width: parent.width * modelData
                        height: desktop.height * 0.06
                        radius: height / 2
                        color: card.light ? "#675e57" : "#c9bfb8"
                    }
                }
            }
        }
        Rectangle {                     // the taskbar
            anchors.bottom: parent.bottom
            width: parent.width
            height: parent.height * 0.13
            color: card.light ? "#ffffff" : "#1a1816"
            Rectangle {
                anchors.centerIn: parent
                width: parent.height * 0.6
                height: width
                radius: 3
                color: card.light ? "#c2410c" : "#f26b3a"
            }
        }
    }
    Words {
        anchors.top: card.wide ? wallpaper.bottom : parent.top
        anchors.bottom: parent.bottom
        anchors.left: card.wide ? parent.left : desktop.right
        anchors.right: parent.right
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        text: (card.checked ? "✓  " : "") + card.name
        font.weight: card.checked ? Font.DemiBold : Font.Normal
        Accessible.ignored: true
    }
    MouseArea {
        anchors.fill: parent
        onClicked: card.forceActiveFocus()
    }
}
