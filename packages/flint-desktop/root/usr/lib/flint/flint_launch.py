# =============================================================================
#  Starts an app, or opens a page, so that its window comes to the FRONT.
#
#  On Wayland a window may only come to the front when the program that asked for
#  it was itself in front and says so with a "token" from the desktop. A click in
#  the Start menu passes one; Gio's launch() from a Flint window doesn't. Then a
#  page opened behind the window, in a browser nobody saw, and the button seemed
#  dead (first real-PC trial, 2026-12-12, point 6).
#
#  Python has no way to ask for a token, but Qt does it whenever it opens a web
#  address: it runs the first "xdg-open" it finds, with the token in its
#  surroundings. with-token/xdg-open is Flint's own: for "flint-app:FILE" it starts
#  that app, which inherits the token; everything else goes to the real one.
#
#      import flint_launch
#      flint_launch.launch(Gio.DesktopAppInfo)     True if it was started
#      flint_launch.open_url("https://…")          True if it was opened
#
#  Needs a QApplication and, for the token, a window of it in front.
# =============================================================================
import os

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication

HELPERS = "/usr/lib/flint/with-token"


def _ready():
    """Qt remembers the first xdg-open it finds, so this comes before any other use."""
    path = os.environ.get("PATH") or "/usr/local/bin:/usr/bin:/bin"
    if path.split(":")[0] != HELPERS:
        os.environ["FLINT_PATH"] = path             # (the helper gives it back to the app)
        os.environ["PATH"] = f"{HELPERS}:{path}"


def open_url(address):
    _ready()
    return QDesktopServices.openUrl(QUrl(address))


def launch(info):
    """info: a Gio.DesktopAppInfo. Raises GLib.Error as its launch() does."""
    where = info.get_filename()
    if where and QGuiApplication.focusWindow() and os.access(f"{HELPERS}/xdg-open", os.X_OK) \
            and open_url("flint-app:" + QUrl.toPercentEncoding(where, b"/").data().decode()):
        return True
    return info.launch([], None)
