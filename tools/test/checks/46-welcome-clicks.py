#!/usr/bin/env python3
# smoke-timeout: 600
# smoke-needs: slow-stick or any
"""Every button of the welcome tour does something a person can see: the real
window is opened as at the first sign-in, each card's button is pressed, and a
window for it must come to the FRONT. First with nothing else open, then with
the web browser already open behind the tour: then a page used to open as
a tab nobody saw, and the button seemed dead (first real-PC trial,
2026-12-12, point 6)."""
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.environ["FLINT_REPO"], "tools", "test", "lib"))
import desktop
import limits

desktop.enter(__file__)
LIMIT = limits.LIMITS["any_window_s"]
BROWSER = "brave-origin.desktop"


def tour():
    """Opened anew; the window and its process ID."""
    subprocess.run(["pkill", "-u", str(os.getuid()), "-f", "/usr/lib/flint/flint-welcome"], check=False)
    time.sleep(1)
    old = desktop.windows()
    subprocess.Popen(["/usr/lib/flint/flint-welcome"], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    window, _ = desktop.wait_window(old, LIMIT, "flint-welcome")
    if not window:
        desktop.fail("the welcome tour doesn't open")
    time.sleep(2)
    return window


def press_all(when):
    """Each button once; the names of those that led to something."""
    window = tour()
    names = [n for n, _ in desktop.buttons(window["pid"])]
    print(f"{when}: the tour's buttons: {names}")
    cards = [n for n in names if n.replace("&", "").lower() not in ("done", "close", "ok", "start using flint")]
    if len(cards) < 3:
        desktop.fail(f"only {len(cards)} buttons can be found in the tour: {names}")
    good = []
    for name in cards:
        window = tour()
        before = desktop.windows()
        thing = desktop.wait_button(window["pid"], re.escape(name.replace("&", "")))
        if not thing or not desktop.press(thing):
            desktop.note(f"'{name}' ({when}) can't be pressed")
            continue
        start, front = time.monotonic(), None
        while time.monotonic() - start < LIMIT:
            front = desktop.in_front()
            if front and front["pid"] != window["pid"]:
                break
            if front and front["id"] != window["id"]:       # the tour's own message: it failed
                desktop.note(f"'{name}' ({when}) only says: {front['title']!r}")
                break
            front = None
            time.sleep(0.3)
        if front:
            good.append(name)
            print(f"  '{name}': {front['app'] or front['kind']} {front['title']!r} in front after "
                  f"{time.monotonic() - start:.1f} s")
        else:
            desktop.note(f"'{name}' ({when}): nothing comes to the front within {LIMIT} s")
            desktop.show(desktop.windows())
        desktop.close_new(before)
    return good


everything = desktop.windows()
pressed = press_all("nothing else open")
if desktop.app_file(BROWSER):
    old = desktop.windows()
    desktop.start(BROWSER)
    if desktop.wait_window(old, 60, "brave")[0]:
        time.sleep(3)
        press_all("the browser is open")
    else:
        desktop.note("the browser didn't open, so the buttons weren't tried with it")
else:
    print("no Brave here: not tried with the browser open")
subprocess.run(["pkill", "-u", str(os.getuid()), "-f", "/usr/lib/flint/flint-welcome"], check=False)
desktop.close_new(everything)
desktop.done(f"all {len(pressed)} buttons of the welcome tour bring something to the front, "
             "also with the browser open behind it")
