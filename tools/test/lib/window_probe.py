#!/usr/bin/env python3
"""What a host check (*.host.py) needs to see of the desktop inside the VM, as a
person or a screen reader sees it. It runs as the signed-in user, in the desktop
session, started through the test agent (see window_run() in
checks/47-make-stick-window.last.host.py), and prints JSON:

    windows            every window, as lib/desktop.py's windows() lists them
    tree PID           what program PID shows to a screen reader, in order:
                       [{"role", "name", "states", "depth"}] ("showing" in states:
                       on the screen)
    activate ID        give the keyboard to the window with that internal id, as a
                       click on it would (KWin)
    start NAME LOG     start the app NAME.desktop as the Start menu does (kstart),
                       what kstart says into LOG
    a11y               switch the accessibility bus on, as a screen reader does
    press PID NAME     press the button NAME (a regular expression) of program PID,
                       as a screen reader does (only where a key can't do it)

It sits next to desktop.py and uses it."""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import desktop  # noqa: E402

# AT-SPI's state numbers (AtspiStateType) that the checks read.
STATES = {4: "checked", 8: "enabled", 11: "focusable", 12: "focused", 16: "modal", 22: "selectable",
          23: "selected", 24: "sensitive", 25: "showing"}


def states(thing):
    got = desktop._ask(thing, "Accessible", "GetState") or []
    bits = 0
    for n, word in enumerate(got[:2]):
        bits |= int(word) << (32 * n)
    return [name for bit, name in sorted(STATES.items()) if bits >> bit & 1]


def roots(pid):
    """The accessible applications that belong to program `pid`."""
    import dbus
    found = []
    for app in desktop._children(("org.a11y.atspi.Registry", "/org/a11y/atspi/accessible/root")):
        try:
            owner = int(desktop.a11y().call_blocking("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                                     "org.freedesktop.DBus", "GetConnectionUnixProcessID", "s",
                                                     (app[0],)))
        except dbus.DBusException:
            continue
        if owner == pid:
            found.append(app)
    return found


def tree(pid, most=2500):
    out = []
    for app in roots(pid):
        stack = [(app, 0)]
        while stack and len(out) < most:
            thing, depth = stack.pop()
            role = str(desktop._ask(thing, "Accessible", "GetRoleName") or "")
            now = states(thing)
            out.append({"role": role, "name": desktop._name(thing), "states": now, "depth": depth})
            stack += [(child, depth + 1) for child in reversed(desktop._children(thing))]
    return out


def main():
    what, args = sys.argv[1], sys.argv[2:]
    if what == "windows":
        answer = desktop.windows()
    elif what == "tree":
        answer = tree(int(args[0]))
    elif what == "activate":
        desktop.run_kwin("const all = workspace.windowList ? workspace.windowList() : workspace.clientList();"
                         f"for (const w of all) if (String(w.internalId) === {json.dumps(args[0])}) "
                         "{ w.minimized = false; workspace.activeWindow = w; }")
        answer = True
    elif what == "start":
        with open(args[1], "ab") as log:
            subprocess.Popen(["kstart", "--application", args[0]], stdin=subprocess.DEVNULL, stdout=log,
                             stderr=log, start_new_session=True)
        answer = True
    elif what == "a11y":
        desktop.a11y()
        answer = True
    elif what == "press":
        thing = desktop.wait_button(int(args[0]), args[1], seconds=5)
        answer = bool(thing) and desktop.press(thing)
    else:
        sys.exit(f"window_probe: what is '{what}'?")
    print(json.dumps(answer))


if __name__ == "__main__":
    main()
