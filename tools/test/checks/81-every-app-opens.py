#!/usr/bin/env python3
# smoke-timeout: 3600
# smoke-needs: slow-stick or any
"""Every app a person can see in the Start menu opens: each is started the way a
click starts it, and a window or a notification must follow. On the slow stick too,
with the programs not yet in memory: there an app that shows nothing for a long
time is a button that "does nothing" (first real-PC trial, 2026-12-12, point 6).

While an app is on its way, the sign that it's starting must stay: KDE takes it
away after 5 seconds unless it is told to wait (checked in klaunchrc)."""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.environ["FLINT_REPO"], "tools", "test", "lib"))
import desktop
import limits

desktop.enter(__file__)
LIMIT = limits.LIMITS["any_window_s"]
# Entries that open no window of their own, and what they do instead. Anything
# else that shows nothing is a fault.
QUIET = {
    "flint-hw-report.desktop": "saves a report and says so in a notification",
    "flint-high-contrast.desktop": "changes the colors, and nothing else",
    "flint-sign-out.desktop": "asks over the whole screen, and the next checks need the desktop",
    "org.kde.kdeconnect.sms.desktop": "needs a paired phone",
}


def visible():
    """The apps the Start menu lists, by the same rules (hidden ones left out)."""
    from gi.repository import Gio
    names = []
    for app in Gio.AppInfo.get_all():
        if app.should_show() and app.get_id() and app.get_filename() and app.get_categories() is not None:
            names.append((app.get_id(), app.get_display_name()))
    return sorted(set(names))


for group in ("BusyCursorSettings", "TaskbarButtonSettings"):
    said = subprocess.run(["kreadconfig6", "--file", "klaunchrc", "--group", group, "--key", "Timeout"],
                          capture_output=True, text=True, check=False).stdout.strip()
    print(f"the sign of a starting app ({group}): {said or 'KDE takes it away after 5'} s")
    if not said.isdigit() or int(said) < LIMIT:
        desktop.note(f"the sign that an app is starting goes after {said or 5} s, though one may take {LIMIT} s")

apps = visible()
print(f"{len(apps)} apps in the Start menu")
if len(apps) < 20:
    desktop.fail(f"only {len(apps)} apps found in the Start menu: {apps}")
times = {}
for desktop_file, name in apps:
    if desktop_file in QUIET:
        print(f"{name}: left out ({QUIET[desktop_file]})")
        continue
    before = desktop.windows()
    desktop.forget_files()
    desktop.start(desktop_file)
    window, took = desktop.wait_window(before, LIMIT, in_front_too=False)
    if window is None:
        # An app that is already running only comes to the front.
        front = desktop.in_front()
        if front and not any(w["id"] == front["id"] and w["front"] for w in before):
            window = front
    if window is None:
        late, more = desktop.wait_window(before, LIMIT)
        desktop.note(f"{name} ({desktop_file}) shows "
                     + (f"its window only after {took + more:.0f} s" if late else f"nothing in {took + more:.0f} s"))
    else:
        times[name] = took
        print(f"{name}: {window['title']!r} after {took:.1f} s")
    desktop.close_new(before)
    time.sleep(1)
slowest = sorted(times.items(), key=lambda x: -x[1])[:3]
desktop.done(f"{len(times)} apps of the Start menu open within {LIMIT} s; the slowest: "
             + ", ".join(f"{n} {t:.0f} s" for n, t in slowest))
