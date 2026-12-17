#!/usr/bin/python3
# smoke-timeout: 2400
"""New versions of the makers' apps come in the background, without a restart
(package flint-updates, /usr/lib/flint/app-updates; decisions E13).

With the real program on a made-up new version: Proton Pass from the smoke
test's source, the same files with a higher version number. It must
  - leave everything alone while updates wait for the restart;
  - go on while an update is only prepared ("Update All" without the restart;
    audit B6), and take what it installed out of the prepared list;
  - then install it, with no undo copy, no note of a cut-off installation left
    behind, and nothing left in the download folder;
  - not ask again the same day.
Then its smaller decisions: which source, what counts as open, what counts as
"needs more than the app's own packages". At the end the old version is back."""
import glob
import importlib.machinery
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

sys.dont_write_bytecode = True
PROGRAM, PKG = "/usr/lib/flint/app-updates", "proton-pass"
UPD, DONE = "/var/lib/flint/updates", "/var/lib/flint/first-apps/done"
REPO = "/sys/firmware/qemu_fw_cfg/by_name/opt/org.flint/apps-repo/raw"
WORK = "/var/tmp/flint-check-app-updates"       # (several hundred MB: not in memory)
problems = []


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


def skip(text):
    print(text)
    sys.exit(77)


def sh(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


def version():
    return sh("dpkg-query", "-W", "-f", "${Version}", PKG)


def run(*args):
    done = subprocess.run([PROGRAM, *args], capture_output=True, text=True)
    print(f"--- app-updates {' '.join(args)}: exit {done.returncode}\n{done.stderr[-3000:]}", flush=True)
    if done.returncode:
        note(f"app-updates {' '.join(args)} failed")
    return done.stderr


loader = importlib.machinery.SourceFileLoader("app_updates", PROGRAM)
au = importlib.util.module_from_spec(importlib.util.spec_from_loader("app_updates", loader))
loader.exec_module(au)

# --- Its smaller decisions ----------------------------------------------------------------
if au.planned("Inst a [1] (2 x [amd64])\nInst b (1 x [amd64])\nConf a (2 x [amd64])\nRemv c [1]\n") != (["a", "b"], ["c"]):
    note("it misreads what apt plans")
for name, (word, _) in au.MAKERS.items():
    if not au.source_of(word):
        note(f"no source for {name} ({word}): it would never be updated")
fa = au.load_first_apps()
listed = {p for a in fa.read_list() for p in a.packages}
if not set(au.MAKERS) <= listed:
    note(f"not in the list of the makers' apps: {set(au.MAKERS) - listed}")
if any(p.startswith("proton-vpn") for p in au.MAKERS) and not hasattr(au, "vpn_connected"):
    note("Proton VPN would be updated while it is connected")
if not au.is_open(["plasma-workspace"], fa.ENV):
    note("a program that is running (the desktop) counts as closed")

# --- A new version ----------------------------------------------------------------------------
subprocess.run(["modprobe", "-q", "qemu_fw_cfg"], capture_output=True)
try:
    with open(REPO, encoding="utf-8") as f:
        repo = f.read().strip().rstrip("/")
except OSError:
    repo = ""
if problems:
    print(f"the makers' apps in the background: {problems[0]}"[:300])
    sys.exit(1)
if not repo.startswith("http") or not os.path.exists(DONE):
    skip("its decisions are right; no test source of the makers' apps here for the rest (smoke.py --apps off?)")
if any(os.path.lexists(p) for p in (*au.UPDATE_GOING_ON, *au.PREPARED_LISTS)):
    skip("an update is waiting on this stick")
sh("systemctl", "stop", "flint-app-updates.timer", "flint-app-updates.service")
old, waiting = version(), f"{UPD}/rearm"
had_note = os.path.exists(au.LAST)
prepared = []
try:
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK)
    os.chmod(WORK, 0o755)
    with urllib.request.urlopen(f"{repo}/Packages", timeout=60) as r:
        index = r.read().decode()
    files = [re.search(r"^Filename: (?:\./)?(\S+)$", s, re.M).group(1) for s in index.split("\n\n")
             if re.search(rf"^Package: {PKG}$", s, re.M) and re.search(rf"^Version: {re.escape(old)}$", s, re.M)]
    if not files:
        skip(f"the test source doesn't have {PKG} {old}")
    urllib.request.urlretrieve(f"{repo}/{files[0]}", f"{WORK}/old.deb")
    sh("dpkg-deb", "-R", f"{WORK}/old.deb", f"{WORK}/tree")
    with open(f"{WORK}/tree/DEBIAN/control", encoding="utf-8") as f:
        control = f.read()
    new = old + "+flintcheck1"
    with open(f"{WORK}/tree/DEBIAN/control", "w", encoding="utf-8") as f:
        f.write(control.replace(f"Version: {old}\n", f"Version: {new}\n"))
    deb = f"{WORK}/{PKG}_new_amd64.deb"
    sh("dpkg-deb", "-Znone", "--root-owner-group", "-b", f"{WORK}/tree", deb)
    shutil.rmtree(f"{WORK}/tree")
    with open(f"{WORK}/Packages", "w", encoding="utf-8") as f:
        f.write(sh("dpkg-deb", "-f", deb) + f"Filename: ./{os.path.basename(deb)}\nSize: {os.path.getsize(deb)}\n"
                f"SHA256: {sh('sha256sum', deb).split()[0]}\n\n")
    with open(f"{WORK}/test.sources", "w", encoding="utf-8") as f:
        f.write(f"Types: deb\nURIs: file:{WORK}\nSuites: ./\nTrusted: yes\n")
    copies = set(glob.glob("/.snapshots/updates/*"))

    with open(waiting, "w", encoding="utf-8"):
        pass
    said = run("--now", "--source", f"{WORK}/test.sources")
    os.unlink(waiting)
    if version() != old or "not now" not in said:
        note("it installed something while updates wait for the restart")

    # B6: exercise the real daemon too. Its apt hook used to discard *all*
    # downloaded updates a few seconds after the maker's update finished.
    sh("systemctl", "start", "packagekit.service")
    last_week = int(time.time()) - 7 * 86400
    for path in au.PREPARED_LISTS:
        with open(path, "x", encoding="utf-8") as f:
            prepared.append(path)
            f.write(f"[update]\nprepared_ids={PKG};{new};amd64;test,zz-flint-check;1;amd64;test\n")
        os.utime(path, (last_week, last_week))
    run("--now", "--source", f"{WORK}/test.sources")
    time.sleep(10)       # PackageKit batches StateHasChanged calls.
    for path in prepared:
        if not os.path.isfile(path):
            note(f"the unrelated downloaded update disappeared from {path}")
            continue
        with open(path, encoding="utf-8") as f:
            ids = f.read()
        if f"{PKG};" in ids or "zz-flint-check;1" not in ids:
            note(f"the prepared list wasn't trimmed to what is still missing: {ids.strip()}")
        if os.stat(path).st_mtime != last_week:
            note(f"the age of the waiting update changed in {path}")
    if version() != new:
        note(f"{PKG} is still {version()}, not {new}")
    if set(glob.glob("/.snapshots/updates/*")) != copies:
        note("an undo copy was made or deleted")
    if os.path.exists(f"{UPD}/dpkg-running"):
        note("it left the note of a cut-off installation")
    if glob.glob(f"{fa.DOWNLOADS}/*.deb"):
        note("it left its downloads on the stick")
    if not os.path.exists(au.LAST):
        note("it didn't note that it's done for today")
    elif run("--source", f"{WORK}/test.sources"):
        note("it did something again on the same day")
finally:
    for path in prepared:
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                if "zz-flint-check;1" in f.read():
                    os.unlink(path)
    if os.path.lexists(waiting):
        os.unlink(waiting)
    if version() != old:
        subprocess.run(["apt-get", "install", "-y", "-q", "--allow-downgrades", f"{WORK}/old.deb"],
                       env=dict(os.environ, DEBIAN_FRONTEND="noninteractive"), capture_output=True)
    if not had_note and os.path.exists(au.LAST):
        os.unlink(au.LAST)
    shutil.rmtree(WORK, ignore_errors=True)
    subprocess.run(["systemctl", "start", "flint-app-updates.timer"])
if version() != old:
    note(f"{PKG} couldn't be put back to {old}")

if problems:
    print(f"the makers' apps in the background: {problems[0]}"[:300])
    sys.exit(1)
print("the makers' apps are updated in the background: not while updates wait, without a restart or an undo copy, "
      "once a day")
