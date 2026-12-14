#!/usr/bin/env python3
"""Back up Flint: what a spare keeps after an interruption, and what happens when
it fills up (flint_backup.py). Needs no Linux, no stick and no root:

    python tools/test/test_backup_recovery.py

The spare is a scratch folder. Its subvolumes are ordinary folders, each with a
note of its IDs and size, and deleted ones give back their room only when
somebody waits for that, as btrfs does. The real recover(), copy_everything(),
copy(), prepare_copy() and tidy() run on it. What isn't real: btrfs, the
keyslots, /boot and the switch itself; those are in checks/47-backup-powercuts.py."""
import contextlib
import errno
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "..", "..", "packages", "flint-backup", "root", "usr", "lib", "flint", "flint_backup.py")
MiB, GiB = 1 << 20, 1 << 30
NOTE = ".subvolume.json"
NO_SPACE = "ERROR: writing to ann/film.mkv failed: No space left on device"


class Cut(BaseException):
    """The power went off: nothing after this point runs."""


# --- What flint_backup.py imports -------------------------------------------------------------

class LuksError(Exception):
    pass


class Problem(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


class Cancelled(Exception):
    pass


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            value = json.load(f)
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def write_file(path, data, *_):
    with open(path, "w", encoding="utf-8") as f:
        f.write(data)


def write_json(path, value, *_):
    write_file(path, json.dumps(value))


def remove_file(path):
    with contextlib.suppress(FileNotFoundError):
        os.unlink(path)


def read_text(path, default=""):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return default


class Subvolume:
    def __init__(self, path):
        self.path = path
        found = read_json(os.path.join(path, NOTE)) or {}
        self.exists = bool(found)
        self.uuid, self.parent, self.received = (found.get(n, "") for n in ("uuid", "parent", "received"))
        self.readonly, self.generation = found.get("readonly", False), 1

    @property
    def sent_as(self):
        return self.received or self.uuid


class Job:
    """Only what the code under test uses. Keeps the stages and the progress."""

    def __init__(self):
        self.stages, self.shown, self.procs = [], [], []
        self.failure, self.cancelled = None, False
        self.watch = types.SimpleNamespace(mounts=[], renew=lambda: None)

    def stage(self, name, total=0):
        self.stages.append((name, total))

    def progress(self, done):
        self.shown.append(done)

    def check(self):
        if self.cancelled:
            raise Cancelled()

    @contextlib.contextmanager
    def step(self):
        self.check()
        yield

    to_the_end = step

    def quick(self, work, *args, **kwargs):
        return work(*args, **kwargs)

    def run(self, *_, **__):
        return 0, "", ""

    def stop(self, p):
        if p.poll() is None:
            p.kill()
        p.wait()


def load():
    fl, fs, pc, fcntl = (types.ModuleType(n) for n in ("flint_luks", "flint_sticks", "password_change", "fcntl"))
    fl.LuksError, fl.log = LuksError, lambda text: None
    fl.Busy = type("Busy", (Exception,), {})
    fl.read_json, fl.write_json, fl.write_file, fl.remove_file = read_json, write_json, write_file, remove_file
    fl.run = lambda args, **_: subprocess.CompletedProcess(args, 0, "", "")
    fl.read_keyslots, fl.luks_uuid, fl.device = lambda: None, lambda dev: "own", lambda: "own"
    fs.KiB, fs.MiB, fs.GiB = 1 << 10, MiB, GiB
    fs.Problem, fs.Cancelled, fs.Subvolume, fs.Job = Problem, Cancelled, Subvolume, Job
    fs.Stick, fs.read_text, fs.nice_size, fs.own = None, read_text, str, lambda: None
    fs.sync_fs = fs.sync_boot = lambda job, path: None
    fcntl.F_SETPIPE_SZ, fcntl.fcntl = 1031, lambda *_: 0
    spec = importlib.util.spec_from_file_location("flint_backup_under_test", SOURCE)
    module = importlib.util.module_from_spec(spec)
    path = list(sys.path)
    with mock.patch.dict(sys.modules, flint_luks=fl, flint_sticks=fs, password_change=pc, fcntl=fcntl):
        spec.loader.exec_module(module)
    sys.path[:] = path
    return module


fb = load()


# --- The two sticks ---------------------------------------------------------------------------------

class Os:
    """The module os, but for what a file system says about itself."""

    def __init__(self, sticks):
        self.sticks = sticks

    def __getattr__(self, name):
        return getattr(os, name)

    def lstat(self, path, **kwargs):
        found = os.lstat(path, **kwargs)
        if stat.S_ISDIR(found.st_mode) and os.path.exists(os.path.join(path, NOTE)):
            return types.SimpleNamespace(st_ino=256, st_mode=found.st_mode)
        return found

    def statvfs(self, path):
        return types.SimpleNamespace(f_bavail=self.sticks.free(), f_frsize=1, f_blocks=self.sticks.size)


class Sticks:
    def __init__(self, folder):
        self.top, self.boot = folder + "/spare", folder + "/boot"
        self.received = self.top + "/.flint-backup"
        self.size = 64 * GiB
        self.waiting = 0            # room of deleted copies that doesn't count yet
        self.ids = 0
        self.deleted, self.waits = [], 0
        self.arrives = {}           # kind: how much its copy takes
        self.stuck = []             # the spare is "full" while one of these copies is there
        for path in (self.received, self.boot, folder + "/store", folder + "/run"):
            os.makedirs(path)

    def make(self, path, size=0, **values):
        self.ids += 1
        os.makedirs(path)
        write_json(f"{path}/{NOTE}", dict({"uuid": f"id-{self.ids}", "size": size}, **values))

    def used(self):
        folders = [f"{self.received}/{n}" for n in os.listdir(self.received)]
        return sum((read_json(f"{p}/{NOTE}") or {}).get("size", 0) for p in folders)

    def free(self):
        return self.size - self.used() - self.waiting

    def delete(self, job, path):
        if not os.path.isdir(path):
            return
        if os.path.dirname(path) == self.received:
            self.waiting += read_json(f"{path}/{NOTE}").get("size", 0)
            self.deleted.append(os.path.basename(path))
        shutil.rmtree(path)

    def wait(self, job, path, seconds=0):
        self.waits += 1
        self.waiting = 0

    def copies(self):
        return sorted(n for n in os.listdir(self.received) if re.fullmatch(r"(root|home)-\d+", n))


class Run(fb.Backup):
    """A backup onto the sticks above."""

    def __init__(self, sticks, pair, guess=(GiB, 0)):
        disk = types.SimpleNamespace(check=lambda **_: None, same_disk=lambda: True, path="", model="Stick",
                                     serial="1", parts={4: types.SimpleNamespace(guid="g")}, part=lambda n: "")
        super().__init__(Job(), disk, "update")
        self.sticks, self.pair, self.guess = sticks, pair, guess
        self.stick = types.SimpleNamespace(top=sticks.top, boot=sticks.boot, mounted=True, esp="esp",
                                           fsid=lambda: "spare", mount_esp=lambda: None, unmount=lambda where: None)
        self.sends, self.lost = [], {}      # lost: {kind: how often a file can't be read}
        self.old_slots, self.keyslots = [], {}
        self.left = []

    def estimate(self, parents):
        return self.guess

    def send(self, kind, parent):
        sticks, name = self.sticks, f"{kind}-{self.number}"
        self.sends.append(name)
        if parent and not any(Subvolume(f"{sticks.received}/{n}").received == Subvolume(parent).uuid
                              for n in sticks.copies() if n.startswith(kind)):
            raise LuksError("btrfs receive failed (status 1): ERROR: cannot find parent subvolume")
        size, room = sticks.arrives.get(kind, 0), sticks.free()
        full = size > room or any(os.path.isdir(f"{sticks.received}/{n}") for n in sticks.stuck)
        unreadable = self.lost.get(kind, 0) > 0
        # (One that isn't complete can be written to, and has no ID yet.)
        here = min(size, room) if full else size // 2 if unreadable else size
        mine = Subvolume(f"{self.pair.snaps}/{name}")
        done = {} if full or unreadable else {"readonly": True, "received": mine.sent_as}
        sticks.make(f"{sticks.received}/{name}", here, **done)
        self.sent += here
        self.job.progress(self.sent)
        if full:
            raise fb.SpareFull(f"btrfs receive failed (status 1): {NO_SPACE}")
        if unreadable:
            self.lost[kind] -= 1
            raise Problem("main-errors", "can't be read")

    def leave_out(self, kind, parent):
        self.left.append(kind)

    def commit(self):
        """The switch, all of it."""
        self.committed = True
        for name in ("@", "@home"):
            shutil.rmtree(f"{self.top}/{name}", ignore_errors=True)
            os.rename(f"{self.top}/{name}.new", f"{self.top}/{name}")
        fb.point("switched")

    def verify(self):
        self.gone = list(self.sticks.deleted)       # (what goes later, goes in tidy)

    def nothing(self, *_):
        pass
    stage_boot = give_ids = write_menus = forget_this_stick = sync_keys = keep_header = nothing
    older_versions = clear_strangers = list_boot_files = drop_slots = nothing

    def go(self):
        self.recover()
        self.copy_everything()
        return self


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.mkdtemp(prefix="flint-recovery-")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        self.sticks = s = Sticks(folder)
        self.clock = 0
        self.pair = fb.Pair("0" * 36)

        def now():
            self.clock += 1
            return f"2026-12-{self.clock:02d}T00:00:00Z"

        def snapshot(job, source, target, readonly=False):
            s.make(target, 0, readonly=readonly, parent=Subvolume(source).uuid)
            if os.path.basename(target) == "@.new":
                os.makedirs(target + "/var/lib/flint/backup")
        places = {"root": folder + "/no-root", "home": folder + "/no-home", "boot": folder, "state": folder,
                  "store": folder + "/store", "run": folder + "/run", "fault": None}
        for patch in (mock.patch.multiple(fb.Places, **places),
                      mock.patch.multiple(fb, os=Os(s), now_text=now, ids_of=lambda d, *_: {"luks": str(d)},
                                          packages_held_still=lambda job: contextlib.nullcontext(),
                                          nested_subvolumes=lambda home: []),
                      mock.patch.multiple(fb.fs, delete_subvolume=s.delete, wait_for_space=s.wait, snapshot=snapshot,
                                          create=True),
                      mock.patch.object(fb.subprocess, "run", lambda *_, **__: None)):
            patch.start()
            self.addCleanup(patch.stop)
        os.makedirs(s.top + "/@snapshots")

    def run_once(self, guess=(GiB, 0), cut=None, **more):
        """One backup. cut: the point at which the power goes off."""
        def fault(name):
            if name == cut:
                raise Cut(name)
        run = Run(self.sticks, self.pair, guess)
        vars(run).update(more)
        self.sticks.deleted.clear()
        fb.Places.fault = fault
        try:
            if cut:
                with self.assertRaises(Cut):
                    run.go()
            else:
                run.go()
        finally:
            fb.Places.fault = None
        return run

    def backups(self, count, size=0):
        self.sticks.arrives = {"home": size}
        for _ in range(count):
            self.run_once()
        self.sticks.waiting = 0

    def history(self):
        return list(fb.earlier(self.sticks.top))

    def listed(self):
        return sorted(map(int, read_json(self.sticks.received + "/made.json")))

    def live(self):
        return fb.live_copy(self.sticks.top)[0]


# --- 1. Only finished backups are history -----------------------------------------------------------------

class Interrupted(Case):
    def as_before(self, number):
        """made.json as a run cut off before the switch left it until 2026-12-14."""
        path = self.sticks.received + "/made.json"
        write_json(path, dict(read_json(path) or {}, **{str(number): "2026-12-28T00:00:00Z"}))

    def test_finished_backups(self):
        self.backups(5)
        self.assertEqual((self.live(), self.history(), self.listed()), (5, [4, 3, 2], [2, 3, 4, 5]))
        self.assertEqual(self.sticks.copies(), ["home-2", "home-3", "home-4", "home-5", "root-5"])

    def test_cut_before_the_switch_is_no_history(self):
        self.backups(4)
        for _ in range(3):          # (again and again: each was one more state pushed out)
            self.run_once(cut="bootloader")
            self.assertEqual((self.live(), self.history(), self.listed()), (4, [3, 2, 1], [1, 2, 3, 4]))
        self.run_once()
        self.assertEqual((self.live(), self.history()), (8, [4, 3, 2]))
        self.assertEqual(self.listed(), [2, 3, 4, 8])
        self.assertEqual(self.sticks.copies(), ["home-2", "home-3", "home-4", "home-8", "root-8"])

    def test_list_of_an_older_flint_is_put_right(self):
        self.backups(4)
        self.run_once(cut="bootloader")
        self.as_before(5)
        self.assertEqual(self.history(), [3, 2, 1])
        self.run_once()
        self.assertEqual((self.live(), self.history(), self.listed()), (6, [4, 3, 2], [2, 3, 4, 6]))

    def test_cut_after_the_switch_keeps_the_date(self):
        self.backups(2)
        self.run_once(cut="switched")
        made = fb.live_copy(self.sticks.top)
        self.assertEqual((made[0], self.history()), (3, [2, 1]))
        self.run_once()
        self.assertEqual((self.live(), self.history()), (4, [3, 2, 1]))
        self.assertEqual(fb.earlier(self.sticks.top)[3], made[1])

    def test_first_backup_cut(self):
        self.run_once(cut="bootloader")
        self.as_before(1)
        self.assertEqual(self.history(), [])
        run = self.run_once()
        self.assertEqual(run.parents, {"root-1", "home-1"})
        self.assertEqual((self.live(), self.history(), self.listed()), (2, [], [2]))

    def test_room_never_costs_what_the_run_builds_on(self):
        self.backups(4, GiB)
        self.run_once(cut="bootloader")
        self.as_before(5)
        self.sticks.size = self.sticks.used() + GiB             # 2 GiB are needed: one state goes
        run = self.run_once()
        self.assertEqual(run.parents, {"root-5", "home-5"})
        self.assertEqual(run.gone, ["home-1"])
        self.assertEqual((self.live(), run.sends), (6, ["root-6", "home-6"]))

    def test_older_parent_stays_too(self):
        self.backups(4, GiB)
        run = Run(self.sticks, self.pair)
        run.number, run.parents = 5, {"home-1"}
        self.assertEqual(run.can_go(), ["home-2", "home-3"])

    def test_useless_leftovers_go_before_history(self):
        self.backups(3, GiB)
        for _ in range(2):
            self.run_once(cut="bootloader")
        run = Run(self.sticks, self.pair)
        run.number, run.parents = 6, {"root-5", "home-5"}
        self.assertEqual(run.can_go(), ["root-4", "home-4", "home-1", "home-2"])


# --- 2. The spare fills up during the copy --------------------------------------------------------------------

class Full(Case):
    def setUp(self):
        super().setUp()
        self.backups(4, GiB)                    # home-1 to home-4; 4 is in use and what the next builds on
        self.base = self.sticks.used()

    def too_small(self, guess):
        self.sticks.size, self.sticks.arrives = self.base + 5 * GiB // 2, {"home": 3 * GiB}
        run = self.run_once(guess)
        self.assertEqual(run.sends, ["root-5", "home-5", "home-5"])
        # The unfinished copy, then one state, the oldest.
        self.assertEqual(run.gone, ["home-5", "home-1"])
        self.assertEqual((self.live(), run.sent), (5, 3 * GiB))     # (what didn't stay isn't counted)
        self.assertEqual(self.history()[0], 4)
        self.assertIn(("tidying", 0), run.job.stages)
        self.assertEqual([s for s in run.job.stages if s[0] == "copy"][-1], ("copy", 0))
        self.assertEqual(run.job.shown[-1], 3 * GiB)
        self.assertFalse(os.path.exists(self.sticks.received + "/arriving"))

    def test_no_estimate(self):
        self.too_small((None, 0))

    def test_estimate_too_small(self):
        self.too_small((1, 0))

    def test_one_at_a_time(self):
        self.sticks.stuck = ["home-1", "home-2"]        # full although there seems to be room (metadata)
        run = self.run_once((None, 0))
        self.assertEqual(run.sends, ["root-5"] * 3 + ["home-5"])
        self.assertEqual(run.gone, ["root-5", "home-1", "root-5", "home-2"])
        self.assertEqual(self.history(), [4, 3])

    def test_a_small_state_can_be_enough_to_finish_the_transfer(self):
        # The spare needs less than the estimate's 1 GiB safety margin.
        note = f"{self.sticks.received}/home-1/{NOTE}"
        write_json(note, dict(read_json(note), size=GiB // 2))
        self.sticks.size = self.sticks.used() + 2 * GiB
        self.sticks.arrives = {"home": 2 * GiB + GiB // 4}
        run = self.run_once((None, 0))
        self.assertEqual(run.gone, ["home-5", "home-1"])

    def test_deleted_copies_give_back_room(self):
        """Full only because copies deleted a moment ago still count: nothing goes."""
        self.sticks.size, self.sticks.waiting = self.base + 4 * GiB, 3 * GiB
        self.sticks.arrives = {"home": 2 * GiB}
        run = self.run_once((None, 0))
        self.assertEqual(run.sends, ["root-5", "home-5", "home-5"])
        self.assertEqual(run.gone, ["home-5"])

    def exhausted(self, guess=(None, 0), **more):
        run = Run(self.sticks, self.pair, guess)
        vars(run).update(more)
        self.sticks.deleted.clear()
        with self.assertRaises(Problem) as caught:
            run.go()
        return run, caught.exception

    def test_exhausted(self):
        self.sticks.size, self.sticks.arrives = self.base + GiB, {"home": 60 * GiB}
        run, problem = self.exhausted()
        self.assertEqual(problem.code, "too-full")
        self.assertIs(run.explain(problem), problem)
        self.assertEqual(self.sticks.deleted, ["home-5", "home-1", "home-5", "home-2", "home-5", "home-3", "home-5"])
        # The copy in use and what the next run builds on are there; nothing half-done is.
        self.assertEqual(self.sticks.copies(), ["home-4", "root-4", "root-5"])
        self.assertEqual((self.live(), run.committed, run.sent), (4, False, 0))
        self.sticks.size, self.sticks.arrives = 64 * GiB, {"home": GiB}
        self.run_once()
        self.assertEqual((self.live(), self.history()), (6, [4]))

    def test_never_ends_up_in_a_loop(self):
        self.sticks.stuck = ["home-4"]              # in use: it can't go, so it stays full
        run, problem = self.exhausted()
        self.assertEqual((problem.code, len(run.sends)), ("too-full", 4))
        self.assertEqual(self.live(), 4)

    def test_complete_copy_offers_to_erase(self):
        shutil.rmtree(self.pair.snaps)              # nothing to build on
        self.sticks.size, self.sticks.arrives = self.base + GiB, {"home": 60 * GiB}
        self.assertEqual(self.exhausted()[1].code, "too-full-erase")

    def test_with_unreadable_files(self):
        """Filling up doesn't use up the tries for files that can't be read, nor
        the other way round."""
        self.sticks.size, self.sticks.arrives = self.base + 5 * GiB // 2, {"home": 3 * GiB}
        run = self.run_once((None, 0), lost={"home": 2})
        self.assertEqual((run.left, self.live()), (["home", "home"], 5))
        self.assertEqual(run.sent, 3 * GiB)
        self.sticks.size, self.sticks.arrives = 64 * GiB, {"home": GiB}
        run, problem = self.exhausted(lost={"home": 3})
        self.assertEqual((problem.code, run.left), ("main-errors", ["home", "home"]))

    def test_full_while_settling(self):
        """The copy arrived, but its last part doesn't reach the stick."""
        left = [1]

        def sync(job, path):
            if path == self.sticks.top and os.path.isdir(self.sticks.received + "/home-5") and left:
                left.pop()
                raise LuksError("btrfs filesystem failed (status 1): No space left on device")
        with mock.patch.object(fb.fs, "sync_fs", sync):
            run = self.run_once((None, 0))
        self.assertEqual(run.sends, ["root-5", "home-5", "home-5"])
        self.assertEqual(run.gone, ["home-5", "home-1"])

    def test_flints_own_stick_full(self):
        """No room on the main stick (the snapshot without the unreadable files) is
        no reason to delete anything on the spare."""
        def no_room(kind, parent):
            raise OSError(errno.ENOSPC, "No space left on device")
        run = Run(self.sticks, self.pair)
        run.lost, run.leave_out = {"home": 1}, no_room
        self.sticks.deleted.clear()
        with self.assertRaises(OSError):
            run.go()
        self.assertEqual(self.sticks.deleted, [])
        self.assertEqual(self.history(), [3, 2, 1])

    def test_cancel_while_making_room(self):
        self.sticks.size, self.sticks.arrives = self.base + GiB, {"home": 60 * GiB}
        run = Run(self.sticks, self.pair, (None, 0))

        def cancelled(job, path):
            raise Cancelled()
        with mock.patch.object(fb.fs, "wait_for_space", cancelled), self.assertRaises(Cancelled):
            run.go()
        self.assertEqual((self.live(), self.history()), (4, [3, 2, 1]))


class Send(Case):
    """send() itself, with small programs in place of btrfs send and receive."""

    def send(self, sender, receiver):
        run, programs = Run(self.sticks, self.pair), [sender, receiver]

        def start(args, **kwargs):
            p = subprocess.Popen([sys.executable, "-c", programs.pop(0)], **kwargs)
            self.addCleanup(lambda: [f.close() for f in (p.stdin, p.stdout) if f])
            return p
        run.number, run.job.start = 1, start
        with mock.patch.object(fb, "select", types.SimpleNamespace(select=lambda r, w, x, t: (r, w, x))):
            fb.Backup.send(run, "home", None)

    def test_whose_room(self):
        read = "import sys; sys.stdin.buffer.read(); "
        fails = "sys.stderr.write({!r}); sys.exit(1)"
        with self.assertRaises(fb.SpareFull):
            self.send("print('x' * 100)", read + fails.format(NO_SPACE))
        for sender, receiver in (("print('x')", read + fails.format("ERROR: something else")),
                                 ("import sys; " + fails.format(NO_SPACE), read)):
            with self.assertRaises(LuksError) as caught:
                self.send(sender, receiver)
            self.assertNotIsInstance(caught.exception, fb.SpareFull)
        with self.assertRaises(Problem) as caught:
            self.send("import sys; " + fails.format("ERROR: Input/output error"), read + fails.format(NO_SPACE))
        self.assertEqual(caught.exception.code, "main-errors")


if __name__ == "__main__":
    unittest.main()
