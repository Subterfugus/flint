#!/usr/bin/python3
# smoke-timeout: 120
"""What the first-online job decides (package flint-apps, /usr/lib/flint/first-apps;
decisions O8 and D6 of trial 1), with the real program and made-up servers, networks
and room, so that each case is there every time:
  - Brave first, alone: its own list, its download and its installation come before
    anything is asked for another app; the others follow one at a time;
  - the round ends well although apt's own hook has removed the dpkg-running note;
  - one maker down, or the sticks' room used up, doesn't undo what is there;
  - a network that blocks NetworkManager's test page is tried anyway; "couldn't reach
    the internet" only after that;
  - the second app waits for setup's own work on the stick, Brave doesn't;
  - an update armed for days doesn't hold the job up, one armed just now does;
  - downloading works while another program (the App Store) holds apt's lock;
  - the stand-in window has a plain text for every wait;
  - a Proton app that was removed isn't downloaded again, one on its way is kept."""
import importlib.machinery
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types

sys.dont_write_bytecode = True
LIB = os.environ.get("FLINT_LIB", "/usr/lib/flint")
LIST = os.environ.get("FLINT_FIRST_APPS_LIST", "/usr/share/flint/first-apps")
WORK = tempfile.mkdtemp(prefix="flint-first-apps-rules-")
problems = []


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), f"{LIB}/{name}")
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


def job(net="full", dead=(), setup=False, free=50 << 30, armed=None):
    """The program in a made-up world; after a round: .said (what it did), .status."""
    m = load("first-apps")
    t = tempfile.mkdtemp(dir=WORK)
    for key, value in {"STATE": t, "DONE": "done", "ARRIVED": "arrived", "RUN": "run", "STATUS": "run/status.json",
                       "AT_BOOT": "run/at-boot", "ALLOW_METERED": "run/metered", "TEST_LISTS": "run/lists",
                       "LOCKS": "locks", "BACKUP_LOCK": "locks/backup", "MARKER": "updates/dpkg-running",
                       "ARMED_UPDATE": "system-update", "SETUP_ACTIVE": "setup", "DOWNLOADS": "downloads",
                       "OLD_ARCHIVES": "archives", "LIB": ""}.items():
        setattr(m, key, value if value == t else f"{t}/{value}" if value else t)
    os.makedirs(f"{t}/run")
    if armed is not None:
        os.symlink("/nowhere", m.ARMED_UPDATE)
        when = time.time() - armed
        os.utime(m.ARMED_UPDATE, (when, when), follow_symlinks=False)
    have, said = set(), []
    m.installed_packages = lambda: set(have)
    m.network, m.metered = (lambda: "try" if net != "full" else "full"), (lambda: False)
    m.free_bytes, m.wait, m.log = (lambda: free), (lambda s: None), (lambda text: None)
    m.setup_work_running = lambda: ["flint-grow.service"] if setup else []
    real = m.subprocess
    m.subprocess = types.SimpleNamespace(
        run=lambda cmd, **k: types.SimpleNamespace(returncode=0, stdout=""),
        TimeoutExpired=real.TimeoutExpired, SubprocessError=real.SubprocessError)
    m.fetch_proton = lambda app, args, progress: said.append(f"get {app.name}") or net != "dead"

    class Apt(m.Apt):
        def update(self, only=None):
            said.append("list of " + ",".join(os.path.basename(f).split("-")[0] for f in only) if only else "all lists")
            return net != "dead"

        def show(self, packages):
            return {p: [400 << 20, 100 << 20] for p in packages}

        def run(self, args, progress=None, timeout=None, extra=()):
            names = [a for a in args[1:] if not a.startswith("-")]
            if "--download-only" in args:
                said.append(f"download {names[-1]}")
                return net != "dead" and not set(names) & set(dead), ""
            said.append(f"install {names[-1]}")
            if not os.path.exists(m.MARKER):
                note("installing without the dpkg-running note")
            have.update(names)
            os.remove(m.MARKER)                 # what apt's after-dpkg hook does
            return True, ""
    m.Apt = Apt
    apps = m.read_list(LIST)
    m.status = m.Status(apps)
    try:
        m.one_round(types.SimpleNamespace(allow_metered=False), apps, m.status, None)
    except Exception as e:                      # pylint: disable=broad-except
        note(f"the round crashed (net={net}, dead={dead}): {type(e).__name__}: {e}")
    m.said, m.phase, m.missing = said, m.status.data["phase"], m.status.data.get("missing")
    print(f"net={net} dead={dead} setup={setup} free={free >> 30}G armed={armed}: {m.phase}, missing {m.missing}")
    return m


# --- The round ---------------------------------------------------------------------------
m = job()
print("  " + "; ".join(m.said))
if m.said[:3] != ["list of brave", "download brave-origin", "install brave-origin"]:
    note(f"Brave doesn't come first and alone: {m.said[:4]}")
if m.phase != "done" or not os.path.exists(m.DONE):
    note(f"a round in which everything worked ends with {m.phase}")
waiting = 0
for step in m.said:
    waiting += step.startswith("download ") - step.startswith("install ")
    if waiting > 1:
        note("more than one app is downloaded before it is installed")
        break
m = job(dead=("element-desktop",))
if m.phase != "retry" or m.missing != ["Element"] or os.path.exists(m.DONE):
    note(f"one maker down: {m.phase}, missing {m.missing}")
m = job(dead=("brave-origin",))
if m.missing != ["Brave"]:
    note(f"Brave's server down: the others didn't come ({m.missing})")
m = job(net="blocked")
if m.phase != "done":
    note(f"a network that only blocks the test page gets no apps: {m.phase}")
m = job(net="dead")
if m.phase != "unreachable":
    note(f"no internet behind the connection: {m.phase}")
m = job(setup=True)
if m.phase != "waiting-setup" or "install brave-origin" not in m.said or "download signal-desktop" in m.said:
    note(f"beside setup's own work: {m.phase}, {m.said}")
m = job(free=1 << 30)
if m.phase != "waiting-space" or any(s.startswith("download") for s in m.said):
    note(f"1 GB free: {m.phase}, {m.said}")
m = job(free=2 << 30)
if "install brave-origin" not in m.said:
    note("2 GB free are not enough for Brave alone")
if job(armed=60).phase != "waiting-update":
    note("an update armed a minute ago: the job installs apps just before the restart")
if job(armed=86400).phase != "done":
    note("an update that waits since yesterday keeps the browser away")

# --- Downloading beside the App Store --------------------------------------------------------
fa = load("first-apps")
repo = f"{WORK}/repo"
os.makedirs(f"{repo}/pkg/DEBIAN")
with open(f"{repo}/pkg/DEBIAN/control", "w", encoding="utf-8") as f:
    f.write("Package: flint-check-download\nVersion: 1\nArchitecture: all\nMaintainer: Flint <x@flint.invalid>\n"
            "Description: nothing\n")
subprocess.run(["dpkg-deb", "--build", "--root-owner-group", f"{repo}/pkg", f"{repo}/x_1_all.deb"],
               check=True, capture_output=True)
control = subprocess.run(["dpkg-deb", "-f", f"{repo}/x_1_all.deb"], check=True, capture_output=True, text=True).stdout
digest = subprocess.run(["sha256sum", f"{repo}/x_1_all.deb"], check=True, capture_output=True, text=True).stdout.split()[0]
with open(f"{repo}/Packages", "w", encoding="utf-8") as f:
    f.write(f"{control.strip()}\nFilename: ./x_1_all.deb\nSize: {os.path.getsize(f'{repo}/x_1_all.deb')}\nSHA256: {digest}\n")
with open(f"{repo}/x.sources", "w", encoding="utf-8") as f:
    f.write(f"Types: deb\nURIs: copy:{repo}\nSuites: ./\nTrusted: yes\n")
subprocess.run(["chmod", "-R", "a+rX", WORK], check=True)
fa.TEST_LISTS, fa.DOWNLOADS = f"{WORK}/lists", f"{WORK}/downloads"
apt = fa.Apt(f"{repo}/x.sources")
if not apt.update():
    note("apt couldn't read the made-up source")
holder = subprocess.Popen([sys.executable, "-c", """
import fcntl, os, sys
fds = [os.open(p, os.O_RDWR | os.O_CREAT, 0o640) for p in ("/var/lib/dpkg/lock-frontend", "/var/cache/apt/archives/lock")]
for fd in fds: fcntl.lockf(fd, fcntl.LOCK_EX)
print("held", flush=True); sys.stdin.read()"""], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
holder.stdout.readline()
began = time.monotonic()
if not apt.download(["flint-check-download"], None) or not any(f.endswith(".deb") for f in os.listdir(fa.DOWNLOADS)):
    note("downloading fails while another program holds apt's lock")
if time.monotonic() - began > 30:
    note("downloading waits for another program's lock: the App Store would wait for the apps' download too")
holder.stdin.close()
holder.wait()

# --- The stand-in window ---------------------------------------------------------------------
wait = load("first-apps-wait")
wait.online = lambda: "none"
texts = {}
for phase in ("offline", "portal", "metered", "unreachable", "waiting-update", "waiting-space", "waiting-setup",
              "waiting-backup", "connecting", "working", "retry", "done"):
    heading, body, _percent, buttons = wait.texts("Signal", "signal-desktop.desktop", {
        "phase": phase, "ready": 1, "total": 6, "current": "Element", "need_bytes": 2e9, "free_bytes": 5e8}, "waiting")
    texts.setdefault(body, []).append(phase)
    if not heading or len(body) < 30 or not buttons:
        note(f"the stand-in says nothing useful in {phase}")
for same in texts.values():
    if len(same) > 1:
        note(f"the stand-in says the same for {' and '.join(same)}")

# --- Proton's two apps ------------------------------------------------------------------------
pa = load("proton-apps-update")
pa.REPO, pa.LOCKS, pa.LOCK = f"{WORK}/proton", f"{WORK}/locks", f"{WORK}/locks/proton"
pa.FIRST_APPS_DONE = f"{WORK}/first-apps-done"
pa.log, pa.on_metered_network = (lambda text: None), (lambda: False)


def proton(args, installed, done):
    """(apps asked for at Proton, apps kept in the folder, exit status)"""
    asked, kept = [], {}
    pa.installed_version = installed.get
    pa.fetch_newest = lambda name, *a: asked.append(name) or f"{pa.REPO}/{name}_9_amd64.deb"
    pa.keep_existing = lambda name: f"{pa.REPO}/{name}_8_amd64.deb"
    pa.publish = kept.update
    pa.only_one = lambda wait: True
    if done:
        open(pa.FIRST_APPS_DONE, "w", encoding="utf-8").close()
    elif os.path.exists(pa.FIRST_APPS_DONE):
        os.remove(pa.FIRST_APPS_DONE)
    sys.argv = ["proton-apps-update", *args]
    code = pa.main()
    print(f"proton {args} installed={sorted(installed)} done={done}: asked {asked}, kept {sorted(k for k in kept if kept[k])}")
    return asked, sorted(k for k in kept if kept[k]), code


if proton([], {"proton-mail": "1"}, True)[:2] != (["proton-mail"], ["proton-mail"]):
    note("a removed Proton app is downloaded again, or kept in the folder")
if proton([], {}, False)[:2] != ([], ["proton-mail", "proton-pass"]):
    note("the timer's run throws away what the first-online job has just fetched")
if proton(["--want", "proton-pass"], {}, False) != (["proton-pass"], ["proton-mail", "proton-pass"], 0):
    note("the first-online job doesn't get the one Proton app it asks for")
shutil.rmtree(WORK, ignore_errors=True)

if problems:
    print(f"{len(problems)} problem(s): {'; '.join(problems)}"[:300])
    sys.exit(1)
print("Brave first and alone, then one app at a time; every wait, a blocked test page and a dead maker end as they should")
