#!/usr/bin/env python3
# smoke-timeout: 900
# smoke-needs: two-screens
"""A PC with two screens (smoke.py --run screens): both show the desktop, each has
a taskbar, the Display page opens and has a button for the main screen, another
screen can be made the main one, and it still is after signing out and in again.
(First real-PC trial, 2026-12-12, point 1. With three or more screens KDE hides
that button behind "Change Screen Priorities...": the card for real PCs has it.)

How it looks is in desktop.png and desktop-screen2.png in the results folder."""
import json
import os
import pwd
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.environ["FLINT_REPO"], "tools", "test", "lib"))
import desktop

PLACE = "/run/flint-check-screens"


def screens():
    out = subprocess.run(["kscreen-doctor", "-j"], capture_output=True, text=True, check=False).stdout
    return [o for o in json.loads(out[out.index("{"):])["outputs"] if o.get("connected")]


def main_screen(found):
    """(KDE counts priorities from 1 = the main screen.)"""
    on = [o for o in found if o.get("enabled")]
    return min(on, key=lambda o: o.get("priority") or 99)["name"] if on else ""


def as_user(part):
    """Run one part of this file in the desktop session; its exit status."""
    return subprocess.run([sys.executable, os.path.abspath(__file__), part], check=False,
                          env=dict(os.environ, FLINT_PART=part)).returncode


part = os.environ.get("FLINT_PART", "")
if os.geteuid() == 0 and not part:
    if os.path.exists(PLACE):
        os.unlink(PLACE)
    with open(PLACE, "w", encoding="utf-8"):
        pass
    who = pwd.getpwnam(os.environ["FLINT_USER"])
    os.chown(PLACE, who.pw_uid, who.pw_gid)
    if as_user("first"):
        desktop.fail("see above: " + (open(PLACE, encoding="utf-8").read().strip() or "the first part failed"))
    # Signing out and in again: the sign-in service starts the session anew.
    subprocess.run(["systemctl", "restart", "sddm.service"], check=True)
    for _ in range(120):
        time.sleep(1)
        if subprocess.run(["pgrep", "-u", os.environ["FLINT_USER"], "-x", "plasmashell"],
                          capture_output=True, check=False).returncode == 0:
            break
    time.sleep(25)
    if as_user("after"):
        desktop.fail("after signing in again: "
                     + (open(PLACE, encoding="utf-8").read().strip() or "the second part failed"))
    print(open(PLACE, encoding="utf-8").read().strip())
    sys.exit(0)

desktop.enter(__file__)


def end(text):
    """What the part above should say."""
    with open(PLACE, "w", encoding="utf-8") as f:
        f.write("; ".join(desktop.problems) or text)
    desktop.done(text)


def panels():
    said = str(desktop.call(
        "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell", "evaluateScript",
        "for (const p of panels()) print(p.screen + ' ' + p.widgets().map(w => w.type).join(',') + '\\n');"))
    print(f"taskbars (screen, what is on them):\n{said}")
    return {line.split()[0] for line in said.splitlines() if "task" in line and line.split()[0] != "-1"}


found = screens()
for o in found:
    print(f"screen {o['name']}: enabled={o.get('enabled')} priority={o.get('priority')} "
          f"pos={o.get('pos')} size={o.get('size')}")
if part == "first":
    if len(found) < 2:
        desktop.fail(f"only {len(found)} screen: is this the run with two (smoke.py --run screens)?")
    if not all(o.get("enabled") for o in found):
        desktop.note("a connected screen stays dark")
    if len(panels()) < len(found):
        desktop.note(f"{len(found)} screens, but a taskbar on {len(panels())} of them")
    before = desktop.windows()
    subprocess.Popen(["systemsettings", "kcm_kscreen"], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    window, _ = desktop.wait_window(before, 30, "systemsettings")
    if not window:
        desktop.note("the Display page doesn't open")
    else:
        time.sleep(5)
        names = [n for n, _ in desktop.buttons(window["pid"])]
        print(f"the Display page ('{window['title']}') has: {names}")
        if not any("primary" in n.lower() or "main" in n.lower() or "priorit" in n.lower() for n in names):
            desktop.note("the Display page has no button for choosing the main screen")
    desktop.close_new(before)
    old = main_screen(found)
    other = next(o["name"] for o in found if o["name"] != old)
    subprocess.run(["kscreen-doctor", f"output.{other}.priority.1"], check=False)
    time.sleep(5)
    now = main_screen(screens())
    print(f"the main screen was {old}, is now {now}")
    if now != other:
        desktop.note(f"the main screen can't be changed: it stays {now}")
    with open(os.path.expanduser("~/.flint-check-main-screen"), "w", encoding="utf-8") as f:
        f.write(other)
    end("changed")
else:
    memory = os.path.expanduser("~/.flint-check-main-screen")
    with open(memory, encoding="utf-8") as f:
        wanted = f.read()
    os.unlink(memory)
    now = main_screen(found)
    if now != wanted:
        desktop.note(f"the main screen chosen before ({wanted}) is forgotten: it is {now}")
    if len(panels()) < len(found):
        desktop.note("a taskbar is missing on one of the screens")
    end(f"{len(found)} screens, each with a taskbar; the main screen can be chosen and stays {now} "
        "after signing in again")
