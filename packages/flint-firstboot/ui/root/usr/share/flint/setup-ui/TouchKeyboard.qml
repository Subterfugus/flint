// Qt's own on-screen keyboard. Only loaded when it's switched on (it needs
// QT_IM_MODULE, see flint-setup-ui).
import QtQuick
import QtQuick.VirtualKeyboard

InputPanel {
    id: panel
    readonly property real room: active ? height : 0
    y: active ? parent.height - height : parent.height
    visible: active
}
