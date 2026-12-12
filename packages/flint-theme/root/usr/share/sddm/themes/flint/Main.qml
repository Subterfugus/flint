/*
 * Flint's sign-in screen (an SDDM theme).
 *
 * Laid out like the Windows 11 sign-in screen: the wallpaper, dimmed; the
 * person's picture (or their initial), name and a password box in the middle;
 * the time and date at the bottom left with other accounts above them; and
 * keyboard layout, restart and shut down at the bottom right.
 *
 * It only uses plain QtQuick (no extra QML modules), so it keeps working
 * across Qt and SDDM updates. Colours are Flint Dark's (tools/art/palette.py).
 *
 * SDDM gives the theme these objects: sddm (log in, power off...), userModel
 * (accounts), sessionModel (desktop sessions), keyboard (layouts, Caps Lock)
 * and config (the settings in theme.conf).
 *
 * Texts are in English only for now (decision O6), but all go through qsTr():
 * SDDM looks for translations in this folder's "translations" (de.qm...).
 * Times, dates and the reading direction follow the stick's language already.
 */
import QtQuick 2.15

Rectangle {
    id: root
    width: 1920
    height: 1080
    color: "#141210"

    // Arabic, Hebrew, Persian...: everything from right to left. (SDDM never
    // loads Qt's own translations, which Qt.application.layoutDirection goes
    // by, so the language itself is asked.)
    readonly property bool rightToLeft: Qt.locale().textDirection === Qt.RightToLeft
    LayoutMirroring.enabled: rightToLeft
    LayoutMirroring.childrenInherit: true

    // ---- Look ----------------------------------------------------------------
    readonly property color textColor: "#efe8e3"
    readonly property color dimText: "#c9bfb8"
    readonly property color accent: "#f26b3a"
    readonly property color accentInk: "#1a1210"
    readonly property color fieldColor: "#2e2a27"
    readonly property color fieldBorder: "#8a7f77"     // 3:1 or more around it
    readonly property color errorColor: "#ff8f85"
    readonly property string fontFamily: config.Font ? config.Font : "Noto Sans"
    // Scale everything with the screen height (1080p = 1.0), never below 1.
    readonly property real u: Math.max(1.0, height / 1080)

    // ---- State ---------------------------------------------------------------
    property int sessionIndex: sessionModel.lastIndex >= 0 ? sessionModel.lastIndex : 0
    property string userName: userModel.lastUser
    property string userRealName: ""
    property string userIcon: ""
    property bool busy: false

    // The language's own long date without the year: "Friday, December 11" in
    // American English, "Freitag, 11. Dezember" in German, "12月11日金曜日" in
    // Japanese. Qt gives the pattern, for example "dddd, MMMM d, yyyy", with
    // fixed words in quotes ("d 'de' MMMM 'de' yyyy").
    function dateText() {
        const parts = Qt.locale().dateFormat(Locale.LongFormat).match(/'[^']*'|d+|M+|y+|[^dMy']+/g) || []
        const isDate = part => /^[dM]/.test(part)
        const year = parts.findIndex(part => part[0] === "y")
        if (year >= 0) {
            // The words and commas that belong to the year: those before it if
            // nothing but the year follows, otherwise those after it.
            let first = year, last = year
            while (last + 1 < parts.length && !isDate(parts[last + 1]))
                last++
            if (last === parts.length - 1) {
                while (first > 0 && !isDate(parts[first - 1]))
                    first--
            }
            parts.splice(first, last - first + 1)
        }
        return new Date().toLocaleDateString(Qt.locale(), parts.join("") || "dddd, d MMMM")
    }
    function timeText() {
        return new Date().toLocaleTimeString(Qt.locale(), Locale.ShortFormat)
    }

    function login() {
        if (busy || userName === "")
            return
        busy = true
        message.text = ""
        sddm.login(userName, password.text, sessionIndex)
    }

    function selectUser(name, realName, icon) {
        userName = name
        userRealName = realName
        userIcon = icon
        password.text = ""
        message.text = ""
        password.forceActiveFocus()
    }

    Connections {
        target: sddm
        function onLoginFailed() {
            busy = false
            password.text = ""
            message.text = qsTr("That password didn't work. Try again.")
            shake.restart()
            password.forceActiveFocus()
        }
        function onLoginSucceeded() {
            message.text = ""
        }
        function onInformationMessage(text) {
            message.text = text
        }
    }

    // ---- Background: the Flint wallpaper, dimmed -------------------------------
    Image {
        anchors.fill: parent
        source: config.background ? config.background : ""
        fillMode: Image.PreserveAspectCrop
        asynchronous: false
        smooth: true
    }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#99141210" }
            GradientStop { position: 0.55; color: "#b3141210" }
            GradientStop { position: 1.0; color: "#e6141210" }
        }
    }

    // ---- Accounts (hidden; finds the selected account's name and picture) -----
    Repeater {
        id: accounts
        model: userModel
        delegate: Item {
            visible: false
            Component.onCompleted: {
                if (model.name === root.userName || (root.userName === "" && index === 0)) {
                    root.selectUser(model.name, model.realName, model.icon)
                }
            }
        }
    }

    // ---- Middle: picture, name, password -----------------------------------------
    Column {
        id: card
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.verticalCenter: parent.verticalCenter
        anchors.verticalCenterOffset: -40 * u
        spacing: 18 * u

        // Picture: the person's photo if they set one, otherwise their initial.
        Item {
            width: 148 * u
            height: width
            anchors.horizontalCenter: parent.horizontalCenter

            Rectangle {
                anchors.fill: parent
                radius: width / 2
                color: root.accent
                visible: !photo.hasPhoto
                Text {
                    anchors.centerIn: parent
                    text: (root.userRealName || root.userName || "?").charAt(0).toUpperCase()
                    color: root.accentInk
                    font.family: root.fontFamily
                    font.pixelSize: parent.height * 0.44
                    font.weight: Font.DemiBold
                }
            }
            Canvas {
                id: photo
                anchors.fill: parent
                // SDDM's generic placeholder picture is not a real photo.
                property string src: (root.userIcon && root.userIcon.indexOf("/usr/share/sddm/faces/") < 0)
                                     ? root.userIcon : ""
                property bool hasPhoto: src !== "" && isImageLoaded(src)
                onSrcChanged: if (src !== "") loadImage(src)
                onImageLoaded: { hasPhoto = isImageLoaded(src); requestPaint() }
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.reset()
                    if (!hasPhoto)
                        return
                    ctx.beginPath()
                    ctx.arc(width / 2, height / 2, width / 2, 0, 2 * Math.PI)
                    ctx.closePath()
                    ctx.clip()
                    ctx.drawImage(src, 0, 0, width, height)
                }
            }
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.userRealName || root.userName
            color: root.textColor
            font.family: root.fontFamily
            font.pixelSize: 30 * u
            font.weight: Font.DemiBold
        }

        Item { width: 1; height: 4 * u }

        // Password box with a "sign in" arrow button inside it.
        Rectangle {
            id: field
            width: 340 * u
            height: 46 * u
            radius: 10 * u
            anchors.horizontalCenter: parent.horizontalCenter
            color: root.fieldColor
            border.width: Math.max(1, Math.round(u * (password.activeFocus ? 2 : 1)))
            border.color: password.activeFocus ? root.accent : root.fieldBorder
            opacity: root.busy ? 0.6 : 1.0

            SequentialAnimation {
                id: shake
                property real d: 10 * u
                NumberAnimation { target: field; property: "anchors.horizontalCenterOffset"; to: -shake.d; duration: 50 }
                NumberAnimation { target: field; property: "anchors.horizontalCenterOffset"; to: shake.d; duration: 70 }
                NumberAnimation { target: field; property: "anchors.horizontalCenterOffset"; to: -shake.d / 2; duration: 60 }
                NumberAnimation { target: field; property: "anchors.horizontalCenterOffset"; to: 0; duration: 50 }
            }

            TextInput {
                id: password
                anchors.left: parent.left
                anchors.right: go.left
                anchors.leftMargin: 16 * u
                anchors.rightMargin: 8 * u
                anchors.verticalCenter: parent.verticalCenter
                echoMode: TextInput.Password
                passwordCharacter: "•"
                color: root.textColor
                selectionColor: root.accent
                selectedTextColor: root.accentInk
                font.family: root.fontFamily
                font.pixelSize: 17 * u
                clip: true
                focus: true
                enabled: !root.busy
                Keys.onReturnPressed: root.login()
                Keys.onEnterPressed: root.login()
                Keys.onEscapePressed: text = ""
                Component.onCompleted: forceActiveFocus()

                Text {
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    visible: password.text.length === 0
                    text: root.busy ? qsTr("Signing in…") : qsTr("Password")
                    color: root.dimText
                    font: password.font
                }
            }

            // The round arrow button.
            Rectangle {
                id: go
                width: 34 * u
                height: width
                radius: width / 2
                anchors.right: parent.right
                anchors.rightMargin: 6 * u
                anchors.verticalCenter: parent.verticalCenter
                color: goArea.containsMouse ? "#ff8a5c" : root.accent
                Canvas {
                    anchors.fill: parent
                    rotation: root.rightToLeft ? 180 : 0      // the arrow points forward
                    onPaint: {
                        var c = getContext("2d")
                        c.reset()
                        c.strokeStyle = root.accentInk
                        c.lineWidth = Math.max(2, width * 0.08)
                        c.lineCap = "round"
                        c.lineJoin = "round"
                        c.beginPath()
                        c.moveTo(width * 0.30, height * 0.5)
                        c.lineTo(width * 0.70, height * 0.5)
                        c.moveTo(width * 0.52, height * 0.32)
                        c.lineTo(width * 0.70, height * 0.5)
                        c.lineTo(width * 0.52, height * 0.68)
                        c.stroke()
                    }
                }
                MouseArea {
                    id: goArea
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.login()
                }
            }
        }

        // Caps Lock warning and error messages.
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: keyboard.capsLock && message.text === ""
            text: qsTr("Caps Lock is on")
            color: "#f0b445"
            font.family: root.fontFamily
            font.pixelSize: 15 * u
        }
        Text {
            id: message
            anchors.horizontalCenter: parent.horizontalCenter
            visible: text !== ""
            color: root.errorColor
            font.family: root.fontFamily
            font.pixelSize: 15 * u
        }
    }

    // ---- Bottom left: other accounts, then the time and date -------------------
    Column {
        anchors.left: parent.left
        anchors.bottom: parent.bottom
        anchors.leftMargin: 48 * u
        anchors.bottomMargin: 40 * u
        spacing: 6 * u

        Repeater {
            model: userModel.count > 1 ? userModel : 0
            delegate: Rectangle {
                width: 260 * u
                height: 48 * u
                radius: 8 * u
                color: model.name === root.userName ? "#40efe8e3"
                       : (rowArea.containsMouse ? "#26efe8e3" : "transparent")
                Rectangle {
                    id: dot
                    width: 32 * u
                    height: width
                    radius: width / 2
                    anchors.left: parent.left
                    anchors.leftMargin: 8 * u
                    anchors.verticalCenter: parent.verticalCenter
                    color: root.accent
                    Text {
                        anchors.centerIn: parent
                        text: (model.realName || model.name).charAt(0).toUpperCase()
                        color: root.accentInk
                        font.family: root.fontFamily
                        font.pixelSize: 15 * u
                        font.weight: Font.DemiBold
                    }
                }
                Text {
                    anchors.left: dot.right
                    anchors.leftMargin: 12 * u
                    anchors.verticalCenter: parent.verticalCenter
                    text: model.realName || model.name
                    color: root.textColor
                    font.family: root.fontFamily
                    font.pixelSize: 16 * u
                }
                MouseArea {
                    id: rowArea
                    anchors.fill: parent
                    hoverEnabled: true
                    onClicked: root.selectUser(model.name, model.realName, model.icon)
                }
            }
        }

        Item { width: 1; height: userModel.count > 1 ? 18 * u : 0 }

        Text {
            id: clock
            color: root.textColor
            font.family: root.fontFamily
            font.pixelSize: 64 * u
            font.weight: Font.Light
            text: root.timeText()
        }
        Text {
            id: date
            color: root.textColor
            font.family: root.fontFamily
            font.pixelSize: 20 * u
            text: root.dateText()
        }
        Timer {
            interval: 1000
            running: true
            repeat: true
            onTriggered: {
                clock.text = root.timeText()
                date.text = root.dateText()
            }
        }
    }

    // ---- Bottom right: keyboard layout, restart, shut down ---------------------
    Row {
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.rightMargin: 40 * u
        anchors.bottomMargin: 40 * u
        spacing: 10 * u

        // Keyboard layout: click to switch (only shown with more than one).
        Rectangle {
            visible: keyboard.layouts.length > 1
            width: layoutText.width + 24 * u
            height: 44 * u
            radius: 8 * u
            color: kbArea.containsMouse ? "#26efe8e3" : "transparent"
            Text {
                id: layoutText
                anchors.centerIn: parent
                text: keyboard.layouts.length > 0
                      ? keyboard.layouts[keyboard.currentLayout].shortName.toUpperCase() : ""
                color: root.textColor
                font.family: root.fontFamily
                font.pixelSize: 16 * u
            }
            MouseArea {
                id: kbArea
                anchors.fill: parent
                hoverEnabled: true
                onClicked: keyboard.currentLayout = (keyboard.currentLayout + 1) % keyboard.layouts.length
            }
        }

        PowerButton {
            kind: "restart"
            label: qsTr("Restart")
            u: root.u
            visible: sddm.canReboot
            onActivated: sddm.reboot()
        }
        PowerButton {
            kind: "shutdown"
            label: qsTr("Shut down")
            u: root.u
            visible: sddm.canPowerOff
            onActivated: sddm.powerOff()
        }
    }
}
