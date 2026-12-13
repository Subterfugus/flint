// Before every restart in setup: what to do if the PC starts Windows instead.
// Most PCs do, because "start from the stick" counted for one start only, and
// Flint never changes the PC's own start order (decision D9).
import QtQuick

Notice {
    required property var now
    title: Texts.windowsTitle
    body: now.startWay === "surface" ? Texts.windowsSurface
        : now.startWay === "mac" ? Texts.windowsMac
        : now.startWay === "other" ? Texts.windowsOther
        : Texts.windowsBody.arg(now.startKeys)
}
