pragma Singleton

// Colours and sizes: those of Flint Dark and Flint Light (packages/flint-theme),
// and a high-contrast set. Main.qml sets the first three properties.
import QtQuick

QtObject {
    property bool light: false
    property bool contrast: false
    property int textSize: 0            // 0 normal, 1 large, 2 largest

    readonly property color background: contrast ? "#000000" : light ? "#f2efec" : "#211e1c"
    readonly property color surface: contrast ? "#000000" : light ? "#ffffff" : "#1a1816"
    readonly property color raised: contrast ? "#000000" : light ? "#e6e1dc" : "#2e2a27"
    readonly property color text: contrast ? "#ffffff" : light ? "#221e1b" : "#efe8e3"
    readonly property color dim: contrast ? "#ffffff" : light ? "#5a514b" : "#c9bfb8"
    readonly property color line: contrast ? "#ffffff" : "#8a7f77"
    readonly property color accent: contrast ? "#ffd400" : light ? "#c2410c" : "#f26b3a"
    readonly property color accentText: contrast ? "#000000" : light ? "#ffffff" : "#1a1210"
    readonly property color bad: contrast ? "#ffd400" : light ? "#a3190f" : "#ff8f85"
    readonly property color warn: contrast ? "#ffd400" : light ? "#7a4b00" : "#f0b445"
    readonly property color good: contrast ? "#ffffff" : light ? "#1d6b3a" : "#6cc58a"

    readonly property real scale: [1.0, 1.3, 1.6][Math.max(0, Math.min(2, textSize))]
    readonly property int small: Math.round(14 * scale)
    readonly property int normal: Math.round(17 * scale)
    readonly property int title: Math.round(30 * scale)
    readonly property int control: Math.round(46 * scale)   // the height of buttons and fields
    readonly property int gap: 14
    readonly property int radius: 10
    readonly property string font: "Noto Sans"
}
