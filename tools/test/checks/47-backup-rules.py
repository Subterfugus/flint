#!/usr/bin/python3
# smoke-timeout: 300
"""Rules of Back up Flint that need no stick (package flint-backup), each one
something the review after the first real-PC trial found:

  - "Copy its files" counts and copies only what this stick doesn't have yet;
    nearly everything on a main stick is on its spare already
  - shutting down during a backup is noted, so the next sign-in says so; a
    service that is stopped without a job notes nothing
  - the snapshots for the next backup aren't dropped because a spare wasn't
    seen for 90 days, only when this stick is nearly full
  - "too full" is said only after deleted copies have given back their room
  - a stick like this one is never too small for what is on this one
  - the PC's own disks are never read, not even their list of partitions
  - a start of the main stick doesn't push out everything that waits for it"""
import contextlib
import importlib.machinery
import importlib.util
import os
import pwd
import shutil
import subprocess
import sys
import tempfile
import time
import types

sys.dont_write_bytecode = True
sys.path.insert(0, "/usr/lib/flint")
loader = importlib.machinery.SourceFileLoader("flint_backupd", "/usr/lib/flint/flint-backupd")
service = importlib.util.module_from_spec(importlib.util.spec_from_loader("flint_backupd", loader))
loader.exec_module(service)
fb, fs, rescue, fl = service.fb, service.fs, service.rescue, service.fl
GiB = fs.GiB
problems = []


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


def write(path, text, at=1_700_000_000):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    os.utime(path, (at, at))


# --- Copy its files ------------------------------------------------------------------------
me = pwd.getpwnam(os.environ.get("FLINT_USER", "flint"))
work = tempfile.mkdtemp(prefix="flint-rescue-")
try:
    os.chmod(work, 0o755)
    stick, home, out = (f"{work}/{n}" for n in ("stick", "home", "out"))
    write(f"{stick}/Documents/same.txt", "s" * 100_000)
    write(f"{home}/Documents/same.txt", "s" * 100_000)
    write(f"{stick}/Documents/changed.txt", "newer" * 1000, 1_700_000_500)
    write(f"{home}/Documents/changed.txt", "older")
    write(f"{stick}/New/deep/new.txt", "new")
    os.makedirs(f"{out}/.work")
    for folder, _, names in os.walk(work):
        for n in [folder] + [os.path.join(folder, n) for n in names]:
            os.chown(n, me.pw_uid, me.pw_gid)
    disk = types.SimpleNamespace(same_disk=lambda: True)
    r = rescue.Rescue(fs.Job(), disk, me, f"{out}/.work")
    if not 0 < r.count(stick, f"{out}/a", home) < 100_000 < r.count(stick, f"{out}/a", None):
        note("files that are already here count as if they still had to be copied")
    r.copy(stick, f"{out}/a", home)
    found = sorted(os.path.relpath(os.path.join(f, n), f"{out}/a") for f, _, ns in os.walk(f"{out}/a") for n in ns)
    if found != ["Documents/changed.txt", "New/deep/new.txt"] or (r.copied, r.had) != (2, 1):
        note(f"rescued: {found}, {r.copied} copied, {r.had} were here")
    if r.count(stick, f"{out}/a", home):
        note("what an interrupted rescue has copied counts again")
    if rescue.own_home(me, me.pw_name) != me.pw_dir or rescue.own_home(me, "someone-else"):
        note("a rescue compares with the wrong person's Home")
finally:
    shutil.rmtree(work)

# --- Shutting down -------------------------------------------------------------------------------
written = []
fb.write_status = lambda **changes: written.append(changes)


class Running:
    """A service in the middle of something that stops when it's told to."""
    job = types.SimpleNamespace(cancel=lambda: None)
    thread = types.SimpleNamespace(join=lambda seconds: None)
    loop = types.SimpleNamespace(quit=lambda: None)

    def __init__(self, kind):
        self.about, self.left = {"kind": kind}, 3 if kind else 0

    def running(self):
        self.left -= 1
        return self.left > 0

    def let_go_of_files(self):
        return True


for kind, want in (("backup", 1), ("check", 0), ("", 0)):
    written.clear()
    service.Service.shut_down(Running(kind))
    if len([w for w in written if w.get("last_failure")]) != want:
        note(f"shutting down during {kind or 'nothing'}: noted {written}")

# --- A path that is missing for a moment is not a damaged spare ------------------------------------------
links, looks, probe, sleep = tempfile.mkdtemp(prefix="flint-links-"), [], fs.low_probe, time.sleep
try:
    spare = types.SimpleNamespace(layout=True, parts={4: types.SimpleNamespace(name="sdz4")}, part=lambda n: f"{links}/p{n}")

    def slow(dev):
        """udev makes the path a moment after the first look."""
        looks.append(os.path.islink(dev))
        if looks[-1]:
            return locked
        os.symlink("/dev/sdz4", dev)
        return {}
    fs.low_probe, time.sleep = slow, lambda seconds: None
    locked = {"TYPE": "crypto_LUKS", "UUID": "ABC"}
    if fb.locked_part(spare) != "abc" or looks != [False, True]:
        note(f"a spare whose path udev is renewing looks damaged: {looks}")
    locked = {}
    if fb.locked_part(spare) != "" or len(looks) != 3:
        note(f"a spare that is really damaged is looked at {len(looks) - 2} times, or not noticed")
finally:
    fs.low_probe, time.sleep = probe, sleep
    shutil.rmtree(links)

# --- The snapshots for the next backup ----------------------------------------------------------------
deleted, waited = [], []
store = tempfile.mkdtemp(prefix="flint-store-")
try:
    fb.Places.store = store
    os.makedirs(f"{store}/snap/a/root-1")
    fb.Pair.all = classmethod(lambda cls: [types.SimpleNamespace(
        id="a", last_ok="2020-01-01T00:00:00Z", name="Old spare", snaps=f"{store}/snap/a")])
    fs.delete_subvolume = lambda job, path: deleted.append(path)
    fs.sync_fs = lambda job, path: None
    fs.wait_for_space = lambda job, path, seconds=0: waited.append(path)
    real = os.statvfs
    # (Audit G2: nine tenths full is no reason, or every backup of a well-filled
    # stick is a complete copy. And never the spare's that is being updated.)
    for free, keep, want in ((50, "", 0), (9, "", 0), (4, "", 0), (2, "a", 0), (2, "", 1)):
        deleted.clear()
        os.statvfs = lambda path, free=free: types.SimpleNamespace(f_bavail=free * GiB, f_frsize=1, f_blocks=100 * GiB)
        fb.release_space(fs.Job(), keep=keep)
        if len(deleted) != want:
            note(f"with {free} of 100 GB free, a spare not seen for years loses {len(deleted)} snapshots"
                 + (" although it is being updated" if keep else ""))
    if len(waited) != 1:
        note("the next spare's snapshots would go too, before the freed space counts")

    # --- Too full? -------------------------------------------------------------------------------
    room = [3 * GiB]
    os.statvfs = lambda path: types.SimpleNamespace(f_bavail=room[0], f_frsize=1, f_blocks=100 * GiB)
    b = fb.Backup(fs.Job(), None, "format")
    b.stick = types.SimpleNamespace(top=store)
    fs.wait_for_space = lambda job, path, seconds=0: room.__setitem__(0, 40 * GiB)
    try:
        b.room_for(30 * GiB, True)
    except fs.Problem as e:
        note(f"a copy that was just deleted still counts: {e}")
    fs.wait_for_space = lambda job, path, seconds=0: None
    room[0] = 3 * GiB
    try:
        b.room_for(30 * GiB, True)
        note("a spare without room isn't refused")
    except fs.Problem:
        pass

    # --- Too small? ------------------------------------------------------------------------------
    size = 115 * 10**9                          # the whole stick; its start-up parts take about 2.5 GiB
    inside = size - 5 * GiB // 2
    for used in (20, 88, 100):
        os.statvfs = lambda path, used=used: types.SimpleNamespace(
            f_blocks=inside, f_bfree=inside - used * 10**9, f_bavail=inside - used * 10**9, f_frsize=1)
        if fb.space_needed() > size:
            note(f"with {used} GB used, the same stick again is called too small ({fb.space_needed()} needed)")
        if fb.space_needed() < used * 10**9 + 2 * GiB:
            note(f"with {used} GB used, a stick of {fb.space_needed()} bytes would do")
finally:
    os.statvfs = real
    shutil.rmtree(store)

# --- The PC's own disks ----------------------------------------------------------------------------------
looked = []
real_disk = fs.Disk
fs.Disk = lambda name: looked.append(name) or real_disk(name)
with contextlib.suppress(fs.Problem):
    fs.own()
    looked.clear()
    fs.candidates()
    mine = fs.own().name
    for name in looked:
        if name != mine and not fs.connection_ok(name):
            note(f"{name} isn't a stick, and was read to find that out")
fs.Disk = real_disk

# --- Each start -----------------------------------------------------------------------------------------------
fake = tempfile.mkdtemp(prefix="flint-boot-")
try:
    with open(f"{fake}/sync", "w", encoding="ascii") as f:
        f.write(f"#!/bin/sh\necho \"$*\" >> {fake}/said\n")
    os.chmod(f"{fake}/sync", 0o755)
    subprocess.run(["/usr/lib/flint/flint-backup-boot", "start"], check=True,
                   env={"PATH": f"{fake}:/usr/sbin:/usr/bin:/sbin:/bin", "FLINT_VAR": f"{fake}/var"})
    said = open(f"{fake}/said", encoding="ascii").read()
    if "-f" in said.split():
        note("each start pushes out everything that waits for the stick")
    if not os.path.getsize(f"{fake}/var/boots.log"):
        note("the start wasn't noted")
finally:
    shutil.rmtree(fake)
shown = subprocess.run(["systemctl", "show", "-P", "IOSchedulingClass", "flint-backupd.service"],
                       capture_output=True, text=True).stdout.strip()
if shown not in ("idle", "3"):
    note(f"a backup competes with the desktop for the stick (class {shown})")

if problems:
    print(f"back up Flint's rules: {problems[0]}"[:300])
    sys.exit(1)
print("back up Flint: only missing files are rescued, a shutdown is noted, old spares keep their snapshots, "
      "room and size are judged fairly, the PC's own disks stay asleep")
