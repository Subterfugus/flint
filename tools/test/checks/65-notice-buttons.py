#!/usr/bin/env python3
# smoke-timeout: 600
"""The buttons in Flint's notices work: each notice is shown exactly as
flint-health shows it, its button is clicked through the notification itself, and
what the button promises must be on the screen and STAY there. (The apps these
buttons started were killed a moment later, together with the notice's own
service: first real-PC trial, 2026-12-12, point 6.)"""
import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.environ["FLINT_REPO"], "tools", "test", "lib"))
import desktop
import limits

desktop.enter(__file__)
LIMIT = limits.LIMITS["any_window_s"]
NOTES = ("org.freedesktop.Notifications", "/org/freedesktop/Notifications")

loader = importlib.machinery.SourceFileLoader("flint_health", "/usr/lib/flint/flint-health")
health = importlib.util.module_from_spec(importlib.util.spec_from_loader("flint_health", loader))
loader.exec_module(health)

# notice, its arguments, the button's name in the code, and what must appear:
# words in the window's app, class or title, or a program that must run.
BUTTONS = [
    ("H-3", {"free": 0.9e9}, "files", ("dolphin",), ""),
    ("H-2", {}, "backup", ("flint-backup", "back up flint"), ""),
    ("T-1", {}, "tz", ("systemsettings",), ""),
    ("U-20", {}, "gfx", (), "nothing is left to see"),
    ("", {}, "restart", (), "ksmserver-logout-greeter"),
    ("", {}, "undo", ("polkit", "authentication"), ""),
    ("", {}, "help", ("help", "flint", "brave"), ""),
]


def newest_id():
    """The number the next notification follows (they are counted)."""
    import dbus
    number = int(desktop.call(*NOTES, NOTES[0], "Notify", "Flint check", dbus.UInt32(0), "", "check", "",
                              dbus.Array([], signature="s"), dbus.Dictionary({}, signature="sv"), 1000,
                              signature="susssasa{sv}i"))
    desktop.call(*NOTES, NOTES[0], "CloseNotification", dbus.UInt32(number), signature="u")
    return number


def has_button(text, action):
    return any(key == action for key, _ in text[2])


def find(action):
    """A notice that has this button (the table above may be out of date)."""
    facts = {"backup_tool": os.path.exists(getattr(health, "BACKUP_TOOL", "/usr/bin/flint-backup"))}
    numbers = {"date": "3 December 2026", "free": 0.9e9, "days": 15, "n": 2, "app": "Signal", "gb": 4,
               "name": "SanDisk Ultra", "pc": 3600, "flint": "New York", "kind": "check", "tzkey": "check"}
    for nid in [*health.ORDER, *sorted(health.URGENT)]:
        try:
            if has_button(health.notice_text(nid, facts, numbers), action):
                return nid, numbers, facts
        except (KeyError, TypeError, ValueError):
            continue
    return "", numbers, facts


def running(program):
    return subprocess.run(["pgrep", "-u", str(os.getuid()), "-f", program], capture_output=True,
                          check=False).returncode == 0


def units():
    out = subprocess.run(["systemctl", "--user", "list-units", "--all", "--plain", "--no-legend",
                          "flint-notice-*"], capture_output=True, text=True, check=False).stdout
    return {line.split()[0] for line in out.splitlines() if line.strip()}


worked = []
for wanted, args, action, words, program in BUTTONS:
    nid, numbers, facts = find(action)
    if wanted and has_button(health.notice_text(wanted, facts, {**numbers, **args}), action):
        nid = wanted
    if not nid:
        print(f"no notice has the button '{action}' any more: left out")
        continue
    before, old_units = desktop.windows(), units()
    last = newest_id()
    health.show(nid, {**numbers, **args}, facts, False)
    for _ in range(100):                    # its service waits for the click
        time.sleep(0.2)
        if units() - old_units:
            break
    time.sleep(3)                           # notify-send has sent it
    import dbus
    for number in (last + 1, last + 2):
        try:
            desktop.call(*NOTES, "org.kde.NotificationManager", "InvokeAction",
                         dbus.UInt32(number), action, signature="us")
        except dbus.DBusException as e:
            print(f"    notification {number}: {e.get_dbus_message()}")
    label = next(text for key, text in health.notice_text(nid, facts, {**numbers, **args})[2] if key == action)
    name = f"'{label}' ({nid})"
    if action == "gfx":
        # It only forgets something; what counts is that the whole command ran.
        for _ in range(60):
            if not units() - old_units and not running("pc-graphics forget"):
                break
            time.sleep(0.5)
        log = subprocess.run(["journalctl", "--user", "-b", "-o", "cat", "-n", "200", "-u", "flint-notice-*"],
                             capture_output=True, text=True, check=False).stdout
        if "signal" in log.lower() and "pc-graphics" in log:
            desktop.note(f"{name}: its command was killed")
        else:
            worked.append(label)
        continue
    if words:
        window, took = desktop.wait_window(before, LIMIT, *words)
        there = window is not None
    else:
        start = time.monotonic()
        while not (there := running(program)) and time.monotonic() - start < LIMIT:
            time.sleep(0.3)
        took = time.monotonic() - start
    if not there:
        desktop.note(f"{name}: nothing appears within {LIMIT} s")
        desktop.show(desktop.windows())
    else:
        time.sleep(4)                       # it must not be killed with the notice
        still = (any(w["id"] == window["id"] for w in desktop.windows()) if words else running(program))
        if still:
            print(f"{name}: there after {took:.1f} s, and still there")
            worked.append(label)
        else:
            desktop.note(f"{name}: what it opened was gone again after a few seconds")
    # Away with it, without restarting or undoing anything.
    for leftover in ("ksmserver-logout-greeter", "pkexec /usr/lib/flint/undo-request"):
        subprocess.run(["pkill", "-u", str(os.getuid()), "-f", leftover], check=False)
    desktop.close_new(before)

if len(worked) < 3 and not desktop.problems:
    desktop.note(f"only {len(worked)} buttons could be tried")
desktop.done(f"{len(worked)} buttons in notices do what they say, and what they open stays: {', '.join(worked)}")
