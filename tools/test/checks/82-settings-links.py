#!/usr/bin/env python3
# smoke-timeout: 600
"""Links between Settings' pages lead somewhere: the page Settings opens on is
opened as from the Start menu, and every button on it that promises another page is
pressed; the window's title must change. (It had a "Global Theme" button for a page
Flint hides, and the click did nothing: first real-PC trial, 2026-12-12, point 6.)
Then the pages people look for first are opened by name and must come up."""
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.environ["FLINT_REPO"], "tools", "test", "lib"))
import desktop
import limits

desktop.enter(__file__)
LIMIT = limits.LIMITS["settings_window_s"]
# The buttons of the first page that open another one, by what KDE calls them.
LINKS = r"(?i)wallpaper.*|global theme.*|.*theme.*|more .*settings.*|.*screen priorit.*"
# Pages by name: what the title says then.
PAGES = {"kcm_kscreen": r"(?i)display|screen|monitor", "kcm_wallpaper": r"(?i)wallpaper",
         "kcm_networkmanagement": r"(?i)wi-?fi|network|connection", "kcm_pulseaudio": r"(?i)sound|audio",
         "kcm_printer_manager": r"(?i)printer", "kcm_updates": r"(?i)update", "kcm_clock": r"(?i)date|time"}


def settings(page=""):
    """Settings, opened anew; its window."""
    subprocess.run(["pkill", "-u", str(os.getuid()), "-x", "systemsettings"], check=False)
    for _ in range(20):
        if subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "systemsettings"],
                          capture_output=True, check=False).returncode:
            break
        time.sleep(0.5)
    old = desktop.windows()
    if page:
        subprocess.Popen(["systemsettings", page], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        desktop.start("systemsettings.desktop")
    window, _ = desktop.wait_window(old, LIMIT, "systemsettings")
    if not window:
        desktop.fail(f"Settings {page} shows no window within {LIMIT} s")
    time.sleep(3)
    return window


def title(window):
    return next((w["title"] for w in desktop.windows() if w["id"] == window["id"]), "")


everything = desktop.windows()
window = settings()
first = title(window)
names = [n for n, _ in desktop.buttons(window["pid"])]
print(f"Settings opens on '{first}'; its buttons: {names}")
if len(names) < 3:
    desktop.fail("the buttons of Settings can't be seen, so this proves nothing")
links = [n for n in names if re.fullmatch(LINKS, n.replace("&", ""))]
good = 0
for name in links:
    window = settings()
    first = title(window)
    thing = desktop.wait_button(window["pid"], re.escape(name.replace("&", "")))
    if not thing or not desktop.press(thing):
        desktop.note(f"'{name}' on Settings' first page can't be pressed")
        continue
    for _ in range(LIMIT * 2):
        time.sleep(0.5)
        now = title(window)
        if now != first:
            break
    if now == first:
        desktop.note(f"'{name}' on Settings' first page does nothing")
    else:
        good += 1
        print(f"  '{name}' leads to '{now}'")
if not links:
    print("(no button on the first page leads to another page)")

for page, wanted in PAGES.items():
    if not (os.path.exists(f"/usr/lib/x86_64-linux-gnu/qt6/plugins/plasma/kcms/systemsettings/{page}.so")
            or desktop.app_file(f"{page}.desktop")):
        print(f"  ({page} isn't installed)")
        continue
    window = settings(page)
    now = title(window)
    if re.search(wanted, now):
        good += 1
        print(f"  {page}: '{now}'")
    else:
        desktop.note(f"the page {page} doesn't open: Settings shows '{now}'")
desktop.close_new(everything)
desktop.done(f"{good} links and pages of Settings lead where they say")
