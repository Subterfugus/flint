#!/usr/bin/env python3
"""Spares and recovery keys: first-use review findings 2, 5 and 15 and feature 4
(docs/first-use-review.md). Needs no Linux, no stick, no root and no Qt:

    python tools/test/test_spare_recovery.py

  2   a recovery key made, replaced or removed is tracked for each spare until a
      whole backup to that spare gives it the new one; backup-status.json says so
      without holding any key; records from before keep working
  5   an unfinished copy of another stick's files goes on in its own folder the
      next day; a finished one, or another stick, gets a folder of its own
  15  a spare that started on its own is recorded as tried as soon as Flint looks
      at it, even if the backup that follows is cancelled; nothing is written to it
  F4  another stick can be opened with its recovery key, typed in a box of its own
      with any spacing and capitals; a password is used exactly as typed, and a
      recovery key never puts a stick's lock back

The full backup runs use the scratch spare of test_backup_recovery.py."""
import contextlib
import datetime
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_backup_recovery as tbr          # noqa: E402  (its harness, and its flint_backup)

ROOT = os.path.join(HERE, "..", "..", "packages")
LIB_BACKUP = os.path.join(ROOT, "flint-backup", "root", "usr", "lib", "flint")
LIB_UNLOCK = os.path.join(ROOT, "flint-unlock", "root", "usr", "lib", "flint")
WINDOW = os.path.join(ROOT, "flint-backup", "root", "usr", "bin", "flint-backup")
PASSWORD_APP = os.path.join(LIB_UNLOCK, "flint-password")
fb = tbr.fb
KEY = "cbde fghi jkln rtuv cbde fghi"          # a recovery key as Flint makes them
SPARE_A, SPARE_B = "a" * 8 + "-0000-0000-0000-" + "0" * 12, "b" * 8 + "-0000-0000-0000-" + "0" * 12


def load(name, path, **modules):
    """A program of Flint's, with stand-ins for what it imports."""
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    before = list(sys.path)
    with mock.patch.dict(sys.modules, modules):
        loader.exec_module(module)
    sys.path[:] = before
    return module


class _Anything(type):
    """Stands in for Qt and D-Bus: any name is a class, any call works."""
    def __getattr__(cls, name):
        return _Anything(name, (Anything,), {})

    def __or__(cls, other):
        return cls


class Anything(metaclass=_Anything):
    def __init__(self, *args, **kwargs):
        pass

    def __call__(self, *args, **kwargs):
        return Anything()

    def __getattr__(self, name):
        return Anything()


def stand_in(name):
    module = types.ModuleType(name)
    module.__getattr__ = lambda attr: _Anything(attr, (Anything,), {})
    return module


QT = {n: stand_in(n) for n in ("dbus", "dbus.service", "PySide6", "PySide6.QtCore", "PySide6.QtGui",
                               "PySide6.QtWidgets", "PySide6.QtPrintSupport")}
if os.name != "posix":
    QT["pwd"] = stand_in("pwd")
POSIX = unittest.skipUnless(os.name == "posix", "needs Linux (O_NOFOLLOW, symbolic links)")


def keyslots(generation=1, recovery=29, count=0):
    """The main stick's keyslots.json, as flint_luks.read_keyslots() gives it."""
    return {"device": "own", "password": 0, "recovery": recovery, "pairing": [], "pending": None,
            "generation": generation, "recovery_confirmed": True, "discard": [], "recovery_generation": count}


# --- Finding 2: which spare has which recovery key -----------------------------------------------------

class TwoSpares(tbr.Case):
    """Two spares; the full backup runs go to the first (tbr's pair)."""

    def setUp(self):
        super().setUp()
        self.ks = keyslots()
        for patch in (mock.patch.object(fb.fl, "read_keyslots", lambda: dict(self.ks) if self.ks else None),
                      mock.patch.object(fb.fl, "no_backup_running", contextlib.nullcontext, create=True)):
            patch.start()
            self.addCleanup(patch.stop)
        fb.make_store()
        self.pair = fb.Pair(SPARE_A)
        self.other = fb.Pair(SPARE_B)
        for pair, name in ((self.pair, "Spare A"), (self.other, "Spare B")):
            tbr.write_file(pair.key_path, "k" * 64)
            pair.save(state="ready", name=name, last_ok={"gen": 1, "at": "2026-12-01T00:00:00Z"},
                      password_generation=1, recovery_synced=0, recovery_stale=False)

    def backup(self, cut=None):
        """A whole backup to the first spare, keys and all (sync_keys as the real one notes it)."""
        def sync_keys(run, new):
            run.recovery_count = fb.recovery_count(fb.fl.read_keyslots())
        with mock.patch.object(tbr.Run, "sync_keys", sync_keys):
            self.run_once(cut=cut)

    def status(self):
        fb.write_status()
        return tbr.read_json(fb.state_file("backup-status.json"))

    def spare(self, status, name):
        """(By ID: a backup in this harness renames the spare after its "disk".)"""
        ident = {"Spare A": SPARE_A, "Spare B": SPARE_B}[name]
        return next(s for s in status["spares"] if s["uuid"] == ident)

    def change_key(self):
        """What the Password app does: count it, then tell Back up Flint."""
        self.ks["recovery_generation"] += 1
        fb.keys_changed("recovery-key")


class Spares(TwoSpares):
    def test_up_to_date(self):
        status = self.status()
        self.assertEqual((status["old_recovery"], status["old_password"]), ("", ""))
        self.assertEqual([(s["old_recovery"], s["old_password"]) for s in status["spares"]], [(False, False)] * 2)

    def test_a_new_key_warns_for_each_spare(self):
        self.change_key()
        status = self.status()
        self.assertEqual(status["old_recovery"], "Spare A")
        self.assertTrue(self.spare(status, "Spare A")["old_recovery"])
        self.assertTrue(self.spare(status, "Spare B")["old_recovery"])
        self.assertEqual(status["old_password"], "")       # the password version didn't change

    def test_backing_up_to_one_spare_leaves_the_other_warned(self):
        self.change_key()
        self.backup()
        status = self.status()
        self.assertFalse(self.spare(status, "Spare A")["old_recovery"])
        self.assertTrue(self.spare(status, "Spare B")["old_recovery"])
        self.assertEqual(status["old_recovery"], "Spare B")
        self.assertEqual(fb.Pair.load(SPARE_A)["recovery_synced"], 1)

    def test_an_interrupted_backup_keeps_the_warning(self):
        self.change_key()
        for cut in ("bootloader", "switched", "tidied"):      # before, at and after the switch; before the record
            self.backup(cut=cut)
            self.assertTrue(self.spare(self.status(), "Spare A")["old_recovery"], cut)
        self.backup()
        self.assertEqual(self.status()["old_recovery"], "Spare B")

    def test_a_change_the_hook_never_heard_of(self):
        """The power went after keyslots.json was written, before the hooks ran."""
        self.ks["recovery_generation"] += 1
        status = self.status()
        self.assertEqual([s["old_recovery"] for s in status["spares"]], [True, True])

    def test_a_backup_that_couldnt_give_the_key_keeps_the_warning(self):
        """Flint lost its copy of the key's text: sync_keys() leaves recovery_count None."""
        self.change_key()
        with mock.patch.object(tbr.Run, "sync_keys", lambda run, new: None):
            self.run_once()
        self.assertTrue(self.spare(self.status(), "Spare A")["old_recovery"])

    def test_a_password_change_is_not_a_new_recovery_key(self):
        self.ks["generation"] = 2
        fb.keys_changed("password")
        status = self.status()
        self.assertEqual((status["old_password"], status["old_recovery"]), ("Spare A", ""))
        self.assertTrue(self.spare(status, "Spare B")["old_password"])
        self.assertTrue(fb.Pair.load(SPARE_B)["header_stale"])

    def test_without_a_list_of_keys(self):
        """Test images: nothing to compare, nothing claimed."""
        self.ks = None
        fb.keys_changed()
        self.assertEqual(self.status()["old_recovery"], "")

    def test_no_secret_in_the_status(self):
        recovery = os.path.join(fb.Places.state, "recovery-key")
        tbr.write_file(recovery, KEY)
        self.change_key()
        with mock.patch.object(fb.pc, "RECOVERY_FILE", recovery, create=True):
            text = json.dumps(self.status())
        for secret in (KEY, KEY.replace(" ", ""), "k" * 64):
            self.assertNotIn(secret, text)
        for name in ("recovery_synced", "recovery_stale", "header_stale"):
            self.assertNotIn(name, text)


class OlderRecords(TwoSpares):
    """Records of spares made before the key changes were counted."""

    def setUp(self):
        super().setUp()
        self.recovery = os.path.join(fb.Places.state, "recovery-key")
        patch = mock.patch.object(fb.pc, "RECOVERY_FILE", self.recovery, create=True)
        patch.start()
        self.addCleanup(patch.stop)
        for pair in (self.pair, self.other):
            values = dict(pair.values)
            for name in ("recovery_synced", "recovery_stale"):
                values.pop(name)
            tbr.write_json(pair.path, values)
        self.ks.pop("recovery_generation")              # an older keyslots.json
        self.ks = dict(keyslots(), **{k: v for k, v in self.ks.items()})
        self.ks["recovery_generation"] = 0               # (read_keyslots() fills it in)

    def made(self, when):
        tbr.write_file(self.recovery, KEY)
        stamp = datetime.datetime.fromisoformat(when.replace("Z", "+00:00")).timestamp()
        os.utime(self.recovery, (stamp, stamp))

    def old(self):
        return [s["old_recovery"] for s in self.status()["spares"]]

    def test_key_older_than_the_backup(self):
        self.made("2026-11-20T00:00:00Z")
        self.assertEqual(self.old(), [False, False])

    def test_key_made_after_the_backup(self):
        self.made("2026-12-05T00:00:00Z")
        self.assertEqual(self.old(), [True, True])

    def test_key_without_its_text(self):
        self.assertEqual(self.old(), [True, True])

    def test_no_key(self):
        self.ks["recovery"] = None
        self.assertEqual(self.old(), [False, False])

    def test_counted_since(self):
        self.made("2026-11-20T00:00:00Z")
        self.ks["recovery_generation"] = 1
        self.assertEqual(self.old(), [True, True])
        self.backup()
        self.assertEqual(self.old(), [False, True])

    def test_odd_values(self):
        for value in (True, "2", -1, None, [1]):
            values = dict(fb.Pair.load(SPARE_A).values, recovery_synced=value)
            tbr.write_json(self.pair.path, values)
            self.made("2026-12-05T00:00:00Z")
            self.assertTrue(self.old()[0], value)


class SyncKeys(unittest.TestCase):
    """The real sync_keys(): which recovery key the spare gets, as a count."""

    def run_sync(self, here, text):
        folder = tempfile.mkdtemp(prefix="flint-keys-")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        os.makedirs(folder + "/new/var/lib/flint")
        run = fb.Backup(tbr.Job(), types.SimpleNamespace(part=lambda n: "/dev/spare4"), "update", b"pw")
        run.pair = types.SimpleNamespace(id=SPARE_A, key=lambda: b"k" * 64, save=lambda **_: None)
        run.stick = types.SimpleNamespace(top=folder + "/top")
        hdr = {"keyslots": {"0": {}, "29": {}, "31": {}}}
        fl = fb.fl
        with mock.patch.multiple(fl, read_keyslots=lambda: here, header=lambda dev: hdr, create=True,
                                 slots=lambda h: [0, 29, 31], opens=lambda dev, slot, key: True,
                                 set_priority=lambda *a: None, add_slot=lambda *a: None,
                                 new_keyslots=lambda u, s: {"device": u, "password": s, "recovery_generation": 0}), \
                mock.patch.object(fb.pc, "recovery_key", lambda ks: text, create=True), \
                mock.patch.object(fb, "point", lambda name: None):
            os.makedirs(folder + "/top/@/var/lib/flint")
            tbr.write_json(folder + "/top/@/var/lib/flint/keyslots.json", {"password": 0, "recovery": 29})
            run.sync_keys(folder + "/new")
        return run, tbr.read_json(folder + "/new/var/lib/flint/keyslots.json")

    def test_the_key_and_its_count(self):
        run, record = self.run_sync(keyslots(count=3), KEY.encode())
        self.assertEqual((run.recovery_count, record["recovery_generation"], record["recovery"]), (3, 3, 29))
        self.assertEqual(run.recovery_record(keyslots(count=3)), {"recovery_synced": 3, "recovery_stale": False})
        self.assertEqual(run.recovery_record(keyslots(count=4)), {"recovery_stale": True})

    def test_no_key(self):
        run, record = self.run_sync(keyslots(recovery=None, count=2), None)
        self.assertEqual((run.recovery_count, record["recovery"]), (2, None))

    def test_key_whose_text_is_lost(self):
        run, _ = self.run_sync(keyslots(count=2), None)
        self.assertIsNone(run.recovery_count)
        self.assertEqual(run.recovery_record(keyslots(count=2)), {"recovery_stale": True})


class PasswordApp(unittest.TestCase):
    """password_change.py counts each change in the same write that makes it."""

    def setUp(self):
        self.written, self.hooks = [], []
        self.ks = keyslots(recovery=None)
        self.ks.pop("recovery_generation")              # an older list: counting starts at 0
        fl = types.ModuleType("flint_luks")
        fl.LuksError, fl.log = type("LuksError", (Exception,), {}), lambda text: None
        fl.read_json = tbr.read_json
        fl.device, fl.luks_uuid, fl.header = lambda: "dev", lambda dev: "own", lambda dev: {"keyslots": {}}
        fl.read_keyslots = lambda: dict(self.ks, discard=list(self.ks["discard"]))
        fl.keyslots_match = lambda *a, **k: ""
        fl.free_slot = lambda hdr: 2
        fl.opens = lambda dev, slot, key: True
        fl.add_slot = fl.kill_slot = fl.write_file = fl.rename_file = fl.remove_file = lambda *a, **k: None
        fl.run = lambda args, **_: subprocess.CompletedProcess(args, 0, "", "")
        fl.run_hooks = self.hooks.append

        def write_keyslots(ks):
            self.written.append(dict(ks))
            self.ks = dict(ks)
        fl.write_keyslots = write_keyslots
        sys.path.insert(0, LIB_UNLOCK)
        self.addCleanup(sys.path.remove, LIB_UNLOCK)
        self.pc = load("password_change_under_test", os.path.join(LIB_UNLOCK, "password_change.py"), flint_luks=fl)

    def test_make_replace_remove(self):
        key = self.pc.create_recovery_key(b"pw")
        made = next(w for w in self.written if w["recovery"] == 2)
        self.assertEqual(made["recovery_generation"], 1)         # counted with the key itself
        self.assertNotIn(key, json.dumps(self.written))
        self.pc.create_recovery_key(b"pw")
        self.assertEqual(self.ks["recovery_generation"], 2)
        self.pc.remove_recovery_key(b"pw")
        gone = next(w for w in self.written if w["recovery"] is None and w.get("recovery_generation") == 3)
        self.assertEqual(gone["recovery_generation"], 3)
        self.assertEqual(self.hooks, ["recovery-key"] * 3)

    def test_odd_count(self):
        self.ks["recovery_generation"] = "x"
        self.pc.create_recovery_key(b"pw")
        self.assertEqual(self.ks["recovery_generation"], 1)

    def test_read_keyslots_fills_in_the_count(self):
        folder = tempfile.mkdtemp(prefix="flint-ks-")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        if os.name != "posix":
            self.skipTest("flint_luks.py needs Linux")
        luks = load("flint_luks_under_test", os.path.join(LIB_UNLOCK, "flint_luks.py"))
        path = folder + "/keyslots.json"
        with mock.patch.object(luks.Paths, "keyslots", path):
            for stored, want in ((None, 0), (4, 4), (-1, 0), (True, 0), ("3", 0)):
                record = {"password": 0}
                if stored is not None:
                    record["recovery_generation"] = stored
                tbr.write_json(path, record)
                self.assertEqual(luks.read_keyslots()["recovery_generation"], want, stored)
        self.assertEqual(luks.new_keyslots("own", 0)["recovery_generation"], 0)


class PasswordAppWords(unittest.TestCase):
    """What the Password app says about the spares when the key changes."""

    @classmethod
    def setUpClass(cls):
        rules = types.ModuleType("password_rules")
        rules.MAX_LENGTH = 128
        cls.app = load("flint_password_under_test", PASSWORD_APP, password_rules=rules, **QT)

    def test_words(self):
        one, two = [{"name": "SanDisk"}], [{"name": "SanDisk"}, {"name": "Kingston"}]
        app = self.app
        self.assertEqual(app.spare_words([], "make"), "")
        self.assertIn("your spare stick SanDisk", app.spare_words(one, "make"))
        self.assertIn("doesn't open it", app.spare_words(one, "make"))
        self.assertIn("each of your 2 spare sticks", app.spare_words(two, "replace"))
        self.assertIn("keep the older key", app.spare_words(two, "replace"))
        self.assertIn("still opens with this key", app.spare_words(one, "remove"))
        self.assertIn("doesn't open them", app.spare_words(two, "made"))
        self.assertEqual(app.outdated_spare(two), "")
        self.assertIn("Kingston doesn't have your current recovery key",
                      app.outdated_spare([{"name": "SanDisk"}, {"name": "Kingston", "old_recovery": True}]))

    def test_status_file(self):
        folder = tempfile.mkdtemp(prefix="flint-status-")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        path = folder + "/backup-status.json"
        with mock.patch.object(self.app, "BACKUP_STATUS", path):
            self.assertEqual(self.app.spares(), [])
            for text, want in (("{", []), ("[]", []), ('{"spares": 3}', []),
                               ('{"spares": [{"name": "A"}, 4]}', [{"name": "A"}])):
                tbr.write_file(path, text)
                self.assertEqual(self.app.spares(), want, text)


# --- Finding 15: a spare that was tried ------------------------------------------------------------------------

class Tried(TwoSpares):
    def look(self):
        """Back up Flint looks at the spare (as when it's chosen), and the person cancels."""
        class Stick:
            def __init__(self, *args, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def unlock(self, key, slot):
                return True
        top = self.sticks.top
        with mock.patch.multiple(fb, locked_part=lambda disk: SPARE_A, origin=lambda: None, Stick=Stick,
                                 mount_to_look=lambda stick: top):
            return fb.inspect(tbr.Job(), types.SimpleNamespace(title="Spare A (16 GB)", layout=True))

    def tree(self):
        found = {}
        for folder, _, files in os.walk(self.sticks.top):
            for name in files:
                path = os.path.join(folder, name)
                with open(path, "rb") as f:
                    found[path] = (f.read(), os.stat(path).st_mtime_ns)
        return found

    def setUp(self):
        super().setUp()
        self.backup()
        flint = self.sticks.top + "/@/var/lib/flint"
        os.makedirs(flint, exist_ok=True)
        tbr.write_file(flint + "/boots.log", "2026-12-16T09:00:00Z 2026-12-16T09:30:00Z\n")

    def test_not_yet(self):
        facts = self.look()
        self.assertEqual((facts["plan"], facts["proven"]), ("replace", ""))
        self.assertEqual(self.spare(self.status(), "Spare A")["proven"], "")

    def test_started_from_the_spare_then_cancelled(self):
        tbr.write_file(self.sticks.top + "/@/var/lib/flint/spare-proven", "proven=2026-12-16T09:05:00Z")
        before = self.tree()
        facts = self.look()
        self.assertEqual((facts["plan"], facts["proven"]), ("replace", "2026-12-16T09:05:00Z"))
        # (The person cancels here: no backup.)
        self.assertEqual(fb.Pair.load(SPARE_A)["proven"], "2026-12-16T09:05:00Z")
        status = tbr.read_json(fb.state_file("backup-status.json"))
        self.assertEqual(self.spare(status, "Spare A")["proven"], "2026-12-16T09:05:00Z")
        self.assertTrue(status["spare_untried"])            # Spare B is still untried
        self.assertEqual(self.tree(), before)               # nothing written to the spare

    def test_what_else_changed_meanwhile_stays(self):
        tbr.write_file(self.sticks.top + "/@/var/lib/flint/spare-proven", "proven=2026-12-16T09:05:00Z")
        fb.Pair.load(SPARE_A).save(recovery_stale=True)     # (the Password app, meanwhile)
        self.look()
        self.assertTrue(fb.Pair.load(SPARE_A)["recovery_stale"])

    def test_nonsense_isnt_noted(self):
        tbr.write_file(self.sticks.top + "/@/var/lib/flint/spare-proven", "proven=yes please")
        self.look()
        self.assertFalse(fb.Pair.load(SPARE_A)["proven"])

    def test_while_a_backup_runs(self):
        tbr.write_file(self.sticks.top + "/@/var/lib/flint/spare-proven", "proven=2026-12-16T09:05:00Z")

        @contextlib.contextmanager
        def busy():
            raise fb.fl.Busy()
            yield
        with mock.patch.object(fb.fl, "no_backup_running", busy):
            facts = self.look()
        self.assertEqual(facts["proven"], "2026-12-16T09:05:00Z")
        self.assertFalse(fb.Pair.load(SPARE_A)["proven"])   # that run notes it itself (recover)


# --- The window's words, and the recovery key box (finding 15, feature 4) -------------------------------------

class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ui = load("flint_backup_window_under_test", WINDOW, **QT)

    def test_recovery_key_box(self):
        text = self.ui.recovery_key_text
        for typed in (KEY, KEY.upper(), KEY.replace(" ", ""), KEY.replace(" ", "-"), "  CBDE fghi-jkln\trtuv cbde fghi "):
            self.assertEqual(text(typed), KEY, typed)
        for typed in ("", KEY[:-1], KEY + "c", "1bde fghi jkln rtuv cbde fghi", "cbdé fghi jkln rtuv cbde fghi"):
            self.assertIsNone(text(typed), typed)

    def test_same_as_the_password_app(self):
        """What the Password app takes as a whole key, this box takes too, and the same way."""
        checked = []
        pc = PasswordApp("test_make_replace_remove")
        pc.setUp()
        self.addCleanup(pc.doCleanups)
        with mock.patch.object(pc.pc.fl, "opens", lambda dev, slot, key: checked.append(key) or True):
            for typed in (KEY.upper(), KEY.replace(" ", "-"), KEY.replace(" ", "")):
                key = pc.pc.prove_recovery_key("dev", keyslots(), typed.encode())
                self.assertEqual(key.decode(), self.ui.recovery_key_text(typed))
        self.assertEqual(len(checked), 3)

    def page(self, cls, typed):
        page = cls.__new__(cls)
        sent, said = [], []
        page.field = types.SimpleNamespace(edit=types.SimpleNamespace(text=lambda: typed, clear=lambda: None))
        page.note = types.SimpleNamespace(setText=said.append)
        page.then = sent.append
        page.go()
        return sent, said

    def test_paper_key_page(self):
        self.assertEqual(self.page(self.ui.PaperKeyPage, "CBDE-FGHI-JKLN-RTUV-CBDE-FGHI"), ([KEY.encode()], []))
        self.assertEqual(self.page(self.ui.PaperKeyPage, "cbde fghi"), ([], [self.ui.NOT_A_KEY]))

    def test_a_password_stays_as_typed(self):
        for typed in ("  My Pass-Word ", KEY.upper(), "CBDEFGHIJKLNRTUVCBDEFGHI"):
            self.assertEqual(self.page(self.ui.PasswordPage, typed), ([typed.encode()], []))

    def test_lock_repair_only_with_a_password(self):
        self.assertEqual(set(self.ui.WITH_PASSWORD_ONLY), {"RepairLock", "RepairLockOlder"})

    def test_which_key(self):
        stick = {"kind": "spare", "spare": SPARE_A, "title": "Spare A (16 GB)"}
        spare = {"uuid": SPARE_A, "name": "Spare A", "last_ok": "2026-12-01T10:00:00Z", "old_recovery": False}
        words = self.ui.paper_key_words(stick, {"status": {"spares": [spare]}, "here": None})
        self.assertIn(self.ui.day(spare["last_ok"]), words)
        self.assertIn("last backup", words)
        self.assertNotIn("paper from before", words)
        words = self.ui.paper_key_words(stick, {"status": {"spares": [dict(spare, old_recovery=True)]}})
        self.assertIn("paper from before", words)
        main = {"kind": "flint", "spare": "", "title": "Main (64 GB)"}
        words = self.ui.paper_key_words(main, {"status": {}, "here": {"made": "2026-12-10T10:00:00Z"}})
        self.assertIn("copied from", words)
        self.assertIn(self.ui.day("2026-12-10T10:00:00Z"), words)
        self.assertIn("capital letters", self.ui.paper_key_words(main, None))

    def test_tried_and_notes(self):
        self.assertEqual(self.ui.tried_words({"proven": ""}), "Last checked at backup: not yet tried.")
        self.assertTrue(self.ui.tried_words({"proven": "2026-12-16T09:05:00Z"}).startswith("Started OK on"))
        self.assertEqual(self.ui.spare_notes({}), "")
        notes = self.ui.spare_notes({"old_password": True, "old_recovery": True})
        self.assertIn("old password", notes)
        self.assertIn("recovery key", notes)


# --- Finding 5 and the lock (feature 4): another stick ------------------------------------------------------------

def load_rescue():
    fl = types.ModuleType("flint_luks")
    fl.log, fl._libc, fl.read_json = (lambda text: None), None, tbr.read_json
    fl.LuksError = tbr.LuksError
    fs = types.ModuleType("flint_sticks")
    fs.GiB, fs.MiB, fs.Problem, fs.Stick, fs.read_text = tbr.GiB, tbr.MiB, tbr.Problem, None, tbr.read_text
    pc, rules = types.ModuleType("password_change"), types.ModuleType("password_rules")
    backup = types.SimpleNamespace(ANY=tuple(range(256)), inside=None, recovery_count=fb.recovery_count)
    extra = {} if os.name == "posix" else {"pwd": stand_in("pwd")}
    return load("flint_rescue_under_test", os.path.join(LIB_BACKUP, "flint_rescue.py"), flint_backup=backup,
                flint_luks=fl, flint_sticks=fs, password_change=pc, password_rules=rules, **extra)


fr = load_rescue()


@POSIX
class RescueFolder(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="flint-home-")
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.who = types.SimpleNamespace(pw_dir=self.home, pw_uid=os.getuid() if hasattr(os, "getuid") else 0,
                                         pw_gid=0, pw_name="robin")
        self.today = datetime.date(2026, 12, 16)
        clock = types.SimpleNamespace(date=types.SimpleNamespace(today=lambda: self.today))
        for patch in (mock.patch.object(fr, "as_person", lambda who: contextlib.nullcontext()),
                      mock.patch.object(fr, "datetime", clock)):
            patch.start()
            self.addCleanup(patch.stop)

    def folder(self, source="luks-1:fs-1", title="SanDisk Ultra"):
        target, notes, work = fr.rescue_folder(self.who, title, source)
        return os.path.basename(target)

    def finish(self, name, source="luks-1:fs-1"):
        fr.save_notes(os.path.join(self.home, "Rescued files", f".{name}.flint-rescue"), source, True)

    def test_goes_on_the_next_day(self):
        first = self.folder()
        self.assertEqual(first, "SanDisk Ultra 2026-12-16")
        self.assertEqual(self.folder(), first)              # same day
        self.today = datetime.date(2026, 12, 17)
        self.assertEqual(self.folder(), first)              # overnight
        self.today = datetime.date(2027, 1, 5)
        self.assertEqual(self.folder(), first)

    def test_finished_copy_gets_a_new_folder(self):
        first = self.folder()
        self.finish(first)
        self.today = datetime.date(2026, 12, 17)
        second = self.folder()
        self.assertEqual(second, "SanDisk Ultra 2026-12-17")
        self.finish(second)
        self.today = datetime.date(2026, 12, 16)
        self.assertEqual(self.folder(), "SanDisk Ultra 2026-12-16 (2)")

    def test_another_stick_of_the_same_model(self):
        first = self.folder()
        self.assertEqual(self.folder(source="luks-2:fs-2"), first + " (2)")
        self.today = datetime.date(2026, 12, 17)
        self.assertEqual(self.folder(source="luks-2:fs-2"), first + " (2)")
        self.assertEqual(self.folder(source="luks-3:fs-3"), "SanDisk Ultra 2026-12-17")
        self.assertEqual(self.folder(), first)

    def test_newest_unfinished_first(self):
        first = self.folder()
        os.utime(os.path.join(self.home, "Rescued files", f".{first}.flint-rescue"), (1, 1))
        folder = os.path.join(self.home, "Rescued files")
        os.mkdir(os.path.join(folder, "Later"))
        fr.save_notes(os.path.join(folder, ".Later.flint-rescue"), "luks-1:fs-1", False)
        self.today = datetime.date(2026, 12, 18)
        self.assertEqual(self.folder(), "Later")

    def test_links_are_never_followed(self):
        folder = os.path.join(self.home, "Rescued files")
        os.makedirs(folder)
        elsewhere = os.path.join(self.home, "elsewhere")
        os.mkdir(elsewhere)
        fr.save_notes(os.path.join(elsewhere, "notes"), "luks-1:fs-1", False)
        # Notes that are a link, a folder that is a link, and "." itself.
        os.mkdir(os.path.join(folder, "A"))
        os.symlink(os.path.join(elsewhere, "notes"), os.path.join(folder, ".A.flint-rescue"))
        os.symlink(elsewhere, os.path.join(folder, "B"))
        fr.save_notes(os.path.join(folder, ".B.flint-rescue"), "luks-1:fs-1", False)
        fr.save_notes(os.path.join(folder, "...flint-rescue"), "luks-1:fs-1", False)
        self.assertEqual(self.folder(), "SanDisk Ultra 2026-12-16")

    def test_room_counts_only_whats_left(self):
        """A copy that goes on needs room only for what it hasn't copied yet."""
        source = tempfile.mkdtemp(prefix="flint-other-")
        self.addCleanup(shutil.rmtree, source, ignore_errors=True)
        for name in ("a.odt", "b.jpg"):
            tbr.write_file(os.path.join(source, name), "x" * 50000)
        target = os.path.join(self.home, "Rescued files", self.folder())
        shutil.copy2(os.path.join(source, "a.odt"), os.path.join(target, "a.odt"))
        self.today = datetime.date(2026, 12, 17)
        again = os.path.join(self.home, "Rescued files", self.folder())
        self.assertEqual(again, target)
        disk = types.SimpleNamespace(same_disk=lambda: True)
        count = fr.Rescue(tbr.Job(), disk, self.who).count(source, again, None)
        whole = fr.Rescue(tbr.Job(), disk, self.who).count(source, os.path.join(self.home, "new"), None)
        self.assertLess(count, whole)
        self.assertGreater(count, 0)


class LockOnlyWithPassword(unittest.TestCase):
    """A recovery key opens a stick, but never puts its lock back."""

    def test_refused_before_anything_is_written(self):
        ran = []

        def run(args, **_):
            ran.append(args)
            # Our copy of the lock opens with the key, in the recovery key's slot.
            return subprocess.CompletedProcess(args, 0 if "--header" in args else 2, "", "")
        known = {"luks": "luks-1", "keyslots": {"password": 0, "recovery": 29}, "made": "2026-12-01T00:00:00Z"}
        part = types.SimpleNamespace(part=lambda n: "/dev/other4")
        with mock.patch.multiple(fr.fl, run=run, luks_lock=contextlib.nullcontext, Secret=lambda s: "-",
                                 no_backup_running=contextlib.nullcontext, create=True), \
                mock.patch.multiple(fr, other_stick=lambda disk: "luks-1", find_header=lambda disk: ("copy", known)), \
                mock.patch.object(fr.fb, "locked_part", lambda disk: "luks-1", create=True):
            with self.assertRaises(tbr.Problem) as e:
                fr.repair_lock(tbr.Job(), part, KEY.encode())
        self.assertEqual(e.exception.code, "wrong-password")
        self.assertIn("recovery key", str(e.exception))
        self.assertFalse([a for a in ran if "luksHeaderRestore" in a])

    def test_records_without_a_recovery_slot(self):
        part = types.SimpleNamespace(part=lambda n: "/dev/other4")
        with mock.patch.object(fr.fl, "run", lambda args, **_: self.fail("nothing to try"), create=True):
            self.assertFalse(fr.opens_recovery_slot(part, "copy", {"keyslots": {"recovery": None}}, b"pw"))
            self.assertFalse(fr.opens_recovery_slot(part, "copy", {}, b"pw"))


if __name__ == "__main__":
    unittest.main()
