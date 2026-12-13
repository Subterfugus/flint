#!/usr/bin/env python3
# smoke-timeout: 1200
# smoke-needs: slow-stick or any
"""How long a person waits after a click: Brave, the App Store, Files and Settings,
each started from the taskbar (or the Start menu) with the programs not yet in
memory, so they come from the stick as at the first start of the day. Then Brave must
load and draw a page that is served inside this PC, scroll it, and not lose its
graphics process. The limits are in lib/limits.py; the check before this one
waited 90 seconds for "any window" and passed (first real-PC trial, 2026-12-12,
point 4).

Meanwhile a small program saves 4 KiB twice a second, as every app does all the
time: the longest wait is how long windows freeze."""
import http.server
import os
import re
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.environ["FLINT_REPO"], "tools", "test", "lib"))
import desktop
import limits

desktop.enter(__file__)
APPS = [("brave-origin.desktop", "brave", "brave_window_s"),
        ("org.kde.discover.desktop", "discover", "app_store_window_s"),
        ("org.kde.dolphin.desktop", "dolphin", "files_window_s"),
        ("systemsettings.desktop", "systemsettings", "settings_window_s")]
# (16-first-day-slow.host.py asks for some of them, before the makers' apps are there.)
if os.environ.get("FLINT_CLICK_ONLY"):
    APPS = [a for a in APPS if a[1] in os.environ["FLINT_CLICK_ONLY"].split(",")]
slow = os.environ.get("FLINT_STICK", "") not in ("", "off")
said = []


# --- The saver -------------------------------------------------------------------
saves, ended = [], threading.Event()


def saver():
    path = os.path.expanduser("~/.flint-check-save")
    with open(path, "wb", buffering=0) as f:
        while not ended.wait(0.5):
            start = time.monotonic()
            f.seek(0)
            f.write(os.urandom(4096))
            os.fsync(f.fileno())
            saves.append(time.monotonic() - start)
    os.unlink(path)


# --- The page ---------------------------------------------------------------------
PAGE = b"""<!doctype html><meta charset="utf-8"><title>Flint check page</title>
<style>body{font:20px sans-serif} div{height:80px;margin:8px;background:linear-gradient(90deg,#c63,#36c);
border-radius:12px;box-shadow:0 2px 9px #0006}</style><h1>Flint check page</h1><script>
for (let i = 0; i < 300; i++) document.body.append(document.createElement("div"));
addEventListener("load", () => { fetch("/loaded");
  let n = 0, start = performance.now(), longest = 0, last = start;
  (function draw(now) { if (now) { longest = Math.max(longest, now - last); last = now; }
    scrollBy(0, 15); if (++n < 180) requestAnimationFrame(draw);
    else fetch("/drawn?seconds=" + (performance.now() - start) / 1000 + "&longest=" + longest / 1000); })(); });
</script>"""
reached = {}


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):                       # noqa: N802
        reached.setdefault(self.path.split("?")[0], (time.monotonic(), self.path))
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        if self.path == "/page":
            self.wfile.write(PAGE)

    def log_message(self, *args):
        pass


def reach(path, start, seconds):
    while path not in reached and time.monotonic() - start < seconds:
        time.sleep(0.1)
    return path in reached


# --- The clicks ----------------------------------------------------------------------
everything = desktop.windows()
thread = threading.Thread(target=saver, daemon=True)
thread.start()
for desktop_file, word, limit in APPS:
    if not desktop.app_file(desktop_file):
        desktop.note(f"{desktop_file} isn't installed")
        continue
    # A copy that is already running would only show its window again.
    subprocess.run(["pkill", "-u", str(os.getuid()), "-f", {"brave": "/opt/brave.com/"}.get(word, word)],
                   check=False)
    time.sleep(4)
    before = desktop.windows()
    desktop.forget_files()
    how = "taskbar" if desktop.press_taskbar(desktop_file) else "Start menu"
    if how != "taskbar":
        desktop.start(desktop_file)
    window, took = desktop.wait_window(before, 120, word)
    if window is None:
        desktop.note(f"{word} shows no window in two minutes after a click in the {how}")
        continue
    print(f"{word}: a window {took:.1f} s after the click in the {how}")
    said.append(f"{word} {took:.0f} s")
    late = limits.over(limit, took)
    if late:
        desktop.note(late)
    if word != "brave":
        desktop.close_new(before)

# --- Brave and its page ------------------------------------------------------------------
if any(desktop.is_app(w, "brave") for w in desktop.windows()):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    start = time.monotonic()
    subprocess.Popen(["kde-open", f"http://127.0.0.1:{server.server_port}/page"], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not reach("/loaded", start, 60):
        desktop.note("Brave doesn't finish loading a small page from this PC in a minute"
                     if "/page" in reached else "a link doesn't reach Brave")
    elif not reach("/drawn", start, 90):
        desktop.note("Brave loads a page but doesn't get it drawn")
    else:
        took = reached["/loaded"][0] - start
        longest = float(re.search(r"longest=([0-9.]+)", reached["/drawn"][1]).group(1))
        seconds = float(re.search(r"seconds=([0-9.]+)", reached["/drawn"][1]).group(1))
        print(f"a page from this PC: loaded after {took:.1f} s; 180 pictures of scrolling took "
              f"{seconds:.1f} s, the longest gap {longest:.2f} s")
        late = limits.over("page_drawn_s", took + seconds)
        if late:
            desktop.note(late)
    server.shutdown()
    log = subprocess.run(["journalctl", "--user", "-b", "--no-pager", "-o", "cat", "--since", "-15min"],
                         capture_output=True, text=True, check=False).stdout
    crashed = sorted({line.strip()[:160] for line in log.splitlines()
                      if re.search(r"GPU process exited|GpuWatchdog|crashpad.*(crash|dump)|Renderer.*(hang|crash)", line)})
    if crashed:
        desktop.note(f"Brave lost a part of itself: {crashed[0]}")
desktop.close_new(everything)

ended.set()
thread.join(30)
if saves:
    print(f"{len(saves)} small saves: usual {sorted(saves)[len(saves) // 2]:.2f} s, longest {max(saves):.2f} s")
    late = limits.over("longest_save_s", max(saves))
    if late:
        desktop.note(late)
    said.append(f"longest save {max(saves):.1f} s")
desktop.done(f"after the click ({'slow' if slow else 'fast'} stick): {', '.join(said)}"
             + ("; Brave draws its page" if "/drawn" in reached else ""))
