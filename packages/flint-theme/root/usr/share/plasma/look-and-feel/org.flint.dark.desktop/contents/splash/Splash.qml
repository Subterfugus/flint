/*
 * Flint's "desktop is loading" splash (KSplash), shown for a few seconds
 * after sign-in. It continues the boot splash: same charcoal background, same
 * Flint mark in the same place, with a thin ember line filling up as Plasma
 * starts. (The light global theme uses an identical copy.)
 *
 * Plasma sets "stage" from 1 to 6 as it starts; the splash closes after 6.
 */
import QtQuick 2.15

Rectangle {
    id: root
    color: "#141210"

    property int stage

    Item {
        id: content
        anchors.fill: parent

        Image {
            id: mark
            source: "images/flint.svg"
            // Same size and position as the boot splash's mark (Plymouth
            // places it at 40% of the free space above and below it).
            sourceSize.width: 104
            sourceSize.height: 104
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.round((parent.height - height) * 0.40)
        }

        Rectangle {
            id: track
            width: 168
            height: 4
            radius: 2
            color: "#2e2a27"
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.top: mark.bottom
            anchors.topMargin: 56

            Rectangle {
                height: parent.height
                radius: parent.radius
                color: "#f26b3a"
                width: parent.width * Math.min(1, Math.max(0.08, root.stage / 6))
                Behavior on width {
                    NumberAnimation { duration: 450; easing.type: Easing.OutCubic }
                }
            }
        }
    }

    // Fade out at the very end so the desktop appears smoothly.
    OpacityAnimator {
        target: content
        from: 1
        to: 0
        duration: 300
        running: root.stage >= 6
    }
}
