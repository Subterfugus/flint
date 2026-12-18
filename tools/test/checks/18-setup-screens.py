#!/usr/bin/python3
# smoke-timeout: 300
"""The setup screens themselves (package flint-firstboot, flint-setup-ui), with a
pretend engine on a private D-Bus and without a display: every screen loads
without an error, the whole of setup can be done with the keyboard alone, the
notices about a slow USB port and a fake stick come, and the screens carry on
after the engine was gone."""
import atexit
import importlib.machinery
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
PASSWORD = "twiddle hardly corrosive scrimmage"
UI = "/usr/lib/flint/flint-setup-ui"
problems = []


def note(text):
    print("PROBLEM:", text, flush=True)
    problems.append(text)


# --- A bus of its own ----------------------------------------------------------------------
home = tempfile.mkdtemp(prefix="flint-screens-")
atexit.register(shutil.rmtree, home, True)
with open(f"{home}/bus.conf", "w", encoding="utf-8") as f:
    f.write(f"""<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:dir={home}</listen><policy context="default">
<allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/><allow user="*"/>
</policy></busconfig>""")
daemon = subprocess.Popen(["dbus-daemon", f"--config-file={home}/bus.conf", "--print-address", "--nofork"],
                          stdout=subprocess.PIPE, text=True)
atexit.register(daemon.kill)
address = daemon.stdout.readline().strip()
os.environ.update(DBUS_SYSTEM_BUS_ADDRESS=address, DBUS_SESSION_BUS_ADDRESS=address, HOME=home,
                  QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", LANG="C.UTF-8")
os.environ.pop("QT_IM_MODULE", None)

loader = importlib.machinery.SourceFileLoader("flint_setup_ui", UI)
ui = importlib.util.module_from_spec(importlib.util.spec_from_loader("flint_setup_ui", loader))
loader.exec_module(ui)
from gi.repository import Gio, GLib                         # noqa: E402
from PySide6.QtCore import QEvent, QLocale, Qt, QUrl, qInstallMessageHandler    # noqa: E402
from PySide6.QtGui import QGuiApplication, QKeyEvent        # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine             # noqa: E402


def message(_kind, _context, text):
    # Only what comes from the screens; Qt itself has things to say without a display.
    if "setup-ui/" in text:
        note(f"a screen says: {text}")
    else:
        print("Qt:", text)


# --- The pretend engine (in the D-Bus thread of flint-setup-ui) --------------------------------
KINDS = {"Phase": "s", "UnlockedBy": "s", "Job": "s", "LastProgress": "(sdx)", "NeedsPassphrase": "b",
         "PersonalGiven": "b", "Error": "s", "Interruptions": "u", "TailState": "s", "DiskSize": "t",
         "SlowPort": "b", "SlowStick": "b", "Locale": "s", "Keyboard": "s", "BootKeyboard": "s",
         "Choices": "a{sv}"}
FRESH = {"Phase": "factory", "UnlockedBy": "key", "Job": "", "LastProgress": ("", -1.0, -1),
         "NeedsPassphrase": False, "PersonalGiven": False, "Error": "", "Interruptions": 0, "TailState": "",
         "DiskSize": 64 * 10**9, "SlowPort": False, "SlowStick": False, "Locale": "", "Keyboard": "",
         "BootKeyboard": "us:", "Choices": {}}
values, calls = dict(FRESH), []
old_engine = False      # True: SetPersonal refuses answers it doesn't know, as before 2026-12-12
bus =Gio.DBusConnection.new_for_address_sync(
    address, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
    None, None)
with open("/usr/share/dbus-1/interfaces/org.flint.Setup1.xml", encoding="utf-8") as f:
    interface = Gio.DBusNodeInfo.new_for_xml(f.read()).interfaces[0]
if {p.name: p.signature for p in interface.properties} != KINDS:
    note("the engine's properties have changed: this check has to follow")


def variant(name, value):
    if KINDS[name] == "a{sv}":
        value = {k: GLib.Variant("b" if isinstance(v, bool) else "s", v) for k, v in value.items()}
    return GLib.Variant(KINDS[name], value)


def change(**new):
    values.update(new)
    bus.emit_signal(None, ui.PATH, ui.PROPERTIES, "PropertiesChanged", GLib.Variant("(sa{sv}as)", (
        ui.NAME, {k: variant(k, v) for k, v in new.items()}, [])))


def finished(job):
    bus.emit_signal(None, ui.PATH, ui.NAME, "JobFinished", GLib.Variant("(sbs)", (job, True, "")))


def called(_bus, _sender, _path, _interface, method, arguments, invocation):
    given = arguments.unpack()
    calls.append((method, given))
    if method == "SetPersonal" and old_engine and set(given[0]) - {
            "full_name", "user_name", "timezone", "look", "country", "formats", "formats_time"}:
        invocation.return_dbus_error(ui.NAME + ".Error.BadValue", "unknown_field")
        return
    invocation.return_value(None)
    if method == "SetLocale":
        change(Phase="locale-set", Locale=given[0])
        finished("locale")
    elif method == "SetKeyboard":
        change(Keyboard=":".join(given), BootKeyboard=":".join(g.split(",")[0] for g in given))
        finished("keyboard")
    elif method == "PrepareCheck":
        change(Phase="preparing", Job="check")
    elif method == "SetPersonal":
        change(PersonalGiven=True)
    elif method == "RememberChoices":
        change(Choices=given[0])
    elif method == "Finish":
        change(Job="finish")


def bus_call(method, kind, arguments):
    bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", method,
                  GLib.Variant(kind, arguments), None, Gio.DBusCallFlags.NONE, 5000, None)


# --- The screens -----------------------------------------------------------------------------------
qInstallMessageHandler(message)
app = QGuiApplication([])
QLocale.setDefault(QLocale("en_US"))
setup = ui.Setup(ui.Link())
engine = QQmlApplicationEngine()
engine.setInitialProperties({"setup": setup})
engine.load(QUrl.fromLocalFile(f"{ui.QML}/Main.qml"))
if not engine.rootObjects():
    print("the setup screens can't be loaded")
    os._exit(1)
window = engine.rootObjects()[0]


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def expect(page, what):
    end = time.monotonic() + 20
    while setup.page != page and time.monotonic() < end:
        pump(0.05)
    if setup.page != page:
        note(f"{what}: the screen is '{setup.page}', not '{page}'")
    pump(0.5)


def press(*keys):
    for key, text in keys:
        for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            app.sendEvent(window, QKeyEvent(kind, key, Qt.KeyboardModifier.NoModifier, text))
        pump(0.03)


ENTER, TAB = (Qt.Key.Key_Return, "\r"), (Qt.Key.Key_Tab, "\t")


def typed(text):
    press(*((Qt.Key.Key_Space if c == " " else Qt.Key(ord(c.upper())), c) for c in text))


def phase(**new):
    """As after a restart: the screens know nothing, the engine says where it is."""
    setup.ui.__init__()
    setup.answers, setup.sent, setup.problem = {}, False, ""
    GLib.idle_add(lambda: change(**{**FRESH, "Locale": "en_US.UTF-8", "Keyboard": "us:", **new}) and False)
    pump(0.3)


def walk():
    """From the first screen to the last one with the keyboard alone."""
    expect("connecting", "without an engine")
    registered = bus.register_object(ui.PATH, interface, called, lambda *a: variant(a[4], values[a[4]]), None)
    bus_call("RequestName", "(su)", (ui.NAME, 0))
    expect("language", "the engine is there")
    typed("czech")
    press(ENTER)
    expect("country", "after the language")
    press(ENTER)
    expect("keyboard", "after the country")
    press(ENTER)
    expect("try-keyboard", "after the keyboard")
    typed("abc")
    press(ENTER)
    expect("password", "after trying the keyboard")
    typed(PASSWORD)
    press(TAB, TAB, TAB)                # "Show", "Suggest one", the second field
    typed(PASSWORD[:-1])
    press(ENTER)
    expect("password", "with two different passwords")
    typed(PASSWORD[-1])
    press(ENTER)
    expect("check", "after the password")
    press(ENTER)
    expect("getting-ready", "after 'Restart now'")
    phase(Phase="reencrypting", Job="secure", LastProgress=("securing", 0.1, 900),
          Locale="cs_CZ.UTF-8", Keyboard="cz:")
    expect("name", "after the check")
    typed("Ann Smith")
    press(ENTER)
    expect("place", "after the name")
    press(ENTER)
    expect("look", "after the place")
    # The desktop and the start-up picture are separate radio groups. Tab and
    # Up/Down must keep each choice while moving between groups.
    press(TAB, (Qt.Key.Key_Right, ""), (Qt.Key.Key_Up, ""), (Qt.Key.Key_Down, ""))
    press(ENTER)
    expect("privacy", "after the look")
    press(ENTER)
    expect("waiting", "after the privacy facts")
    change(Phase="grown", Job="")
    expect("all-set", "when everything is secured")
    press(ENTER)
    expect("finishing", "after 'Restart into my desktop'")
    wanted = [("SetLocale", ("cs_CZ.UTF-8",)), ("SetKeyboard", ("cz", "")),
              ("PrepareCheck", (list(PASSWORD.encode()),)),
              ("SetPersonal", ({"full_name": "Ann Smith", "user_name": "ann", "country": "CZ",
                                "timezone": "Europe/Prague", "look": "dark", "startup_look": "afterglow"},)),
              ("Finish", ())]
    # (The choices kept for after a restart: check 18-setup-restart.py.)
    asked = [call for call in calls if call[0] != "RememberChoices"]
    if asked != wanted:
        note(f"the engine was asked {asked}, not {wanted}")
    return registered


def rest():
    """The other screens, in every text size and in high contrast, on a small display."""
    window.showNormal()
    window.resize(1024, 600)
    secure = {"Phase": "reencrypting", "Job": "secure", "LastProgress": ("securing", 0.5, 4000)}
    for page, state in (("restart-needed", {"Phase": "proof-pending"}), ("proof-failed", {"Phase": "proof-failed"}),
                        ("password", {"Phase": "preparing"}), ("name", {**secure, "SlowPort": True}),
                        ("waiting", {**secure, "SlowPort": True, "PersonalGiven": True}),
                        ("passphrase", {"Phase": "reencrypting", "NeedsPassphrase": True}),
                        ("trouble", {"Phase": "reencrypting", "Error": "secure"}),
                        ("fake-stick", {"Phase": "grown", "PersonalGiven": True, "TailState": "counterfeit"}),
                        ("all-set", {"Phase": "grown", "PersonalGiven": True}),
                        ("finish-failed", {"Phase": "configured"}), ("damaged", {"Phase": "damaged"}),
                        ("check", {"Phase": "locale-set", "SlowPort": True}),
                        ("check", {"Phase": "locale-set", "SlowStick": True})):
        phase(**state)
        if page == "check":
            setup.choosePassword(PASSWORD)
        expect(page, str(state))
        for size, contrast in ((1, False), (2, True), (0, False)):
            setup.setTextSize(size)
            setup.setContrast(contrast)
            pump(0.1)


def keeps_failing():
    """After the second "Try again" that doesn't help, both screens name the way
    out (audit G9), and not before."""
    for page, state, press, job in (("trouble", {"Phase": "reencrypting", "Error": "secure"}, setup.tryAgain, "retry"),
                                    ("finish-failed", {"Phase": "configured"}, setup.finish, "finish")):
        setup.tried, setup.tries_failed = False, 0
        phase(**state)
        expect(page, str(state))
        for failed in range(3):
            if setup.state["keepsFailing"] != (failed >= 2):
                note(f"{page}: keepsFailing is {setup.state['keepsFailing']} after {failed} failed tries")
            press()
            change(Job=job)
            pump(0.3)
            if setup.page == page:
                note(f"{page}: still shown while it's tried again")
            change(Job="")
            pump(0.3)
        for size in (2, 0):
            setup.setTextSize(size)
            pump(0.1)


def accessibility():
    """Choices made in the Accessibility panel reach the engine with the answers,
    also when changed afterwards; an engine that doesn't know them (older than
    2026-12-12) still gets the answers, without them."""
    global old_engine
    answers = {"full_name": "Ann Smith", "user_name": "ann", "timezone": "Europe/Prague", "look": "dark",
               "startup_look": "afterglow"}

    def last_answers():
        sent = [given[0] for method, given in calls if method == "SetPersonal"]
        return sent[-1] if sent else None

    for old in (False, True):
        old_engine = old
        phase(Phase="reencrypting", Job="secure", LastProgress=("securing", 0.5, 4000))
        setup.answers, setup.plain_answers = dict(answers), False
        calls.clear()
        setup.setTextSize(2)
        setup.setContrast(True)
        setup.send_answers()
        pump(0.5)
        got = last_answers()
        wanted = {k: v for k, v in answers.items() if k != "startup_look"} if old else {
            **answers, "text_size": "largest", "high_contrast": True}
        if got != wanted:
            note(f"{'an old' if old else 'this'} engine was last given {got}, not {wanted}")
        if not old:
            calls.clear()
            setup.setContrast(False)
            pump(0.5)
            got = last_answers()
            if got != {**answers, "text_size": "largest"}:
                note(f"after high contrast was switched off, the engine was given {got}")
        setup.setTextSize(0)
        setup.setContrast(False)
        pump(0.3)
    old_engine = False


step = "start"
try:
    step = "walk"
    registered = walk()
    step = "rest"
    rest()
    step = "accessibility"
    accessibility()
    step = "it keeps failing"
    keeps_failing()
    step = "the engine goes away"
    phase(**{"Phase": "grown", "PersonalGiven": True})
    bus_call("ReleaseName", "(s)", (ui.NAME,))
    expect("connecting", "the engine has gone")
    bus_call("RequestName", "(su)", (ui.NAME, 0))
    expect("all-set", "the engine is back")
except Exception as e:          # whatever it is: the check has failed
    note(f"{step}: {type(e).__name__}: {e}")
with open(ui.STATE, encoding="utf-8") as f:
    kept = f.read()
if any(secret in kept for secret in (PASSWORD, "Ann", "ann")):
    note("the screens write the password or the name to a file")

qInstallMessageHandler(None)
print("; ".join(problems)[:400] if problems else
      "all setup screens load; setup can be done with the keyboard alone; an engine that comes back is noticed",
      flush=True)
daemon.kill()
shutil.rmtree(home, True)
os._exit(1 if problems else 0)          # (not through Qt's and GLib's own endings)
