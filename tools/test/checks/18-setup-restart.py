#!/usr/bin/python3
# smoke-timeout: 300
"""First setup across the restart that tests the password (first-use review,
findings 3 and 13). The setup screens live in memory, so after the restart they
start with nothing. Here each start of the screens is a new process with an
empty home folder, against a pretend engine on a private D-Bus that keeps what
it is given, as the real one does in its state file:

  * English in the Netherlands with the suggested keyboard, the largest text,
    high contrast and the screen reader: before the restart the screens warn
    that the start-up screen can't speak; after it, the first screen is in the
    largest text and high contrast, the screen reader runs, the Netherlands
    and Amsterdam are offered, and the answers for the new account carry all
    of it; the account's settings have it.
  * Nothing kept (an engine before 2026-12-16): the country is asked again,
    not guessed as the United States.
  * The on-screen keyboard kept: the screens start again with it.
  * The engine (flint-setupd) keeps only these choices, never a name, checks
    them, gives them back after its own restart and forgets them at the end."""
import atexit
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types

sys.dont_write_bytecode = True
UI = "/usr/lib/flint/flint-setup-ui"
ENGINE = "/usr/lib/flint/flint-setupd"
INTERFACE = "/usr/share/dbus-1/interfaces/org.flint.Setup1.xml"
PASSWORD = "twiddle hardly corrosive scrimmage"
NAME, PATH = "org.flint.Setup1", "/org/flint/Setup1"
CHOSEN = {"text_size": "largest", "high_contrast": True, "screen_reader": True, "country": "NL"}
problems = []


def note(text):
    print("PROBLEM:", text, flush=True)
    problems.append(text)


def load(path, name):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


def variant(kind, value):
    from gi.repository import GLib
    if kind == "a{sv}":
        value = {k: GLib.Variant("b" if isinstance(v, bool) else "s", v) for k, v in value.items()}
    return GLib.Variant(kind, value)


# =============================================================================================
#  One start of the screens (a child process): python3 THIS --screens MODE
# =============================================================================================

def screens(mode):
    os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", LANG="C.UTF-8")
    os.environ.pop("QT_IM_MODULE", None)
    ui = load(UI, "flint_setup_ui")
    from gi.repository import GLib                          # noqa: F401 (after the UI, as it wants)
    from PySide6.QtCore import QEvent, QLocale, QObject, Qt, QUrl, qInstallMessageHandler
    from PySide6.QtGui import QGuiApplication, QKeyEvent
    from PySide6.QtQml import QQmlApplicationEngine

    report = {"mode": mode, "problems": []}

    def trouble(text):
        report["problems"].append(text)

    def message(_kind, _context, text):
        if "setup-ui/" in text:
            trouble(f"a screen says: {text}")

    qInstallMessageHandler(message)
    app = QGuiApplication([])
    QLocale.setDefault(QLocale("en_US"))
    setup = ui.Setup(ui.Link())
    again = []
    setup.start_again = lambda: again.append(True)
    engine = QQmlApplicationEngine()
    engine.setInitialProperties({"setup": setup})
    engine.load(QUrl.fromLocalFile(f"{ui.QML}/Main.qml"))
    if not engine.rootObjects():
        print("RESULT " + json.dumps({"mode": mode, "problems": ["the screens can't be loaded"]}), flush=True)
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
            trouble(f"{what}: the screen is '{setup.page}', not '{page}'")
        pump(0.5)

    def press(*keys):
        for key, text in keys:
            for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
                app.sendEvent(window, QKeyEvent(kind, key, Qt.KeyboardModifier.NoModifier, text))
            pump(0.03)

    def typed(text):
        press(*((Qt.Key.Key_Space if c == " " else Qt.Key(ord(c.upper())), c) for c in text))

    def notices():
        """The visible notices about the start-up screen, by their text."""
        return [o.property("body") for o in window.findChildren(QObject)
                if o.property("title") == "Before you restart" and o.property("visible")]

    enter, tab = (Qt.Key.Key_Return, "\r"), (Qt.Key.Key_Tab, "\t")
    try:
        if mode == "before":
            expect("language", "the first screen")
            typed("english")
            press(enter)
            expect("country", "after the language")
            typed("netherlands")
            press(enter)
            expect("keyboard", "after the country")
            press(enter)                    # the suggested one
            expect("try-keyboard", "after the keyboard")
            typed("abc")
            press(enter)
            expect("password", "after trying the keyboard")
            typed(PASSWORD)
            press(tab, tab, tab)
            typed(PASSWORD)
            press(enter)
            expect("check", "after the password")
            report["notice_without_aids"] = notices()
            setup.setTextSize(2)
            setup.setContrast(True)
            setup.setReader(True)
            pump(1)
            report["notice"] = notices()
            press(enter)
            expect("getting-ready", "after 'Restart now'")
        elif mode in ("after", "unknown-country"):
            expect("name", "the first screen after the restart")
            pump(1)
            report["access"] = dict(setup.accessibility)
            report["reader_runs"] = setup.reader is not None and setup.reader.poll() is None
            typed("Ann Smith")
            press(enter)
            expect("place", "after the name")
            report["place_country"] = setup.state["country"]
            if mode == "after":
                press(enter)
                expect("look", "after the place")
                press(enter)
                expect("privacy", "after the look")
                press(enter)
                expect("waiting", "after the privacy facts")
        elif mode == "touch":
            end = time.monotonic() + 20
            while not again and time.monotonic() < end:
                pump(0.05)
            report["started_again"] = bool(again)
            with open(ui.STATE, encoding="utf-8") as f:
                report["kept"] = json.load(f)
        pump(1)
        with open(ui.STATE, encoding="utf-8") as f:
            kept = f.read()
        if any(secret in kept for secret in (PASSWORD, "Ann", "ann")):
            trouble("the screens wrote the password or the name to a file")
    except Exception as e:              # whatever it is: the check has failed
        trouble(f"{type(e).__name__}: {e}")
    setup.stop_reader()
    qInstallMessageHandler(None)
    print("RESULT " + json.dumps(report), flush=True)
    os._exit(0)


if len(sys.argv) == 3 and sys.argv[1] == "--screens":
    screens(sys.argv[2])


# =============================================================================================
#  The engine's side, without D-Bus: flint-setupd on a state file of its own
# =============================================================================================

sys.path.insert(0, "/usr/lib/flint")
work = tempfile.mkdtemp(prefix="flint-restart-")
atexit.register(shutil.rmtree, work, True)


def engine_side():
    setupd = load(ENGINE, "flint_setupd")
    steps, setup_state = setupd.steps, setupd.setup_state
    from gi.repository import Gio, GLib
    os.makedirs(f"{work}/handover")
    path = f"{work}/handover/state"
    with open(path, "w", encoding="utf-8") as f:
        f.write("phase=locale-set\nlocale=en_US.UTF-8\nkbd_layout=us\nkbd_variant=intl\n")
    real_state = setup_state.State
    setupd.setup_state = types.SimpleNamespace(State=lambda: real_state(path))
    setupd.fl.started_with_key_file = lambda: True
    sent = []
    bus = types.SimpleNamespace(emit_signal=lambda *a: sent.append(a))

    def refused(engine, choices, wanted):
        try:
            engine.call("RememberChoices", (choices,))
        except setupd.Problem as e:
            if (e.name.rpartition(".")[2], str(e)) != wanted:
                note(f"RememberChoices({choices}) was refused with {e.name} {e}, not {wanted}")
            return
        note(f"RememberChoices({choices}) was accepted")

    def on_file():
        with open(path, encoding="utf-8") as f:
            return f.read()

    engine = setupd.Engine(bus, None)
    with open(INTERFACE, encoding="utf-8") as f:
        interface = Gio.DBusNodeInfo.new_for_xml(f.read()).interfaces[0]
    if {k: v[0] for k, v in engine.properties().items()} != {p.name: p.signature for p in interface.properties} \
            or {*setupd.PHASES_FOR, "SupplyPassphrase", "PowerOff", "Restart"} != {m.name for m in interface.methods}:
        note("flint-setupd and its interface file don't fit together")

    engine.call("RememberChoices", ({**CHOSEN, "touch_keyboard": False, "full_name": "Ann Smith",
                                     "user_name": "ann"},))
    text = on_file()
    for line in ("carry_text_size=largest", "carry_high_contrast=yes", "carry_screen_reader=yes",
                 "carry_country=NL", "kbd_variant=intl"):
        if line not in text.splitlines():
            note(f"the state file has no line {line}: {text!r}")
    if "Ann" in text or "ann" in text or "touch" in text:
        note(f"the state file has more than the choices that are on: {text!r}")
    announced = len(sent)
    engine.announce()
    if len(sent) != announced:
        note("Choices was announced again without a change")

    # As after a restart: a new engine, from the file.
    engine = setupd.Engine(bus, None)
    got = GLib.Variant(*engine.properties()["Choices"]).unpack()
    if got != CHOSEN:
        note(f"after a restart the engine gives back {got}, not {CHOSEN}")

    refused(engine, {"text_size": "huge"}, ("BadValue", "text_size"))
    refused(engine, {"country": "nl"}, ("BadValue", "country"))
    refused(engine, {"screen_reader": "yes"}, ("BadValue", "screen_reader"))
    engine.job = "finish"
    refused(engine, {}, ("Busy", "finish"))
    engine.job = ""
    if "carry_country=NL" not in on_file():
        note("a refused RememberChoices changed what was kept")

    engine.call("RememberChoices", ({"high_contrast": True},))
    if [line for line in on_file().splitlines() if line.startswith("carry_")] != ["carry_high_contrast=yes"]:
        note(f"RememberChoices doesn't replace what was kept: {on_file()!r}")

    # The end of setup (steps.finish, steps.housekeeping) forgets them.
    engine.state.set(phase="finalized", **steps.forget_carried())
    if "carry_" in on_file() or "kbd_variant=intl" not in on_file():
        note(f"at the end of setup the state file is {on_file()!r}")
    refused(engine, {"high_contrast": True}, ("WrongPhase", "finalized"))
    return steps


steps = None
try:
    steps = engine_side()
except Exception as e:
    note(f"the engine: {type(e).__name__}: {e}")


# =============================================================================================
#  The screens' side: a pretend engine on a private bus, the screens started three times
# =============================================================================================

with open(f"{work}/bus.conf", "w", encoding="utf-8") as f:
    f.write(f"""<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:dir={work}</listen><policy context="default">
<allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/><allow user="*"/>
</policy></busconfig>""")
daemon = subprocess.Popen(["dbus-daemon", f"--config-file={work}/bus.conf", "--print-address", "--nofork"],
                          stdout=subprocess.PIPE, text=True)
atexit.register(daemon.kill)
address = daemon.stdout.readline().strip()
os.environ.update(DBUS_SYSTEM_BUS_ADDRESS=address, DBUS_SESSION_BUS_ADDRESS=address)
# A pretend screen reader and speech, so that nothing speaks: they only have to run.
os.makedirs(f"{work}/bin")
for program, body in (("orca", "exec sleep 600"), ("spd-say", "exit 0")):
    with open(f"{work}/bin/{program}", "w", encoding="utf-8") as f:
        f.write(f"#!/bin/sh\n{body}\n")
    os.chmod(f"{work}/bin/{program}", 0o755)
os.environ["PATH"] = f"{work}/bin:{os.environ['PATH']}"

from gi.repository import Gio, GLib                         # noqa: E402

with open(INTERFACE, encoding="utf-8") as f:
    interface = Gio.DBusNodeInfo.new_for_xml(f.read()).interfaces[0]
KINDS = {p.name: p.signature for p in interface.properties}
FRESH = {"Phase": "factory", "UnlockedBy": "key", "Job": "", "LastProgress": ("", -1.0, -1),
         "NeedsPassphrase": False, "PersonalGiven": False, "Error": "", "Interruptions": 0, "TailState": "",
         "DiskSize": 64 * 10**9, "SlowPort": False, "SlowStick": False, "Locale": "", "Keyboard": "",
         "BootKeyboard": "us:", "Choices": {}}
if set(KINDS) != set(FRESH):
    note("the engine's properties have changed: this check has to follow")
values, calls = dict(FRESH), []
lock = threading.Lock()
bus = Gio.DBusConnection.new_for_address_sync(
    address, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
    None, None)


def change(**new):
    with lock:
        values.update(new)
    bus.emit_signal(None, PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged", GLib.Variant(
        "(sa{sv}as)", (NAME, {k: variant(KINDS[k], v) for k, v in new.items()}, [])))


def finished(job):
    bus.emit_signal(None, PATH, NAME, "JobFinished", GLib.Variant("(sbs)", (job, True, "")))


def called(_bus, _sender, _path, _interface, method, arguments, invocation):
    given = arguments.unpack()
    with lock:
        calls.append((method, given))
    invocation.return_value(None)
    if method == "SetLocale":
        change(Phase="locale-set", Locale=given[0])
        finished("locale")
    elif method == "SetKeyboard":
        change(Phase="locale-set", Keyboard=":".join(given), BootKeyboard=":".join(g.split(",")[0] for g in given))
        finished("keyboard")
    elif method == "PrepareCheck":
        change(Phase="preparing", Job="check")
    elif method == "RememberChoices":
        change(Choices=given[0])
    elif method == "SetPersonal":
        change(PersonalGiven=True)


bus.register_object(PATH, interface, called, lambda *a: variant(KINDS[a[4]], values[a[4]]), None)
bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName",
              GLib.Variant("(su)", (NAME, 0)), None, Gio.DBusCallFlags.NONE, 5000, None)
threading.Thread(target=GLib.MainLoop().run, daemon=True).start()


def start_screens(mode, **engine):
    """The screens once, as a new process with nothing in memory."""
    with lock:
        values.clear()
        values.update({**FRESH, **engine})
        calls.clear()
    home = tempfile.mkdtemp(prefix="home-", dir=work)
    done = subprocess.run([sys.executable, os.path.abspath(__file__), "--screens", mode],
                          env={**os.environ, "HOME": home}, capture_output=True, text=True, timeout=240,
                          check=False)
    lines = [line for line in done.stdout.splitlines() if line.startswith("RESULT ")]
    if not lines:
        note(f"{mode}: the screens ended without a result ({done.returncode}): {done.stderr[-600:]}")
        return {}
    report = json.loads(lines[-1][7:])
    for problem in report["problems"]:
        note(f"{mode}: {problem}")
    return report


def last(method):
    sent = [given[0] for m, given in calls if m == method]
    return sent[-1] if sent else None


# 1. Before the restart: English in the Netherlands, the largest text, high contrast, the screen reader.
before = start_screens("before")
if before:
    if before.get("notice_without_aids"):
        note(f"the warning about the start-up screen is there without speech or the on-screen keyboard: "
             f"{before['notice_without_aids']}")
    if len(before.get("notice", [])) != 1 or "can't speak" not in before["notice"][0]:
        note(f"before the restart, with the screen reader on, the warning is {before.get('notice')}")
    kept = dict(values["Choices"])
    if kept != CHOSEN:
        note(f"before the restart the engine was asked to keep {kept}, not {CHOSEN}")
    if any(m == "PrepareCheck" for m, _ in calls) is False:
        note("'Restart now' didn't ask the engine for the check")
    for method, given in calls:
        if method == "RememberChoices" and set(given[0]) - {"text_size", "high_contrast", "screen_reader",
                                                            "touch_keyboard", "country"}:
            note(f"the screens asked the engine to keep {given[0]}")
    locale, keyboard = values["Locale"], values["Keyboard"]
else:
    kept, locale, keyboard = dict(CHOSEN), "en_US.UTF-8", "us:intl"

# 2. After the restart: what the engine kept, and nothing in the screens' memory.
after = start_screens("after", Phase="reencrypting", UnlockedBy="password", Job="secure",
                      LastProgress=("securing", 0.1, 900), Locale=locale, Keyboard=keyboard,
                      BootKeyboard=keyboard.split(",")[0] if "," in keyboard.partition(":")[0] else keyboard,
                      Choices=kept)
answers = last("SetPersonal")
if after:
    access = after.get("access", {})
    if (access.get("text"), access.get("contrast"), access.get("reader")) != (2, True, True):
        note(f"after the restart the first screen has {access}, not the largest text, high contrast and "
             "the screen reader")
    if not after.get("reader_runs"):
        note("after the restart the screen reader doesn't run")
    if after.get("place_country") != "NL":
        note(f"after the restart the place offered is {after.get('place_country')!r}, not the Netherlands")
    wanted = {"text_size": "largest", "high_contrast": True, "screen_reader": True, "country": "NL",
              "startup_look": "obsidian",
              "timezone": "Europe/Amsterdam"}
    if not answers or any(answers.get(k) != v for k, v in wanted.items()):
        note(f"after the restart the engine was given {answers}, not {wanted} for the new account")
    if dict(values["Choices"]) != CHOSEN:
        note(f"after the restart the engine keeps {dict(values['Choices'])}, not {CHOSEN}")

# 3. The new account's settings, from those answers (setup_steps.write_user_settings, as make_account).
if steps is not None and answers:
    try:
        account = f"{work}/account"
        os.makedirs(account)
        steps.FIRST_LOGIN = f"{work}/first-login"
        steps.STARTUP_LOOK = f"{work}/startup-look"
        steps.make_locales = lambda names: None
        steps.pwd = types.SimpleNamespace(getpwnam=lambda name: types.SimpleNamespace(
            pw_dir=account, pw_uid=os.getuid(), pw_gid=os.getgid(), pw_name=name))
        real_write = steps.fl.write_file
        steps.fl.write_file = lambda path, *a, **k: real_write(path, *a, **k) if path.startswith(work) else None
        state = types.SimpleNamespace(get=lambda key, default="": {
            "locale": locale, "kbd_layout": keyboard.partition(":")[0],
            "kbd_variant": keyboard.partition(":")[2]}.get(key, default))
        def read(name):
            try:
                with open(name, encoding="utf-8") as f:
                    return f.read()
            except OSError:
                return ""

        try:
            steps.write_user_settings(state, answers)
            if read(steps.STARTUP_LOOK) != "obsidian\n":
                note("the default start-up picture was not saved")
            steps.write_user_settings(state, {**answers, "startup_look": "afterglow"})
            if read(steps.STARTUP_LOOK) != "afterglow\n":
                note("the chosen start-up picture was not saved")
        finally:
            steps.fl.write_file = real_write
        if "Noto Sans,16," not in read(f"{account}/.config/kdeglobals"):
            note("the new account doesn't have the largest text")
        if "Enabled=true" not in read(f"{account}/.config/kaccessrc"):
            note("the new account doesn't start the screen reader")
        if "high_contrast=yes" not in read(f"{work}/first-login/ann.conf"):
            note("the new account doesn't get high contrast")
    except Exception as e:
        note(f"the account's settings: {type(e).__name__}: {e}")

# 4. Nothing kept (an engine before 2026-12-16, or a stick set up before): English
#    with the American keyboard says nothing about the country, so it's asked.
other = start_screens("unknown-country", Phase="reencrypting", UnlockedBy="password", Job="secure",
                      LastProgress=("securing", 0.1, 900), Locale="en_US.UTF-8", Keyboard="us:intl",
                      BootKeyboard="us:intl")
if other and other.get("place_country") != "":
    note(f"with nothing kept, the place offered is {other.get('place_country')!r} instead of asking")
if other and other.get("access", {}).get("text") != 0:
    note(f"with nothing kept, the screens have {other.get('access')}")

# 5. The on-screen keyboard kept: the screens start again with it (Qt takes it only at its start).
touch = start_screens("touch", Phase="reencrypting", UnlockedBy="password", Job="secure",
                      LastProgress=("securing", 0.1, 900), Locale="en_US.UTF-8", Keyboard="us:intl",
                      BootKeyboard="us:intl", Choices={"touch_keyboard": True, "screen_reader": True})
if touch:
    if not touch.get("started_again"):
        note("with the on-screen keyboard kept, the screens didn't start again")
    if not (touch.get("kept", {}).get("touch_keyboard") is True and touch.get("kept", {}).get("reader") is True):
        note(f"before starting again, the screens kept {touch.get('kept')}")

daemon.kill()
print("; ".join(problems)[:400] if problems else
      "after the password restart, setup's screens come back with the accessibility and the country chosen "
      "before it, and the new account has them; the engine keeps nothing else and forgets them at the end",
      flush=True)
os._exit(1 if problems else 0)
