#!/usr/bin/env python3
"""What first-apps and app-updates do when an installation goes wrong, on the
build PC (Windows or Linux Python), with apt, dpkg and systemctl made up: no VM,
nothing on this PC is changed (everything goes into a temporary folder).

  - first-apps hands a half-done installation to flint-update-repair-online at
    once, with the note "repair-online" its service needs, written before the
    service is asked to start;
  - and then installs nothing on top of it (not the next app, not the next round);
  - app-updates counts an app as updated only if first-apps says it worked and
    every package apt planned is installed at that version or newer; otherwise
    no note of the day and no clearing of the downloads, so the hourly timer
    tries again;
  - an older first-apps (install() returns None, writes no "repair-online"):
    app-updates writes the note itself.

    python tools/test/test_app_retries.py
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
import re
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
FIRST_APPS = os.path.join(ROOT, "packages/flint-apps/root/usr/lib/flint/first-apps")
APP_UPDATES = os.path.join(ROOT, "packages/flint-updates/root/usr/lib/flint/app-updates")

# --- fcntl (not on Windows): a lock that is free unless a test says otherwise ----
LOCK_HELD = [False]


def fake_lockf(fd, how):
    if LOCK_HELD[0]:
        raise BlockingIOError("held by another program")


fake_fcntl = types.SimpleNamespace(LOCK_EX=2, LOCK_NB=4, LOCK_SH=1, LOCK_UN=8,
                                   lockf=fake_lockf, flock=fake_lockf)


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    with mock.patch.dict(sys.modules, {"fcntl": fake_fcntl}):
        loader.exec_module(module)
    if hasattr(module, "fcntl"):
        module.fcntl = fake_fcntl
    return module


def version_key(v):
    return [int(x) if x.isdigit() else x for x in re.split(r"[.~+-]", v)]


class FakeSystem:
    """dpkg, dpkg-query, systemctl and apt-get -s, as seen by the two programs."""

    def __init__(self, test):
        self.test = test
        self.audit = ""                 # dpkg --audit's output
        self.audit_after_install = None  # ... once apt has installed something
        self.installed = {}             # name: (status abbrev, version)
        self.simulate = ""              # apt-get -s
        self.calls = []

    def run(self, cmd, *args, **kwargs):
        cmd = list(cmd)
        self.calls.append(cmd)
        out, code = "", 0
        if cmd[:2] == ["dpkg", "--audit"]:
            out = self.audit
        elif cmd[:2] == ["dpkg", "--compare-versions"]:
            a, op, b = cmd[2:5]
            assert op == "ge", op
            code = 0 if version_key(a) >= version_key(b) else 1
        elif cmd[0] == "dpkg-query":
            name = cmd[-1]
            if name in self.installed:
                status, version = self.installed[name]
                out = f"{status}|{version}"
            else:
                code = 1
        elif cmd[0] == "systemctl" and cmd[1] == "start":
            # The service starts only with the note (ConditionPathExists).
            self.test.started.append((cmd[-1], os.path.exists(self.test.fa.ONLINE)))
        elif cmd[0] == "apt-get" and "-s" in cmd:
            out = self.simulate
        return subprocess.CompletedProcess(cmd, code, out, "")


class FakeApt:
    def __init__(self, system, worked=True, installs=None):
        self.system, self.worked, self.installs = system, worked, installs or {}
        self.options = ["-q"]
        self.runs = []
        self.downloads = []

    def run(self, args, progress=None, timeout=None, extra=()):
        self.runs.append(list(args))
        if args[0] == "install":
            self.system.installed.update(self.installs)
            if self.system.audit_after_install is not None:
                self.system.audit = self.system.audit_after_install
        return self.worked, ""

    def update(self, only=None):
        return True

    def download(self, packages, progress):
        self.downloads.append(list(packages))
        return True

    def show(self, packages):
        return {}


class Quiet:
    def __init__(self):
        self.phases, self.data = [], {}

    def set(self, phase=None, force=True, **extra):
        self.phases.append(phase)
        self.data.update(extra)


class Base(unittest.TestCase):
    def setUp(self):
        LOCK_HELD[0] = False
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.started = []
        self.fa = fa = load("first_apps", FIRST_APPS)
        upd = os.path.join(t, "updates")
        fa.MARKER = os.path.join(upd, "dpkg-running")
        fa.ONLINE = os.path.join(upd, "repair-online")
        fa.DPKG_LOCK = os.path.join(t, "lock-frontend")
        fa.DPKG_UPDATES = os.path.join(t, "dpkg-updates")
        fa.DPKG_SETTLE = 0
        fa.STATE = os.path.join(t, "first-apps")
        fa.ARRIVED = os.path.join(fa.STATE, "arrived")
        fa.DONE = os.path.join(fa.STATE, "done")
        fa.RUN = os.path.join(t, "run")
        fa.log = lambda text: None
        os.makedirs(fa.DPKG_UPDATES)
        self.system = FakeSystem(self)
        self.patches = [mock.patch("subprocess.run", self.system.run),
                        mock.patch.object(os, "sync", lambda: None, create=True)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()


class FirstAppsInstall(Base):
    def app(self, *packages):
        return self.fa.App("Brave", "brave-origin.desktop", list(packages or ["brave-origin"]))

    def test_half_done_goes_to_the_repair_with_its_note(self):
        self.system.audit_after_install = "The following packages are only half configured: brave-origin"
        apt = FakeApt(self.system)
        self.assertFalse(self.fa.install(apt, self.app(), Quiet(), None))
        self.assertTrue(os.path.exists(self.fa.ONLINE), "no repair-online: its service would never start")
        self.assertTrue(os.path.exists(self.fa.MARKER))
        self.assertEqual(self.started, [("flint-update-repair-online.service", True)],
                         "the repair was asked to start before its note was there")

    def test_clean_install_works_and_leaves_no_notes(self):
        apt = FakeApt(self.system)
        self.assertTrue(self.fa.install(apt, self.app(), Quiet(), None))
        self.assertFalse(os.path.exists(self.fa.MARKER))
        self.assertFalse(os.path.exists(self.fa.ONLINE))
        self.assertEqual(self.started, [])

    def test_apt_failing_cleanly_is_no_success_and_no_repair(self):
        apt = FakeApt(self.system, worked=False)
        self.assertFalse(self.fa.install(apt, self.app(), Quiet(), None))
        self.assertFalse(os.path.exists(self.fa.ONLINE))
        self.assertEqual(self.started, [])

    def test_nothing_installed_over_a_waiting_repair(self):
        os.makedirs(os.path.dirname(self.fa.ONLINE))
        open(self.fa.ONLINE, "w").close()
        apt = FakeApt(self.system)
        self.assertFalse(self.fa.install(apt, self.app(), Quiet(), None))
        self.assertEqual(apt.runs, [], "installed on top of a half-done installation")
        self.assertEqual(self.started, [("flint-update-repair-online.service", True)])

    def test_nothing_installed_over_a_broken_dpkg(self):
        self.system.audit = "The following packages are only half configured: signal-desktop"
        apt = FakeApt(self.system)
        self.assertFalse(self.fa.install(apt, self.app(), Quiet(), None))
        self.assertEqual(apt.runs, [])
        self.assertTrue(os.path.exists(self.fa.ONLINE))
        self.assertEqual(self.started, [("flint-update-repair-online.service", True)])

    def test_dpkg_journal_counts_as_broken(self):
        open(os.path.join(self.fa.DPKG_UPDATES, "0001"), "w").close()
        self.assertEqual(self.fa.dpkg_state(), "broken")

    def test_busy_before_the_install_leaves_packages_alone(self):
        LOCK_HELD[0] = True
        apt = FakeApt(self.system)
        self.assertFalse(self.fa.install(apt, self.app(), Quiet(), None))
        self.assertEqual(apt.runs, [])
        self.assertEqual(self.started, [])

    def test_another_installer_is_no_success_but_no_false_repair(self):
        # Another program's apt holds the front lock after ours: its dpkg in
        # the middle of its work must not be taken for a broken one.
        apt = FakeApt(self.system)
        real_run = apt.run

        def run_then_lock(*a, **k):
            result = real_run(*a, **k)
            LOCK_HELD[0] = True
            self.system.audit = "half configured (the other program is at work)"
            return result
        apt.run = run_then_lock
        self.assertFalse(self.fa.install(apt, self.app(), Quiet(), None))
        self.assertFalse(os.path.exists(self.fa.ONLINE))
        self.assertEqual(self.started, [])


class FirstAppsRound(Base):
    def setUp(self):
        super().setUp()
        fa = self.fa
        self.apps = [fa.App("Brave", "brave-origin.desktop", ["brave-origin"]),
                     fa.App("Signal", "signal-desktop.desktop", ["signal-desktop"])]
        have = lambda: {n for n, (s, _) in self.system.installed.items() if s.startswith("ii")}
        for name, value in {"installed_packages": have, "note_at_boot": lambda *a: None,
                            "ready_to_start": lambda *a: "full", "enough_room": lambda *a: True,
                            "weigh": lambda *a: 0, "wait_for_setup_work": lambda *a: True,
                            "tidy_downloads": lambda *a: None}.items():
            p = mock.patch.object(fa, name, value)
            p.start()
            self.patches.append(p)
        self.args = types.SimpleNamespace(allow_metered=False)

    def round(self, apt):
        with mock.patch.object(self.fa, "Apt", lambda sources: apt):
            self.fa.one_round(self.args, self.apps, self.status, "test.sources")

    def test_next_app_waits_for_the_repair(self):
        self.status = Quiet()
        # Brave's postinst fails half-way: dpkg leaves it half configured.
        self.system.audit_after_install = "The following packages are only half configured: brave-origin"
        apt = FakeApt(self.system, worked=False, installs={"brave-origin": ("iF ", "1.2")})
        self.round(apt)
        installs = [r for r in apt.runs if r[0] == "install"]
        self.assertEqual(len(installs), 1, f"another app was installed on top: {installs}")
        self.assertNotIn(["signal-desktop"], apt.downloads)
        self.assertEqual(self.status.phases[-1], "waiting-repair")
        self.assertTrue(os.path.exists(self.fa.ONLINE))
        self.assertFalse(os.path.exists(self.fa.DONE))
        self.assertEqual(self.started[0], ("flint-update-repair-online.service", True))

        # The next round (the timer, half an hour later): nothing at all until it's repaired.
        apt2 = FakeApt(self.system)
        self.started.clear()
        self.round(apt2)
        self.assertEqual(apt2.runs, [])
        self.assertEqual(apt2.downloads, [])
        self.assertEqual(self.started, [("flint-update-repair-online.service", True)])

        # Repaired (update-repair removes its notes): the round goes on.
        os.remove(self.fa.ONLINE)
        os.remove(self.fa.MARKER)
        self.system.audit = self.system.audit_after_install = ""
        self.system.installed["brave-origin"] = ("ii ", "1.2")
        apt3 = FakeApt(self.system, installs={"signal-desktop": ("ii ", "7.0")})
        self.round(apt3)
        self.assertTrue(os.path.exists(self.fa.DONE))

    def test_visible_apps_do_not_end_a_pending_repair(self):
        self.status = Quiet()
        self.system.installed = {"brave-origin": ("ii ", "1"), "signal-desktop": ("ii ", "2")}
        self.fa.touch_synced(self.fa.ONLINE)
        self.round(FakeApt(self.system))
        self.assertEqual(self.status.phases[-1], "waiting-repair")
        self.assertFalse(os.path.exists(self.fa.DONE))

    def test_clean_round_installs_both(self):
        self.status = Quiet()
        apt = FakeApt(self.system, installs={"brave-origin": ("ii ", "1.2"), "signal-desktop": ("ii ", "7.0")})
        self.round(apt)
        self.assertEqual(len([r for r in apt.runs if r[0] == "install"]), 2)
        self.assertTrue(os.path.exists(self.fa.DONE))


class AppUpdates(Base):
    PLAN = ("Inst brave-origin [1.0] (1.2 Brave:stable [amd64])\n"
            "Conf brave-origin (1.2 Brave:stable [amd64])\n")

    def setUp(self):
        super().setUp()
        self.au = au = load("app_updates", APP_UPDATES)
        au.log = lambda text: None
        au.UPD = os.path.dirname(self.fa.ONLINE)
        au.LAST = os.path.join(au.UPD, "app-updates")
        au.PREPARED_LISTS = (os.path.join(self.tmp.name, "nothing-prepared"),)
        self.system.simulate = self.PLAN
        self.system.installed["brave-origin"] = ("ii ", "1.0")
        self.app = self.fa.App("Brave", "brave-origin.desktop", ["brave-origin"])
        p = mock.patch.object(au, "why_not", lambda fa, test: "")
        p.start()
        self.patches.append(p)

    def update(self, install):
        self.fa.install = install
        return self.au.update(self.fa, FakeApt(self.system), self.app, "test.sources")

    def test_reads_the_planned_versions(self):
        self.assertEqual(self.au.planned_versions(
            "Inst a [1] (2 x [amd64])\nInst b (1:3.0-1 x [amd64])\nConf a (2 x [amd64])\nRemv c [1]\n"),
            {"a": "2", "b": "1:3.0-1"})
        # (The check in the VM relies on this one staying as it was.)
        self.assertEqual(self.au.planned("Inst a [1] (2 x [amd64])\nInst b (1 x [amd64])\nRemv c [1]\n"),
                         (["a", "b"], ["c"]))

    def test_success_needs_the_new_version(self):
        def install(apt, app, status, progress):
            self.system.installed["brave-origin"] = ("ii ", "1.2")
            return True
        self.assertTrue(self.update(install))

    def test_a_newer_version_than_planned_is_fine(self):
        def install(apt, app, status, progress):
            self.system.installed["brave-origin"] = ("ii ", "1.3")
            return True
        self.assertTrue(self.update(install))

    def test_install_said_no(self):
        def install(apt, app, status, progress):
            self.system.installed["brave-origin"] = ("ii ", "1.2")
            return False
        self.assertFalse(self.update(install))

    def test_old_version_still_there_is_no_success(self):
        self.assertFalse(self.update(lambda *a: True))

    def test_unknown_planned_version_never_counts_as_updated(self):
        self.system.simulate = "Inst brave-origin [1.0]\n"
        self.assertFalse(self.update(lambda *a: self.fail("unexpected install")))

    def test_half_configured_is_no_success(self):
        def install(apt, app, status, progress):
            self.system.installed["brave-origin"] = ("iF ", "1.2")
            return True
        self.assertFalse(self.update(install))

    def test_old_first_apps_half_done_gets_its_note(self):
        """An older flint-apps: install() returns None, rewrites dpkg-running
        and starts the service without "repair-online"."""
        def old_install(apt, app, status, progress):
            self.system.installed["brave-origin"] = ("iF ", "1.2")
            self.system.audit = "The following packages are only half configured: brave-origin"
            os.makedirs(os.path.dirname(self.fa.MARKER), exist_ok=True)
            open(self.fa.MARKER, "w").close()
        del self.fa.ask_for_repair          # (what an older first-apps lacks)
        self.assertFalse(self.update(old_install))
        self.assertTrue(os.path.exists(self.fa.ONLINE))
        self.assertIn(("flint-update-repair-online.service", True), self.started)

    def test_old_first_apps_clean_success(self):
        def old_install(apt, app, status, progress):
            self.system.installed["brave-origin"] = ("ii ", "1.2")
        del self.fa.ask_for_repair
        self.assertTrue(self.update(old_install))
        self.assertFalse(os.path.exists(self.fa.ONLINE))

    def main(self, update_result):
        au, fa = self.au, self.fa
        os.makedirs(fa.STATE, exist_ok=True)
        open(fa.DONE, "w").close()
        fa.SETUP_ACTIVE = os.path.join(self.tmp.name, "no-setup")
        fa.DOWNLOADS = os.path.join(self.tmp.name, "downloads")
        os.makedirs(fa.DOWNLOADS)
        deb = os.path.join(fa.DOWNLOADS, "brave-origin_1.2_amd64.deb")
        open(deb, "w").close()
        fa.dev_image = lambda: True
        fa.read_list = lambda: [self.app]
        fa.installed_packages = lambda: {"brave-origin"}
        fa.Apt = lambda sources: FakeApt(self.system)
        source = os.path.join(self.tmp.name, "test.sources")
        with mock.patch.object(au, "load_first_apps", lambda: fa), \
                mock.patch.object(au, "FIRST_APPS", FIRST_APPS), \
                mock.patch.object(au, "update", lambda *a: update_result), \
                mock.patch.object(au.signal, "signal", lambda *a: None), \
                mock.patch.object(os, "umask", lambda m: 0), \
                mock.patch.object(sys, "argv", ["app-updates", "--now", "--source", source]):
            self.assertEqual(au.main(), 0)
        return os.path.exists(au.LAST), os.path.exists(deb)

    def test_failure_keeps_the_day_open_and_the_download(self):
        self.assertEqual(self.main(False), (False, True))

    def test_success_notes_the_day_and_tidies(self):
        self.assertEqual(self.main(True), (True, False))


class Placeholder(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.wait = wait = load("first_apps_wait", FIRST_APPS + "-wait")
        wait.DONE = os.path.join(scratch.name, "done")
        wait.STATUS = os.path.join(scratch.name, "status.json")
        wait.online = mock.Mock(side_effect=AssertionError("unexpected network check"))

    def message(self):
        return self.wait.texts("Signal", "signal-desktop.desktop", self.wait.read_status(), None)[1]

    def test_removed_after_restart(self):
        open(self.wait.DONE, "w").close()
        self.assertIn("Signal was removed", self.message())

    def test_completed_install_supersedes_status_on_refresh(self):
        with open(self.wait.STATUS, "w") as f:
            f.write('{"phase":"waiting-repair"}')
        self.assertIn("finish an earlier installation", self.message())
        open(self.wait.DONE, "w").close()
        self.assertIn("Signal was removed", self.message())


class RemoveApp(unittest.TestCase):
    vpn, meta = "proton-vpn-gtk-app", "proton-vpn-gnome-desktop"

    def attempt(self, package, plan, expected):
        remove = load("remove_app", os.path.join(ROOT, "packages/flint-desktop/root/usr/lib/flint/remove-app"))
        remove.removable = lambda: [("app.desktop", package)]
        with mock.patch.object(remove.subprocess, "run", side_effect=[
                subprocess.CompletedProcess([], 0, plan, ""),
                subprocess.CompletedProcess([], 0, "", "")]) as run:
            self.assertEqual(remove.root(package), expected)
        self.assertIn("-s", run.call_args_list[0].args[0])
        if expected == "ok":
            self.assertEqual(run.call_count, 2)
            args = run.call_args.args[0]
            self.assertNotIn("-s", args)
            return args[args.index("remove") + 1:]
        self.assertEqual(run.call_count, 1)

    def test_vpn_with_its_metapackage(self):
        self.assertEqual(self.attempt(self.vpn, f"Remv {self.meta} [1]\nRemv {self.vpn}:amd64 [2]", "ok"),
                         [self.vpn, self.meta])

    def test_standalone_app_removal(self):
        self.assertEqual(self.attempt(self.vpn, f"Remv {self.vpn} [2]", "ok"), [self.vpn])
        self.assertEqual(self.attempt("signal-desktop", "Remv signal-desktop [3]", "ok"), ["signal-desktop"])

    def test_unrelated_packages_cannot_be_removed(self):
        self.attempt(self.vpn, f"Remv {self.vpn}\nRemv {self.meta}\nPurg other-app", "needs")
        self.attempt("signal-desktop", f"Remv signal-desktop\nRemv {self.meta}", "needs")
        self.attempt(self.vpn, f"Remv {self.meta}", "needs")


if __name__ == "__main__":
    unittest.main(verbosity=2)
