/*
 * A round icon button for the sign-in screen's bottom-right corner, with its
 * name shown underneath while the mouse is over it. The icon is drawn here
 * (no icon files needed): "shutdown" is the power symbol, "restart" a circular
 * arrow.
 */
import QtQuick 2.15

Item {
    id: button
    property string kind: "shutdown"
    property string label: ""
    signal activated()

    property real u: 1.0          // size scale, set by Main.qml
    width: 44 * u
    height: 44 * u

    Rectangle {
        anchors.fill: parent
        radius: width / 2
        color: area.pressed ? "#40efe8e3" : (area.containsMouse ? "#26efe8e3" : "transparent")
    }

    Canvas {
        id: icon
        anchors.centerIn: parent
        width: 22 * button.u
        height: width
        onPaint: {
            var c = getContext("2d")
            c.reset()
            c.strokeStyle = "#efe8e3"
            c.fillStyle = "#efe8e3"
            c.lineWidth = Math.max(2, width * 0.1)
            c.lineCap = "round"
            var cx = width / 2, cy = height / 2, r = width * 0.40
            if (button.kind === "shutdown") {
                c.beginPath()
                c.arc(cx, cy, r, -Math.PI / 2 + 0.75, 3 * Math.PI / 2 - 0.75)
                c.stroke()
                c.beginPath()
                c.moveTo(cx, cy - r - 1)
                c.lineTo(cx, cy)
                c.stroke()
            } else {
                c.beginPath()
                c.arc(cx, cy, r, -Math.PI / 2, 3 * Math.PI / 2 - 0.9)
                c.stroke()
                // arrow head at the start of the arc (top), pointing right
                c.beginPath()
                c.moveTo(cx + width * 0.02, cy - r - width * 0.17)
                c.lineTo(cx + width * 0.22, cy - r)
                c.lineTo(cx + width * 0.02, cy - r + width * 0.17)
                c.closePath()
                c.fill()
            }
        }
    }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.top
        anchors.bottomMargin: 6 * button.u
        visible: area.containsMouse
        text: button.label
        color: "#efe8e3"
        font.family: "Noto Sans"
        font.pixelSize: 13 * button.u
    }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: button.activated()
    }
}
