#!/usr/bin/env python3
"""The makers' apps and the person's choices (first-use review, findings 10-12),
on the build PC with dpkg, apt, NetworkManager and systemd made up: no VM, no
network, nothing on this PC is changed (everything goes into a temporary folder).

  10. app-lists-refresh (fresh App Store lists after the first sign-in) asks for
      nothing on a connection that may charge for data; it fetches once an
      unmetered one is there, and stops between its two fetches if the
      connection turns metered. (Needs a POSIX sh: run it in WSL or Linux.)
  11. An app the person removed while others were still on their way is shown
      as removed (status.json, the stand-in window), offline, online and after
      a restart; no round installs it again by itself; "Install again"
      (first-apps --again, its unit and polkit rule) brings back exactly that
      app, also once everything else was done.
  12. On a metered connection the round says how many apps are still to come
      and what they would download, from the stick alone (apt-get
      --print-uris: no network, no lock), without apps that are installed or
      removed; when apt can't tell, it says so instead of a made-up figure.
      The stand-in window and the notice say the same.

    python tools/test/test_first_apps_choices.py
"""
import ast
import importlib.machinery
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PKG = os.path.join(ROOT, "packages/flint-apps/root")
LIB = os.path.join(PKG, "usr/lib/flint")
FIRST_APPS = os.path.join(LIB, "first-apps")
LIST = os.path.join(PKG, "usr/share/flint/first-apps")
AGAIN_UNIT = os.path.join(PKG, "usr/lib/systemd/system/flint-first-apps-again@.service")
POLKIT = os.path.join(PKG, "usr/share/polkit-1/rules.d/50-flint-first-apps.rules")

fake_fcntl = types.SimpleNamespace(LOCK_EX=2, LOCK_NB=4, LOCK_SH=1, LOCK_UN=8,
                                   lockf=lambda fd, how: None, flock=lambda fd, how: None)


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    with mock.patch.dict(sys.modules, {"fcntl": fake_fcntl}):
        loader.exec_module(module)
    if hasattr(module, "fcntl"):
        module.fcntl = fake_fcntl
    return module


def text_of(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def functions_of(path, *names):
    """Some functions of a program whose imports aren't here (first-apps-notify
    needs GLib): just their source, run on their own."""
    tree = ast.parse(text_of(path))
    keep = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    space = {}
    exec(compile(ast.Module(body=keep, type_ignores=[]), path, "exec"), space)
    return types.SimpleNamespace(**{n: space[n] for n in names})


# --- dpkg, apt-get --print-uris, systemctl ------------------------------------------------

SIZES = {  # download sizes of the makers' packages, and one Debian library Element needs
    "brave-keyring": 10_000, "brave-origin": 120_000_000, "signal-desktop": 140_000_000,
    "element-io-archive-keyring": 5_000, "element-desktop": 110_000_000,
    "protonvpn-stable-release": 4_000, "proton-vpn-gnome-desktop": 2_000,
    "gir1.2-ayatanaappindicator3-0.1": 30_000, "libayatana-appindicator3-1": 40_000,
    "proton-mail": 105_000_000, "proton-pass": 95_000_000,
}
DEPENDS = {"element-desktop": ["libsecret-tools"]}
DEP_SIZE = 25_000_000


class World:
    def __init__(self):
        self.dpkg = {}              # package: status abbrev ("ii ", "iF ", "rc ")
        self.unknown = set()        # packages apt has no list entry for (yet)
        self.downloaded = set()     # .debs already in first-apps' download folder
        self.local = set()          # packages apt reads from this stick (Proton's folder)
        self.uris = []              # each --print-uris call: its packages
        self.net = []               # anything that would use the network
        self.started = []           # systemctl start UNIT

    def install(self, *packages):
        for p in packages:
            self.dpkg[p] = "ii "

    def run(self, cmd, *args, **kwargs):
        cmd = list(cmd)
        out, code = "", 0
        if cmd[0] == "dpkg-query":
            names = [c for c in cmd[4:]] if len(cmd) > 4 else sorted(self.dpkg)
            out = "".join(f"{self.dpkg[n]}|{n}\n" for n in names if n in self.dpkg)
        elif cmd[0] == "apt-get" and "--print-uris" in cmd:
            if "Debug::NoLocking=true" not in cmd:
                raise AssertionError("--print-uris without Debug::NoLocking: it would wait for apt's lock")
            pkgs = [c for c in cmd[cmd.index("--no-remove") + 1:]]
            self.uris.append(pkgs)
            if set(pkgs) & self.unknown:
                return subprocess.CompletedProcess(cmd, 100, "", "E: Unable to locate package")
            want = []
            for p in pkgs:
                want += [p] + DEPENDS.get(p, [])
            lines = []
            for p in dict.fromkeys(want):
                if self.dpkg.get(p, "").startswith("ii") or p in self.downloaded:
                    continue
                where = "file:/var/lib/flint/proton-apps" if p in self.local else "https://maker.example"
                lines.append(f"'{where}/{p}_1_amd64.deb' {p}_1_amd64.deb {SIZES.get(p, DEP_SIZE)} SHA256:00")
            out = "\n".join(lines) + "\n"
        elif cmd[0] == "apt-get":
            raise AssertionError(f"unexpected apt-get: {cmd}")
        elif cmd[0] == "systemctl" and "start" in cmd:
            self.started.append(cmd[-1])
        elif cmd[0] == "dpkg" and cmd[1:2] == ["--audit"]:
            out = ""
        elif "vendor-keys-refresh" in cmd[0]:
            self.net.append("vendor-keys-refresh")
        return subprocess.CompletedProcess(cmd, code, out, "")


class Base(unittest.TestCase):
    def setUp(self):
        # (first-apps' main() keeps its lock open until the program ends: on
        # Windows that file can't be removed meanwhile.)
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        t = self.tmp.name
        self.world = w = World()
        self.fa = fa = load("first_apps", FIRST_APPS)
        for key, value in {"STATE": "state", "RUN": "run", "LOCKS": "locks", "MARKER": "updates/dpkg-running",
                           "ONLINE": "updates/repair-online", "ARMED_UPDATE": "system-update",
                           "SETUP_ACTIVE": "handover/active", "DOWNLOADS": "downloads",
                           "OLD_ARCHIVES": "archives", "DPKG_LOCK": "lock-frontend",
                           "DPKG_UPDATES": "dpkg-updates", "TEST_LISTS": "run/lists"}.items():
            setattr(fa, key, os.path.join(t, value))
        fa.DONE, fa.ARRIVED, fa.AGAIN = (os.path.join(fa.STATE, n) for n in ("done", "arrived", "again"))
        fa.STATUS, fa.AT_BOOT, fa.ALLOW_METERED = (os.path.join(fa.RUN, n)
                                                   for n in ("status.json", "at-boot", "allow-metered"))
        fa.LOCK, fa.AGAIN_LOCK, fa.BACKUP_LOCK = (os.path.join(fa.LOCKS, n)
                                                  for n in ("first-apps", "first-apps-again", "backup"))
        fa.DPKG_SETTLE = 0
        os.makedirs(fa.DPKG_UPDATES)
        fa.log = lambda text: None
        fa.wait = lambda seconds: None
        self.net, self.is_metered = "offline", False
        fa.network = lambda: self.net
        fa.metered = lambda: self.is_metered
        fa.free_bytes = lambda: 50 << 30
        fa.backup_running = lambda: False
        fa.setup_work_running = lambda: []
        fa.read_list = lambda path=LIST: self.read(path)
        world = w

        class Apt(fa.Apt):
            def update(self, only=None):
                world.net.append("update " + ("only" if only else "all"))
                return True

            def download(self, packages, progress):
                world.net.append("download " + " ".join(packages))
                return True

            def run(self, args, progress=None, timeout=None, extra=()):
                assert args[0] == "install", args
                world.install(*[a for a in args[1:] if not a.startswith("-")])
                return True, ""
        fa.Apt = Apt
        fa.fetch_proton = lambda app, args, progress: world.net.append(f"proton {app.name}") or True
        for p in (mock.patch("subprocess.run", w.run), mock.patch.object(os, "sync", lambda: None, create=True)):
            p.start()
            self.addCleanup(p.stop)
        self.apps = self.read(LIST)
        self.args = types.SimpleNamespace(allow_metered=False)
        self.wait = load("first_apps_wait", os.path.join(LIB, "first-apps-wait"))
        self.wait.STATUS, self.wait.DONE, self.wait.ARRIVED = fa.STATUS, fa.DONE, fa.ARRIVED
        self.wait.online = lambda: {"offline": "none", "full": "full"}.get(self.net, "none")

    def read(self, path):
        """The list in this repository (first-apps' own reader, from here)."""
        apps = []
        for line in text_of(path).splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                name, desktop, packages = (p.strip() for p in line.split("|"))
                apps.append(self.fa.App(name, desktop, packages.split()))
        return apps

    def app(self, name):
        return next(a for a in self.apps if a.name == name)

    def arrive(self, *names, installed=True):
        """These apps arrived once (and are installed, unless installed=False)."""
        have = self.fa.read_arrived() | set(names)
        self.fa.write_file(self.fa.ARRIVED, "".join(n + "\n" for n in sorted(have)))
        if installed:
            for n in names:
                self.world.install(*self.app(n).packages)

    def remove(self, name):
        """What Start > right-click > Uninstall does: the app's main package goes, its keyring may stay."""
        app = self.app(name)
        self.world.dpkg[app.packages[-1]] = "rc "

    def round(self):
        for a in self.apps:
            a.state = "waiting"
        self.status = self.fa.Status(self.apps)
        self.fa.one_round(self.args, self.apps, self.status, None)
        with open(self.fa.STATUS, encoding="utf-8") as f:
            return json.load(f)

    def stand_in(self, name):
        """(heading, body, buttons) of the stand-in window for this app."""
        app = self.app(name)
        status = self.wait.read_status()
        heading, body, _percent, buttons = self.wait.texts(
            name, app.desktop, status, self.wait.state_of(status, app.desktop, name))
        return heading, body, buttons

    def states(self, status):
        return {a["name"]: a["state"] for a in status["apps"]}


# =============================================================================
# 11. An app the person removed
# =============================================================================

class RemovedApp(Base):
    def setUp(self):
        super().setUp()
        # Brave and Signal arrived; the person removed Signal; four apps are still to come.
        self.arrive("Brave", "Signal")
        self.remove("Signal")

    def installs(self):
        return [n for n in self.world.net if n.startswith(("download", "proton"))]

    def test_offline_the_stand_in_says_removed_and_offers_install_again(self):
        status = self.round()
        self.assertEqual(status["phase"], "offline")
        self.assertEqual(self.states(status)["Signal"], "removed")
        self.assertEqual(status["removed"], ["Signal"])
        heading, body, buttons = self.stand_in("Signal")
        self.assertIn("removed", heading)
        self.assertNotIn("Connect to the internet", body)
        self.assertIn("again", buttons)
        # An app still on its way keeps its own message.
        self.assertIn("Connect to the internet", self.stand_in("Element")[1])
        self.assertNotIn("again", self.stand_in("Element")[2])

    def test_a_stale_status_does_not_hide_the_removal(self):
        # The root job last wrote the status while Signal was still there.
        self.world.install("signal-desktop")
        self.round()
        self.remove("Signal")
        self.assertIn("again", self.stand_in("Signal")[2])

    def test_online_the_others_come_and_the_removed_one_does_not(self):
        self.net = "full"
        status = self.round()
        self.assertFalse(any("signal" in step.lower() for step in self.installs()), self.installs())
        self.assertEqual(status["phase"], "done")
        self.assertTrue(os.path.exists(self.fa.DONE))
        self.assertEqual(self.states(status)["Signal"], "removed")
        self.assertEqual(self.states(status)["Element"], "installed")
        self.assertEqual(status["removed"], ["Signal"])
        heading, body, buttons = self.stand_in("Signal")
        self.assertIn("again", buttons)
        self.assertNotIn("download it from its maker's website", body)

    def test_install_now_on_a_hotspot_leaves_it_removed(self):
        self.net, self.is_metered, self.args.allow_metered = "full", True, True
        self.round()
        self.assertFalse(any("signal" in step.lower() for step in self.installs()))

    def test_after_a_restart(self):
        self.net = "full"
        self.round()
        shutil.rmtree(self.fa.RUN)                   # memory only: gone at restart
        status = self.fa.current_status(self.apps)    # what `first-apps --status` prints
        self.assertEqual(status["phase"], "done")
        self.assertEqual(self.states(status)["Signal"], "removed")
        self.assertEqual(status["removed"], ["Signal"])
        self.assertIn("again", self.stand_in("Signal")[2])
        # Before every app was done, too.
        os.remove(self.fa.DONE)
        status = self.fa.current_status(self.apps)
        self.assertEqual(self.states(status)["Signal"], "removed")
        self.assertIn("again", self.stand_in("Signal")[2])

    def test_rounds_never_bring_it_back_by_themselves(self):
        for net, metered in (("offline", False), ("full", True), ("full", False), ("full", False)):
            self.net, self.is_metered = net, metered
            if os.path.exists(self.fa.DONE):
                os.remove(self.fa.DONE)              # even if something took "done" away
            self.round()
        self.assertFalse(any("signal" in step.lower() for step in self.installs()))
        self.assertEqual(self.world.dpkg["signal-desktop"], "rc ")

    def test_status_command_works_for_any_user_and_writes_nothing(self):
        self.round()
        before = os.listdir(self.fa.RUN)
        with mock.patch.object(sys, "argv", ["first-apps", "--status"]), \
                mock.patch("builtins.print") as printed:
            self.assertEqual(self.fa.main(), 0)
        out = json.loads(printed.call_args.args[0])
        self.assertEqual(self.states(out)["Signal"], "removed")
        self.assertEqual(os.listdir(self.fa.RUN), before)

    def test_install_again_brings_back_exactly_that_app(self):
        self.net = "full"
        self.round()                                  # everything else arrives: done
        self.assertTrue(os.path.exists(self.fa.DONE))
        self.world.net.clear()
        with mock.patch.object(sys, "argv", ["first-apps", "--again", "signal-desktop"]), \
                mock.patch.object(os, "geteuid", lambda: 0, create=True), \
                mock.patch.object(self.fa, "test_switch", lambda: None), \
                mock.patch.object(self.fa.signal, "signal", lambda *a: None), \
                mock.patch.object(os, "O_CLOEXEC", getattr(os, "O_CLOEXEC", 0), create=True):
            self.assertEqual(self.fa.main(), 0)
        self.assertEqual(self.installs(), ["download signal-desktop"])
        self.assertEqual(self.world.dpkg["signal-desktop"], "ii ")
        self.assertTrue(os.path.exists(self.fa.DONE))
        self.assertFalse(os.path.exists(self.fa.AGAIN))
        self.assertIn("Signal", self.fa.read_arrived())
        with open(self.fa.STATUS, encoding="utf-8") as f:
            status = json.load(f)
        self.assertEqual(self.states(status)["Signal"], "installed")
        self.assertEqual(status["removed"], [])

    def test_install_again_offline_waits_for_the_internet(self):
        self.fa.ask_again(self.app("Signal"))
        self.assertEqual(self.fa.take_again(), {"Signal"})
        status = self.round()
        self.assertEqual(status["phase"], "offline")
        self.assertEqual(self.states(status)["Signal"], "waiting")
        self.assertIn("Connect to the internet", self.stand_in("Signal")[1])
        self.net = "full"
        self.round()
        self.assertEqual(self.world.dpkg["signal-desktop"], "ii ")

    def test_install_again_during_a_round_keeps_it_from_ending(self):
        """A round at its last app finishes after the person asked: no "done"
        (nothing would start a round then); the asking run takes over."""
        self.net = "full"
        self.fa.ask_again(self.app("Signal"))       # before the round's lock: only the wish
        status = self.round()
        self.assertFalse(os.path.exists(self.fa.DONE))
        self.assertEqual(status["phase"], "retry")
        self.assertEqual(self.fa.take_again(), {"Signal"})
        self.round()
        self.assertEqual(self.world.dpkg["signal-desktop"], "ii ")
        self.assertTrue(os.path.exists(self.fa.DONE))

    def test_install_again_takes_only_listed_apps(self):
        self.assertIsNone(self.fa.app_for_launcher(self.apps, "../../bin/sh"))
        self.assertIsNone(self.fa.app_for_launcher(self.apps, "firefox"))
        with mock.patch.object(sys, "argv", ["first-apps", "--again", "firefox"]), \
                mock.patch.object(os, "geteuid", lambda: 0, create=True):
            with self.assertRaises(SystemExit):
                self.fa.main()
        self.assertFalse(os.path.exists(self.fa.AGAIN))


class ArrivedNotes(Base):
    def test_half_installed_is_not_removed(self):
        """An app caught half-way (an update cut off) is for the repair, not "removed"."""
        self.arrive("Brave", "Signal")
        self.world.dpkg["signal-desktop"] = "iF "
        status = self.round()
        self.assertNotEqual(self.states(status)["Signal"], "removed")
        self.assertNotEqual(status["removed"], ["Signal"])
        self.assertNotIn("again", self.stand_in("Signal")[2])

    def test_installed_another_way_counts_as_arrived(self):
        """Installed from the App Store before the round got to it, then removed:
        still the person's choice."""
        self.world.install(*self.app("Element").packages)
        self.round()
        self.assertIn("Element", self.fa.read_arrived())
        self.remove("Element")
        self.net = "full"
        status = self.round()
        self.assertEqual(self.states(status)["Element"], "removed")
        self.assertNotIn("download element-io-archive-keyring element-desktop", self.world.net)


class AgainRoute(unittest.TestCase):
    def setUp(self):
        self.apps = [line.split("|") for line in text_of(LIST).splitlines()
                     if line.split("#", 1)[0].strip()]
        self.launchers = [a[1].strip().removesuffix(".desktop") for a in self.apps]

    def test_unit_passes_the_launcher_unchanged(self):
        unit = text_of(AGAIN_UNIT)
        self.assertRegex(unit, r"(?m)^ExecStart=/usr/lib/flint/first-apps --again %i$")
        self.assertNotIn("ConditionPathExists=!/var/lib/flint/first-apps/done", unit,
                         "Install again must work once every app was done")

    def test_polkit_allows_exactly_these_starts(self):
        rule = text_of(POLKIT)
        pattern = re.search(r"/(\^flint-first-apps-again@.*?\$)/", rule).group(1)
        for stem in self.launchers:
            self.assertRegex(f"flint-first-apps-again@{stem}.service", pattern)
        for bad in ("flint-first-apps-again@.service", "flint-first-apps-again@../x.service",
                    "flint-first-apps-again@a b.service", "flint-first-apps-again@x.service.d",
                    "flint-first-apps-again@-x.service", "flint-update.service"):
            self.assertNotRegex(bad, pattern)
        self.assertIn('action.lookup("verb") != "start"', rule)
        self.assertIn("subject.active != true || subject.local != true", rule)
        self.assertIn('unit == "flint-first-apps-now.service"', rule)

    def test_stand_in_button_starts_that_unit(self):
        src = text_of(os.path.join(LIB, "first-apps-wait"))
        self.assertIn('f"flint-first-apps-again@{desktop.removesuffix(\'.desktop\')}.service"', src)


# =============================================================================
# 12. What a metered connection holds back
# =============================================================================

class MeteredEstimate(Base):
    def setUp(self):
        super().setUp()
        self.net, self.is_metered = "full", True
        self.notify = functions_of(os.path.join(LIB, "first-apps-notify"), "size_text", "metered_text")

    def test_only_the_apps_still_to_come_and_no_network(self):
        # Brave is there, Signal was removed; Element, Proton VPN, Mail, Pass are to come.
        self.arrive("Brave", "Signal")
        self.remove("Signal")
        self.world.unknown = set()
        status = self.round()
        self.assertEqual(status["phase"], "metered")
        self.assertEqual(self.world.net, [], "a metered round must not fetch anything")
        self.assertEqual(len(self.world.uris), 1)
        asked = set(self.world.uris[0])
        self.assertFalse(asked & set(self.app("Brave").packages + self.app("Signal").packages), asked)
        self.assertEqual(status["download_apps"], 4)
        expected = sum(SIZES[p] for n in ("Element", "Proton VPN", "Proton Mail", "Proton Pass")
                       for p in self.app(n).packages) + DEP_SIZE
        self.assertEqual(status["download_bytes"], expected)
        body = self.stand_in("Element")[1]
        self.assertIn("the 4 apps still to come", body)
        self.assertIn(f"(about {round(expected / 1e6)} MB)", body)

    def test_the_review_case_six_versus_one(self):
        """Finding 12: 0.6 GB with six apps to come and again with only Signal."""
        six = self.round()
        for name in ("Brave", "Element", "Proton VPN", "Proton Mail", "Proton Pass"):
            self.arrive(name)
        one = self.round()
        self.assertEqual(six["download_apps"], 6)
        self.assertEqual(one["download_apps"], 1)
        self.assertEqual(one["download_bytes"], SIZES["signal-desktop"])
        self.assertGreater(six["download_bytes"], one["download_bytes"])
        self.assertIn("the 1 app still to come (about 140 MB)", self.stand_in("Signal")[1])

    def test_unknown_size_says_so(self):
        """Proton Mail before its first fetch: apt doesn't know it. No guess."""
        self.arrive("Brave")
        self.world.unknown = {"proton-mail"}
        status = self.round()
        self.assertEqual(status["download_apps"], 5)
        self.assertIsNone(status["download_bytes"])
        body = self.stand_in("Signal")[1]
        self.assertIn("the 5 apps still to come", body)
        self.assertIn("can't tell how much data", body)
        self.assertIn("charges may apply", body)
        self.assertNotRegex(body, r"\d+(\.\d)? [GM]B")
        self.assertEqual(self.world.net, [])

    def test_downloaded_and_local_files_cost_nothing(self):
        for name in ("Brave", "Signal", "Element", "Proton VPN"):
            self.arrive(name)
        self.world.downloaded = {"proton-pass"}       # a cut-off round got this far
        self.world.local = {"proton-mail"}            # already in Proton's checked folder
        status = self.round()
        self.assertEqual(status["download_apps"], 2)
        self.assertEqual(status["download_bytes"], 0)
        self.assertIn("(about 1 MB)", self.stand_in("Proton Mail")[1])

    def test_apt_failing_or_hanging_is_unknown(self):
        apt = self.fa.Apt(None)
        with mock.patch("subprocess.run", side_effect=subprocess.TimeoutExpired("apt-get", 300)):
            self.assertIsNone(apt.download_size(["signal-desktop"]))
        with mock.patch("subprocess.run", return_value=subprocess.CompletedProcess(
                [], 0, "'https://x/a.deb' a.deb ?? SHA256:0\n", "")):
            self.assertIsNone(apt.download_size(["a"]))
        self.assertEqual(apt.download_size([]), 0)

    def test_not_metered_needs_no_estimate(self):
        self.is_metered = False
        self.round()
        self.assertEqual(self.world.uris, [])

    def test_notice_and_window_say_the_same(self):
        for status in ({"download_apps": 4, "download_bytes": 420_000_000},
                       {"download_apps": 1, "download_bytes": 1_400_000_000},
                       {"download_apps": 5, "download_bytes": None},
                       {"download_apps": 2, "download_bytes": 0},
                       {"apps": [{"state": "installed"}, {"state": "removed"}, {"state": "waiting"}]},
                       {}):
            for offer in (True, False):
                self.assertEqual(self.wait.metered_text(status, offer), self.notify.metered_text(status, offer))
        old = {"phase": "metered"}       # an older installer: no figure
        self.assertNotIn("0.6 GB", self.wait.metered_text(old, True))
        self.assertIn("can't tell", self.wait.metered_text(old, True))
        self.assertIn("the 1 app still to come", self.wait.metered_text(
            {"apps": [{"state": "installed"}, {"state": "removed"}, {"state": "waiting"}]}, True))

    def test_window_counts_without_removed_apps(self):
        self.arrive("Brave", "Signal")
        self.remove("Signal")
        status = {"phase": "working", "ready": 1, "total": 6, "removed": ["Signal"], "apps": []}
        body = self.wait.texts("Element", "element-desktop.desktop", status, "waiting")[1]
        self.assertIn("1 of 5 are ready", body)


# =============================================================================
# 10. The App Store's lists after the first sign-in
# =============================================================================

FAKES = {
    "nmcli": 'echo full',
    "busctl": 'cat "$WORLD/metered" 2>/dev/null || echo "u 4"',
    "systemctl": 'exit 3',                     # nothing is active
    "pkcon": 'echo "pkcon $*" >> "$WORLD/calls"; [ ! -e "$WORLD/hotspot-after-pkcon" ] || echo "u 1" > "$WORLD/metered"',
    "flatpak": 'echo "flatpak $*" >> "$WORLD/calls"',
    # Waiting: after the first look the person joins a home Wi-Fi.
    "sleep": 'echo "sleep $*" >> "$WORLD/sleeps"; [ ! -e "$WORLD/wifi-after-sleep" ] || echo "u 4" > "$WORLD/metered"',
}


@unittest.skipUnless(os.name == "posix" and shutil.which("sh") and shutil.which("stat"),
                     "needs a POSIX sh (run it in WSL or Linux)")
class ListsRefresh(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world = os.path.join(self.tmp.name, "world")
        fakes = os.path.join(self.tmp.name, "bin")
        os.makedirs(self.world)
        os.makedirs(fakes)
        for name, body in FAKES.items():
            path = os.path.join(fakes, name)
            with open(path, "w", encoding="utf-8") as f:
                f.write(f"#!/bin/sh\n{body}\n")
            os.chmod(path, 0o755)
        self.env = {"PATH": f"{fakes}:/usr/bin:/bin", "HOME": os.path.join(self.tmp.name, "home"),
                    "WORLD": self.world, "FLINT_APP_LISTS_AGE": "0",       # every list counts as old
                    "FLINT_APP_LISTS_WAIT": "60", "FLINT_APP_LISTS_POLL": "15"}
        self.stamp = os.path.join(self.env["HOME"], ".local/state/flint/app-lists-fetched")

    def metered(self, value):
        with open(os.path.join(self.world, "metered"), "w", encoding="utf-8") as f:
            f.write(value + "\n")

    def flag(self, name):
        open(os.path.join(self.world, name), "w").close()

    def run_it(self):
        r = subprocess.run(["sh", os.path.join(LIB, "app-lists-refresh")], env=self.env,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        try:
            calls = text_of(os.path.join(self.world, "calls")).splitlines()
        except OSError:
            calls = []
        return calls, r.stdout

    def test_a_hotspot_gets_no_fetch(self):
        for value in ("u 1", "u 3"):            # yes, and NetworkManager's "probably"
            with self.subTest(metered=value):
                self.metered(value)
                calls, said = self.run_it()
                self.assertEqual(calls, [])
                self.assertIn("isn't a phone's hotspot", said)
                self.assertFalse(os.path.exists(self.stamp), "marked as done: the next sign-in wouldn't try")

    def test_fetches_once_an_unmetered_connection_is_there(self):
        self.metered("u 1")
        self.flag("wifi-after-sleep")
        calls, said = self.run_it()
        self.assertEqual([c.split()[0] for c in calls], ["pkcon", "flatpak"])
        self.assertTrue(os.path.exists(self.stamp))

    def test_unmetered_from_the_start(self):
        for value in ("u 4", "u 2", "u 0"):     # guess-no, no, unknown
            with self.subTest(metered=value):
                self.metered(value)
                calls, _ = self.run_it()
                self.assertIn("flatpak", " ".join(calls))
                os.remove(os.path.join(self.world, "calls"))
                self.assertTrue(os.path.exists(self.stamp))
                os.remove(self.stamp)

    def test_a_connection_that_turns_metered_between_the_fetches(self):
        self.metered("u 4")
        self.flag("hotspot-after-pkcon")
        calls, said = self.run_it()
        self.assertEqual([c.split()[0] for c in calls], ["pkcon"])
        self.assertIn("Flathub's list of apps: the connection may charge", said)
        self.assertFalse(os.path.exists(self.stamp))


if __name__ == "__main__":
    unittest.main(verbosity=2)
