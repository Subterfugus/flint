"""Uses the desktop the way a person does, and sees what a person sees: for the
checks inside the VM that press buttons and wait for windows.

It must run as the signed-in user, in the desktop session. Checks start with:

    #!/usr/bin/env python3
    import os, sys
    sys.path.insert(0, os.path.join(os.environ["FLINT_REPO"], "tools", "test", "lib"))
    import desktop
    desktop.enter(__file__)          # starts this file again as the user

How it presses: through the desktop's accessibility interface (AT-SPI), as a
screen reader does. A button that can't be found or pressed that way is no use to
a blind person either. Starting a pinned app goes through the taskbar's own
shortcut (the Windows key and a number), any other app through KDE's own
launcher, so each gets the "starting" signs and the permission to come to the
front that a click gives it.
How it sees: a small KWin script lists the windows, and which one is in front."""
import json
import os
import pwd
import re
import shutil
import subprocess
import sys
import tempfile
import time

PASS, FAIL, SKIP = 0, 1, 77
problems = []


def done(text):
    """Every check ends here (or in fail())."""
    if problems:
        fail("; ".join(problems)[:700])
    print(text)
    sys.exit(PASS)


def fail(text):
    print(text)
    sys.exit(FAIL)


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


def enter(path):
    """As root: run this file as the user inside the desktop session, and end with
    its result. As the user: go on."""
    if os.geteuid() != 0:
        return
    user = os.environ["FLINT_USER"]
    found = subprocess.run(["pgrep", "-u", user, "-x", "plasmashell"], capture_output=True,
                           text=True, check=False).stdout.split()
    if not found:
        fail("the desktop (plasmashell) isn't running")
    with open(f"/proc/{found[0]}/environ", "rb") as f:
        env = dict(x.split(b"=", 1) for x in f.read().split(b"\0") if b"=" in x)
    env = {k.decode(): v.decode("utf-8", "replace") for k, v in env.items()}
    for name, value in os.environ.items():
        if name.startswith("FLINT_"):
            env[name] = value
    # Programs started from here show their buttons to AT-SPI from the start.
    env["QT_LINUX_ACCESSIBILITY_ALWAYS_ON"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    who = pwd.getpwnam(user)
    with open(path, "rb") as f:         # (root's folders may be closed to the user)
        code = f.read()
    copy = tempfile.mkdtemp(prefix="flint-check-")
    name = os.path.join(copy, os.path.basename(path))
    with open(name, "wb") as f:
        f.write(code)
    for p in (copy, name):
        os.chown(p, who.pw_uid, who.pw_gid)
    env["FLINT_CHECK_FOLDER"] = copy
    check = subprocess.Popen(["runuser", "-u", user, "--", "env", "-i",
                              *(f"{k}={v}" for k, v in env.items()), "python3", name],
                             cwd=who.pw_dir, stdin=subprocess.DEVNULL)
    wish = os.path.join(copy, "forget-files")
    while check.poll() is None:         # (forget_files() below: only root can)
        if os.path.exists(wish):
            os.sync()
            with open("/proc/sys/vm/drop_caches", "w", encoding="ascii") as f:
                f.write("3")
            os.unlink(wish)
        time.sleep(0.1)
    shutil.rmtree(copy, ignore_errors=True)
    sys.exit(check.returncode if check.returncode >= 0 else FAIL)


# --- D-Bus -------------------------------------------------------------------------

_bus = None


def bus():
    global _bus
    if _bus is None:
        import dbus
        import dbus.mainloop.glib
        dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
        _bus = dbus.SessionBus()
    return _bus


def call(service, path, interface, method, *args, on=None, **kwargs):
    thing = (on or bus()).get_object(service, path, introspect=False)
    return thing.get_dbus_method(method, interface)(*args, timeout=kwargs.pop("timeout", 15), **kwargs)


# --- Windows ---------------------------------------------------------------------------

KWIN = """
const all = workspace.windowList ? workspace.windowList() : workspace.clientList();
const front = workspace.activeWindow !== undefined ? workspace.activeWindow : workspace.activeClient;
const list = all.filter(w => w.managed !== false && !w.desktopWindow && !w.dock && !w.popupWindow && !w.notification
                          && !w.criticalNotification && !w.onScreenDisplay && !w.tooltip).map(w => ({
    id: String(w.internalId), app: String(w.desktopFileName), kind: String(w.resourceClass),
    title: String(w.caption), screen: w.output ? String(w.output.name) : "",
    minimized: w.minimized, dialog: w.dialog, pid: w.pid, front: front !== null && w === front,
    x: w.frameGeometry.x, y: w.frameGeometry.y, width: w.frameGeometry.width, height: w.frameGeometry.height}));
callDBus("%s", "/check", "org.flint.Check", "Windows", JSON.stringify(list));
"""
_listener = None


def windows():
    """Every window a person can see or has minimized, as dictionaries (see KWIN)."""
    global _listener
    import dbus
    import dbus.service
    from gi.repository import GLib
    loop = GLib.MainLoop()
    if _listener is None:
        class Listener(dbus.service.Object):
            answer, loop = None, None

            @dbus.service.method("org.flint.Check", in_signature="s")
            def Windows(self, text):            # noqa: N802
                Listener.answer = json.loads(str(text))
                if Listener.loop:
                    Listener.loop.quit()
        _listener = Listener
        _listener.thing = Listener(bus(), "/check")
    _listener.answer, _listener.loop = None, loop
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(KWIN % bus().get_unique_name())
    name = f"flint-check-{os.getpid()}"
    scripting = ("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting")
    try:
        number = int(call(*scripting, "loadScript", f.name, name, signature="ss"))
        if number < 0:
            call(*scripting, "unloadScript", name)
            number = int(call(*scripting, "loadScript", f.name, name, signature="ss"))
        call("org.kde.KWin", f"/Scripting/Script{number}", "org.kde.kwin.Script", "run")
        GLib.timeout_add_seconds(15, loop.quit)
        if _listener.answer is None:
            loop.run()
        call(*scripting, "unloadScript", name)
    finally:
        os.unlink(f.name)
    if _listener.answer is None:
        raise RuntimeError("KWin didn't list its windows")
    return _listener.answer


def in_front():
    return next((w for w in windows() if w["front"]), None)


def is_app(window, *words):
    said = f"{window['app']} {window['kind']} {window['title']}".lower()
    return any(w.lower() in said for w in words)


def show(listed):
    for w in listed:
        print(f"    {'*' if w['front'] else ' '} {w['app'] or w['kind']}: {w['title']!r} on {w['screen']}")


def wait_window(old, seconds, *words, in_front_too=False):
    """Until there is a window that wasn't in `old` (a list from windows()), whose
    app, class or title has one of `words` (any window without words).
    Returns (the window or None, the seconds it took)."""
    known = {w["id"] for w in old}
    start = time.monotonic()
    while True:
        for w in windows():
            if (w["id"] not in known or (in_front_too and w["front"])) and (not words or is_app(w, *words)):
                return w, time.monotonic() - start
        if time.monotonic() - start > seconds:
            return None, time.monotonic() - start
        time.sleep(0.25)


def close_new(old):
    """Close every window that wasn't in `old`, as a click on its X does; what is
    still there after ten seconds (a question, say) is ended."""
    known = {w["id"] for w in old}
    for attempt in range(6):
        extra = [w for w in windows() if w["id"] not in known]
        if not extra:
            return
        for w in extra:
            if attempt < 4:
                script = ("const all = workspace.windowList ? workspace.windowList() : workspace.clientList();"
                          f"for (const w of all) if (String(w.internalId) === '{w['id']}') w.closeWindow();")
                run_kwin(script)
            elif w["pid"] > 1:
                subprocess.run(["kill", str(int(w["pid"]))], check=False)
        time.sleep(2)


def run_kwin(script):
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(script)
    name = f"flint-check-run-{os.getpid()}"
    scripting = ("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting")
    try:
        number = int(call(*scripting, "loadScript", f.name, name, signature="ss"))
        call("org.kde.KWin", f"/Scripting/Script{number}", "org.kde.kwin.Script", "run")
        time.sleep(0.3)
        call(*scripting, "unloadScript", name)
    finally:
        os.unlink(f.name)


# --- Starting apps ---------------------------------------------------------------------

def start(desktop_file):
    """As a click in the Start menu does."""
    subprocess.Popen(["kstart", "--application", desktop_file.removesuffix(".desktop")],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def taskbar():
    """The pinned apps of the taskbar, in order, those that are installed."""
    script = """
for (const p of panels()) for (const w of p.widgets())
    if (String(w.type).indexOf("taskmanager") >= 0 || String(w.type).indexOf("icontasks") >= 0) {
        w.currentConfigGroup = ["General"];
        print(String(w.readConfig("launchers", "")) + "\\n");
    }"""
    said = str(call("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell", "evaluateScript", script))
    line = next((x for x in said.splitlines() if x.strip()), "")
    names = [re.sub(r"^(\[.*\])?applications:", "", x).strip() for x in line.split(",") if x.strip()]
    return [n for n in names if app_file(n)]


def app_file(name):
    folders = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")
    folders.insert(0, os.path.expanduser("~/.local/share"))
    for folder in folders + ["/var/lib/flatpak/exports/share"]:
        path = os.path.join(folder, "applications", name)
        if os.path.exists(path):
            return path
    return ""


def press_taskbar(desktop_file):
    """What the Windows key and the app's number do. False if it isn't pinned."""
    pinned = taskbar()
    if desktop_file not in pinned[:10]:
        return False
    call("org.kde.kglobalaccel", "/component/plasmashell", "org.kde.kglobalaccel.Component",
         "invokeShortcut", f"activate task manager entry {pinned.index(desktop_file) + 1}", signature="s")
    return True


def forget_files():
    """Programs are read from the stick again, as at the first start of the day."""
    wish = os.path.join(os.environ["FLINT_CHECK_FOLDER"], "forget-files")
    with open(wish, "w", encoding="ascii"):
        pass
    for _ in range(600):
        if not os.path.exists(wish):
            return
        time.sleep(0.1)
    note("the memory couldn't be emptied of files: the times say nothing")


# --- Buttons -----------------------------------------------------------------------------

ATSPI = "org.a11y.atspi."
_a11y = None


def a11y():
    """The accessibility bus, switched on as a screen reader does."""
    global _a11y
    if _a11y is None:
        import dbus
        import dbus.bus
        bus()
        call("org.a11y.Bus", "/org/a11y/bus", "org.freedesktop.DBus.Properties", "Set",
             "org.a11y.Status", "IsEnabled", dbus.Boolean(True), signature="ssv")
        address = str(call("org.a11y.Bus", "/org/a11y/bus", "org.a11y.Bus", "GetAddress"))
        _a11y = dbus.bus.BusConnection(address)
    return _a11y


def _ask(thing, interface, method, *args, **kwargs):
    import dbus
    try:
        return call(thing[0], thing[1], ATSPI + interface, method, *args, on=a11y(), timeout=5, **kwargs)
    except dbus.DBusException:
        return None


def _name(thing):
    import dbus
    try:
        return str(call(thing[0], thing[1], "org.freedesktop.DBus.Properties", "Get",
                        ATSPI + "Accessible", "Name", on=a11y(), timeout=5, signature="ss"))
    except dbus.DBusException:
        return ""


def _children(thing):
    return [(str(a), str(b)) for a, b in _ask(thing, "Accessible", "GetChildren") or []]


def _showing(thing):
    state = _ask(thing, "Accessible", "GetState")
    return bool(state) and bool(int(state[0]) >> 25 & 1)        # ATSPI_STATE_SHOWING


ROLES = ("push button", "button", "link", "menu item", "toggle button", "list item")


def buttons(pid, most=3000):
    """The buttons on show in the program `pid`: [(name, thing), ...]."""
    import dbus
    found, looked = [], 0
    root = ("org.a11y.atspi.Registry", "/org/a11y/atspi/accessible/root")
    for app in _children(root):
        try:
            owner = int(a11y().call_blocking("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                             "org.freedesktop.DBus", "GetConnectionUnixProcessID", "s", (app[0],)))
        except dbus.DBusException:
            continue
        if owner != pid:
            continue
        queue = [app]
        while queue and looked < most:
            thing = queue.pop(0)
            looked += 1
            role = str(_ask(thing, "Accessible", "GetRoleName") or "")
            if role in ROLES and _showing(thing):
                name = _name(thing)
                if name:
                    found.append((name, thing))
            queue += _children(thing)
    return found


def wait_button(pid, name, seconds=20):
    """The button of that name (a regular expression) in program `pid`, or None."""
    end = time.monotonic() + seconds
    while True:
        for said, thing in buttons(pid):
            if re.fullmatch(name, said.replace("&", "")):
                return thing
        if time.monotonic() > end:
            return None
        time.sleep(1)


def press(thing):
    """Press it. False if it can't be pressed."""
    actions = _ask(thing, "Action", "GetActions") or []
    names = [str(a[0]).lower() for a in actions]
    for wanted in ("press", "click", "activate", "toggle"):
        if wanted in names:
            return bool(_ask(thing, "Action", "DoAction", names.index(wanted), signature="i"))
    return bool(names) and bool(_ask(thing, "Action", "DoAction", 0, signature="i"))
