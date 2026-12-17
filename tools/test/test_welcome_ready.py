#!/usr/bin/env python3
""""Is my stick ready?" in the welcome window (flint-welcome, welcome_ready.py;
docs/first-use-review.md feature 1), on the build PC with made-up states: no VM,
no network, nothing on this PC is changed.

  - each card has exactly one next step, and says how it stands in words;
  - apps: progress, a hotel Wi-Fi's sign-in page, offline, a connection that may
    charge for data ("Install now", then "starting"), no room, a removed app
    (also with an installer that doesn't know "removed" yet), all done;
  - the recovery key: checking, none, not written down, checked, helper unknown;
  - spares: none, current, old password, old recovery key (per spare and the
    older top-level names), too old, errors, an unfinished backup, on a spare;
  - files that are missing, unreadable or not JSON never crash and never claim
    something that isn't known;
  - with PySide6 (Debian: python3-pyside6.*) and PyGObject: the real window,
    offscreen, with the files and D-Bus answers made up.

    python tools/test/test_welcome_ready.py
"""
import datetime
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
LIB = os.path.join(ROOT, "packages/flint-welcome/root/usr/lib/flint")
WELCOME = os.path.join(LIB, "flint-welcome")
sys.path.insert(0, LIB)
import welcome_ready as ready  # noqa: E402

NAMES = {"brave-origin.desktop": "Brave", "signal-desktop.desktop": "Signal",
         "element-desktop.desktop": "Element", "proton.vpn.app.gtk.desktop": "Proton VPN",
         "proton-mail.desktop": "Proton Mail", "proton-pass.desktop": "Proton Pass"}
ONLINE = {"state": "online", "metered": False}
METERED = {"state": "online", "metered": True}
PORTAL = {"state": "portal", "metered": False}
OFFLINE = {"state": "offline", "metered": False}
UNKNOWN_NET = {"state": "unknown", "metered": False}
TODAY = datetime.date(2026, 12, 16)


def apps(phase, states=None, all_arrived=False, **extra):
    states = states or {}
    data = {"version": 2, "phase": phase, "percent": extra.pop("percent", 0),
            "apps": [{"name": n, "desktop": d, "state": states.get(n, "waiting")} for d, n in NAMES.items()]}
    data.update(extra)
    return {"status": data, "all_arrived": all_arrived}


def five_ready(last="waiting", phase="working", **extra):
    states = {n: "installed" for n in NAMES.values()}
    states["Signal"] = last
    return apps(phase, states, **extra)


def texts(item):
    return " ".join(t for _, t in item.lines)


class Network(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(ready.network_from_nm({"Connectivity": 4, "State": 70, "Metered": 2}),
                         {"state": "online", "metered": False})
        self.assertEqual(ready.network_from_nm({"Connectivity": 2, "State": 60, "Metered": 0})["state"], "portal")
        self.assertEqual(ready.network_from_nm({"Connectivity": 3, "State": 60, "Metered": 0})["state"], "limited")
        self.assertEqual(ready.network_from_nm({"Connectivity": 1, "State": 20, "Metered": 0})["state"], "offline")
        # A phone's hotspot: "probably" counts too.
        self.assertTrue(ready.network_from_nm({"Connectivity": 4, "State": 70, "Metered": 3})["metered"])
        self.assertTrue(ready.network_from_nm({"Connectivity": 4, "State": 70, "Metered": 1})["metered"])
        # Connectivity not checked: connected or not.
        self.assertEqual(ready.network_from_nm({"Connectivity": 0, "State": 70})["state"], "online")
        self.assertEqual(ready.network_from_nm({"Connectivity": 0, "State": 20})["state"], "offline")
        # NetworkManager couldn't be asked, or answered nonsense.
        self.assertEqual(ready.network_from_nm(None)["state"], "unknown")
        self.assertEqual(ready.network_from_nm({"Connectivity": "x"})["state"], "unknown")
        self.assertFalse(ready.network_from_nm({"Connectivity": 1, "State": 20, "Metered": 1})["metered"])


class Apps(unittest.TestCase):
    def test_hotel_wifi(self):
        """The review's example: 5 of 6, Signal waits for the sign-in; one button for it."""
        item = ready.internet_item(PORTAL, five_ready(phase="portal"), NAMES)
        self.assertEqual(item.state, ready.TODO)
        self.assertIn("5 of 6 apps installed. Signal is waiting for you to sign in to this Wi-Fi.", texts(item))
        self.assertEqual((item.button, item.action), ("Open the sign-in page", ready.LAUNCH))
        self.assertEqual(item.todo, "sign in to this Wi-Fi")

    def test_offline(self):
        item = ready.internet_item(OFFLINE, apps("offline"), NAMES)
        self.assertEqual((item.state, item.button), (ready.TODO, "Get online"))
        self.assertIn("0 of 6 apps installed.", texts(item))
        self.assertIn("install the first time this stick is online", texts(item))

    def test_installing_shows_progress(self):
        item = ready.internet_item(ONLINE, five_ready("downloading", current="Signal", percent=83), NAMES)
        self.assertEqual(item.state, ready.BUSY)
        self.assertEqual(item.percent, 83)
        self.assertIn("5 of 6 apps installed. Installing Signal now.", texts(item))
        self.assertEqual(item.lines[0], (ready.DONE, "You're online."))
        # Nothing for the person to do: no step pretends otherwise.
        self.assertEqual(item.action, ready.LAUNCH)
        self.assertEqual(item.todo, "")

    def test_status_still_says_offline_after_connecting(self):
        item = ready.internet_item(ONLINE, apps("offline"), NAMES)
        self.assertEqual(item.state, ready.BUSY)
        self.assertIn("Flint is starting to install", texts(item))

    def test_metered(self):
        item = ready.internet_item(METERED, five_ready(phase="metered"), NAMES)
        self.assertEqual((item.state, item.button, item.action), (ready.TODO, "Install now", ready.INSTALL_NOW))
        self.assertIn("may charge for data", texts(item))
        self.assertNotIn("GB", texts(item))        # no size that may be wrong (review finding 12)
        self.assertIn("can't tell how much data", texts(item))
        for apps_count, known in ((1, True), (6, False)):
            current = five_ready(phase="metered", download_bytes=34_000_000, download_apps=apps_count)
            self.assertEqual("34 MB" in texts(ready.internet_item(METERED, current, NAMES)), known)
        asked = ready.internet_item(METERED, five_ready(phase="metered"), NAMES, install_asked=True)
        self.assertEqual(asked.state, ready.BUSY)
        self.assertEqual(asked.action, ready.LAUNCH)
        self.assertIn("Flint is starting to download Signal.", texts(asked))

    def test_metered_but_status_not_yet(self):
        """Only the installer's own word "metered" offers Install now."""
        item = ready.internet_item(METERED, five_ready(), NAMES)
        self.assertEqual(item.action, ready.LAUNCH)

    def test_no_room(self):
        item = ready.internet_item(ONLINE, five_ready(phase="waiting-space", current="Signal",
                                                      need_bytes=2_500_000_000, free_bytes=900_000_000), NAMES)
        self.assertEqual(item.state, ready.TODO)
        self.assertIn("too little free space for Signal (0.9 GB free, 2.5 GB needed)", texts(item))
        self.assertEqual(item.todo, "make room for your apps")

    def test_waiting_by_itself(self):
        for phase, words in (("waiting-update", "after the restart"), ("waiting-backup", "backup is finished"),
                             ("waiting-setup", "finishing its setup"), ("waiting-repair", "earlier installation"),
                             ("retry", "didn't answer")):
            item = ready.internet_item(ONLINE, five_ready("failed" if phase == "retry" else "waiting", phase=phase),
                                       NAMES)
            self.assertEqual(item.state, ready.BUSY, phase)
            self.assertIn(words, texts(item), phase)
        retry = ready.internet_item(ONLINE, five_ready("failed", phase="retry"), NAMES)
        self.assertIn("Signal's maker didn't answer", texts(retry))

    def test_unreachable(self):
        item = ready.internet_item(ONLINE, five_ready(phase="unreachable"), NAMES)
        self.assertEqual(item.state, ready.TODO)
        self.assertIn("try another network", texts(item))

    def test_all_installed(self):
        item = ready.internet_item(ONLINE, five_ready("installed", phase="done", all_arrived=True), NAMES)
        self.assertEqual(item.state, ready.DONE)
        self.assertIn("All 6 of your apps are installed.", texts(item))
        self.assertEqual(item.button, "Check the connection")
        # Offline with every app there: nothing left to do.
        off = ready.internet_item(OFFLINE, five_ready("installed", phase="done", all_arrived=True), NAMES)
        self.assertEqual(off.state, ready.DONE)
        self.assertEqual(off.lines[0][0], ready.NOTE)

    def test_after_restart_only_done(self):
        """The completion note can't tell us which apps have since been removed."""
        item = ready.internet_item(ONLINE, {"status": ready.MISSING, "all_arrived": True}, NAMES)
        self.assertEqual(item.state, ready.UNKNOWN)
        self.assertIn("can't tell which apps", texts(item))

    def test_removed(self):
        removed = five_ready("removed", phase="working")
        removed["status"]["apps"][2]["state"] = "waiting"          # Element still to come
        item = ready.internet_item(ONLINE, removed, NAMES)
        self.assertEqual(item.state, ready.BUSY)
        self.assertIn("4 of 6 apps installed. Installing Element.", texts(item))
        self.assertIn("You removed Signal, so Flint won't put it back by itself.", texts(item))
        self.assertNotIn("Signal is waiting", texts(item))
        # Offline: Signal isn't promised to come (review finding 11).
        offline = ready.internet_item(OFFLINE, dict(removed, status=dict(removed["status"], phase="offline")), NAMES)
        self.assertIn("Element installs the first time", texts(offline))
        self.assertNotIn("Signal installs", texts(offline))
        # All others there: done, and the removed one is the person's choice.
        done = ready.internet_item(ONLINE, five_ready("removed", phase="done", all_arrived=True), NAMES)
        self.assertEqual(done.state, ready.DONE)
        self.assertIn("All 5 of your apps are installed.", texts(done))

    def test_removed_with_older_installer(self):
        """Without the "removed" state: once done, a missing app was removed."""
        item = ready.internet_item(ONLINE, five_ready("waiting", phase="done", all_arrived=True), NAMES)
        self.assertEqual(item.state, ready.DONE)
        self.assertIn("You removed Signal", texts(item))

    def test_unknown(self):
        for status in (ready.MISSING, None, {"phase": "working"}):
            item = ready.internet_item(ONLINE, {"status": status, "all_arrived": False}, NAMES)
            self.assertEqual(item.state, ready.UNKNOWN)
            self.assertIn("can't see yet", texts(item))
        # The connection unknown, the apps all there: not "done" for sure, never "to do".
        item = ready.internet_item(UNKNOWN_NET, five_ready("installed", phase="done", all_arrived=True), NAMES)
        self.assertEqual(item.state, ready.UNKNOWN)

    def test_without_flint_apps(self):
        item = ready.internet_item(PORTAL)
        self.assertEqual((item.state, item.button, len(item.lines)), (ready.TODO, "Open the sign-in page", 1))
        self.assertEqual(ready.internet_item(ONLINE).state, ready.DONE)

    def test_reading(self):
        with tempfile.TemporaryDirectory() as tmp:
            listing = os.path.join(tmp, "first-apps")
            with open(listing, "w", encoding="utf-8") as f:
                f.write("# name | launcher | packages\nBrave | brave-origin.desktop | brave-origin\n\n"
                        "Signal|signal-desktop.desktop|signal-desktop  # its maker\nbroken line\n")
            self.assertEqual(ready.app_names(listing), {"brave-origin.desktop": "Brave",
                                                        "signal-desktop.desktop": "Signal"})
            self.assertIsNone(ready.app_names(os.path.join(tmp, "none")))
            status = os.path.join(tmp, "status.json")
            self.assertEqual(ready.read_apps(status, os.path.join(tmp, "done")),
                             {"status": ready.MISSING, "all_arrived": False})
            with open(status, "w", encoding="utf-8") as f:
                f.write("{half")
            self.assertIsNone(ready.read_apps(status, os.path.join(tmp, "done"))["status"])
            with open(status, "w", encoding="utf-8") as f:
                f.write("[1, 2]")
            self.assertIsNone(ready.read_json(status))


class Recovery(unittest.TestCase):
    def test_states(self):
        self.assertEqual(ready.recovery_item(ready.CHECKING).state, ready.BUSY)
        none = ready.recovery_item({"available": True, "recovery_key": False})
        self.assertEqual((none.state, none.button), (ready.TODO, "Create a recovery key"))
        half = ready.recovery_item({"available": True, "recovery_key": True, "recovery_confirmed": False})
        self.assertEqual((half.state, half.button), (ready.TODO, "Make a new recovery key"))
        self.assertIn("didn't confirm", texts(half))
        good = ready.recovery_item({"available": True, "recovery_key": True, "recovery_confirmed": True})
        self.assertEqual((good.state, good.button), (ready.DONE, "Open Password"))
        self.assertIn("checked", texts(good))
        pending = ready.recovery_item({"available": True, "recovery_key": True, "recovery_confirmed": True,
                                       "pending": True})
        self.assertEqual(pending.state, ready.TODO)
        self.assertIn("Restart Flint", texts(pending))
        odd = ready.recovery_item({"available": True, "recovery_key": True, "recovery_confirmed": True,
                                   "mismatch": True})
        self.assertEqual(odd.state, ready.TODO)
        self.assertIn("Your files are fine", texts(odd))

    def test_unknown_never_claims(self):
        for status in (None, {}, {"available": False, "recovery_key": True, "recovery_confirmed": True}):
            item = ready.recovery_item(status)
            self.assertEqual((item.state, item.button), (ready.UNKNOWN, "Open Password"), status)
            self.assertNotIn("You have a recovery key", texts(item))
            self.assertNotIn("don't have", texts(item))


def spare(name, days, **extra):
    at = datetime.datetime(2026, 12, 16, 9, tzinfo=datetime.timezone.utc) - datetime.timedelta(days=days)
    return dict({"uuid": name, "name": name, "last_ok": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                 "proven": "2026-12-01T10:00:00Z"}, **extra)


class Spares(unittest.TestCase):
    def backup(self, **status):
        return ready.backup_item(status, TODAY)

    def test_none(self):
        for status in (ready.MISSING, {}, {"spares": []}):
            item = ready.backup_item(status, TODAY)
            self.assertEqual((item.state, item.button), (ready.TODO, "Back up Flint"))
            self.assertIn("don't have a spare stick", texts(item))

    def test_unreadable(self):
        item = ready.backup_item(None, TODAY)
        self.assertEqual(item.state, ready.UNKNOWN)
        self.assertNotIn("don't have", texts(item))

    def test_current(self):
        item = self.backup(spares=[spare("SanDisk Ultra", 0)], last_success=spare("x", 0)["last_ok"])
        self.assertEqual((item.state, item.button), (ready.DONE, "Back up Flint"))
        self.assertIn("SanDisk Ultra is up to date: backed up today.", texts(item))

    def test_untried_is_said_but_current(self):
        item = self.backup(spares=[spare("Kingston", 1, proven="")])
        self.assertEqual(item.state, ready.DONE)
        self.assertIn("backed up yesterday. Not yet tried", texts(item))

    def test_two_spares_one_behind(self):
        """Review finding 2: a new recovery key, a backup to only one of two spares."""
        item = self.backup(spares=[spare("A", 0, old_password=False, old_recovery=False),
                                   spare("B", 2, old_password=False, old_recovery=True)], old_recovery="B")
        self.assertEqual((item.state, item.button), (ready.TODO, "Back up now"))
        self.assertEqual(item.lines[0], (ready.DONE, "A is up to date: backed up today."))
        self.assertEqual(item.lines[1][0], ready.TODO)
        self.assertIn("B doesn't have your latest recovery key change", item.lines[1][1])
        self.assertEqual(item.todo, "back up to your spares")

    def test_older_status_names_only(self):
        """Before the per-spare flags: the first such spare's name at the top."""
        item = self.backup(spares=[spare("A", 0), spare("B", 0)], old_password="B")
        self.assertEqual([s for s, _ in item.lines], [ready.DONE, ready.TODO])
        self.assertIn("B still opens with your old password", texts(item))
        both = self.backup(spares=[spare("A", 0, old_password=True, old_recovery=True)])
        self.assertIn("A still opens with your old password. It doesn't have your latest recovery key change", texts(both))

    def test_too_old(self):
        item = self.backup(spares=[spare("A", ready.STALE_DAYS + 6)])
        self.assertEqual(item.state, ready.TODO)
        self.assertIn("was last backed up 20 days ago", texts(item))
        self.assertEqual(self.backup(spares=[spare("A", ready.STALE_DAYS - 1)]).state, ready.DONE)

    def test_errors(self):
        item = self.backup(spares=[spare("A", 0)], spare_errors="A")
        self.assertEqual(item.state, ready.TODO)
        self.assertIn("different stick", texts(item))

    def test_unfinished(self):
        ok = spare("A", 3)
        item = self.backup(spares=[ok], last_success=ok["last_ok"], last_failure="2026-12-15T20:00:00Z")
        self.assertEqual(item.state, ready.TODO)
        self.assertIn("Your last backup didn't finish (Tuesday 15 December)", item.lines[0][1])
        older = self.backup(spares=[ok], last_success=ok["last_ok"], last_failure="2026-12-01T20:00:00Z")
        self.assertEqual(older.state, ready.DONE)

    def test_on_a_spare(self):
        item = self.backup(this_is_spare={"made": "2026-12-10T08:00:00Z"})
        self.assertIn("You're using your spare stick, a copy from Thursday 10 December.", texts(item))
        self.assertEqual(item.state, ready.TODO)

    def test_no_complete_copy(self):
        item = self.backup(spares=[{"uuid": "x", "name": "A", "last_ok": "", "proven": ""}])
        self.assertEqual(item.state, ready.TODO)
        self.assertIn("A has no complete backup", texts(item))


class Summary(unittest.TestCase):
    def test_summary(self):
        done = ready.Item(ready.DONE, [(ready.DONE, "x")], "b")
        todo = ready.Item(ready.TODO, [(ready.TODO, "x")], "b", todo="create a recovery key")
        todo2 = ready.Item(ready.TODO, [(ready.TODO, "x")], "b", todo="make a spare stick")
        busy = ready.Item(ready.BUSY, [(ready.BUSY, "x")], "b")
        unknown = ready.Item(ready.UNKNOWN, [(ready.UNKNOWN, "x")], "b")
        self.assertIsNone(ready.summary([]))
        self.assertEqual(ready.summary([done, done])[0], ready.DONE)
        state, text = ready.summary([done, todo, todo2, busy])
        self.assertEqual(state, ready.TODO)
        self.assertIn("Still to do: create a recovery key and make a spare stick.", text)
        self.assertIn("working on the rest", text)
        self.assertEqual(ready.summary([done, busy])[0], ready.BUSY)
        self.assertEqual(ready.summary([done, unknown])[0], ready.UNKNOWN)
        self.assertIn("couldn't be checked", ready.summary([todo, unknown])[1])
        self.assertNotIn("ready", ready.summary([done, unknown])[1].lower().replace("is my stick ready", ""))

    def test_every_item_has_one_button_and_words(self):
        items = [ready.internet_item(n, a, NAMES, asked)
                 for n in (ONLINE, METERED, PORTAL, OFFLINE, UNKNOWN_NET, {"state": "limited", "metered": False})
                 for a in (apps("offline"), five_ready(phase="metered"), five_ready("installed", phase="done"),
                           {"status": None, "all_arrived": False})
                 for asked in (False, True)]
        items += [ready.recovery_item(s) for s in (None, ready.CHECKING, {"available": True})]
        items += [ready.backup_item(s, TODAY) for s in (None, ready.MISSING, {"spares": [spare("A", 30)]})]
        for item in items:
            self.assertTrue(item.button, item)
            self.assertIn(item.action, (ready.LAUNCH, ready.INSTALL_NOW))
            self.assertTrue(item.lines and all(s in ready.STATE_WORDS and t for s, t in item.lines), item)
            if item.state == ready.TODO:
                self.assertTrue(item.todo, item)


# --- The real window, offscreen ------------------------------------------------------------------

def have_qt():
    try:
        import gi  # noqa: F401
        import PySide6.QtWidgets  # noqa: F401
        return True
    except ImportError:
        return False


@unittest.skipUnless(have_qt(), "needs PySide6 and PyGObject (Debian: python3-pyside6.qtwidgets, python3-gi)")
class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = cls.tmp.name
        cls.apps_dir = os.path.join(tmp, "applications")
        os.makedirs(cls.apps_dir)
        for name in ("flint-wifi-signin", "flint-password", "flint-backup", "flint-help", "flint-check-pc",
                     "flint-from-windows", "signal-desktop"):
            with open(os.path.join(cls.apps_dir, name + ".desktop"), "w", encoding="utf-8") as f:
                f.write(f"[Desktop Entry]\nType=Application\nName={name}\nComment=Made up\nIcon=computer\n"
                        "Exec=/bin/true\n")
        os.environ["XDG_DATA_DIRS"] = tmp
        os.environ["XDG_DATA_HOME"] = os.path.join(tmp, "nothing")
        os.environ["XDG_STATE_HOME"] = os.path.join(tmp, "state")
        cls.launched = []
        sys.modules["flint_launch"] = types.SimpleNamespace(
            launch=lambda info: cls.launched.append(info.get_id()) or True, open_url=lambda _: True)
        loader = importlib.machinery.SourceFileLoader("flint_welcome", WELCOME)
        cls.tour = importlib.util.module_from_spec(importlib.util.spec_from_loader("flint_welcome", loader))
        loader.exec_module(cls.tour)
        cls.app = cls.tour.QApplication.instance() or cls.tour.QApplication([])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def make(self, net, recovery, apps_status, backup):
        tour, tmp = self.tour, self.tmp.name
        status = os.path.join(tmp, "status.json")
        with open(status, "w", encoding="utf-8") as f:
            json.dump(apps_status, f)
        backup_file = os.path.join(tmp, "backup-status.json")
        with open(backup_file, "w", encoding="utf-8") as f:
            json.dump(backup, f)
        listing = os.path.join(tmp, "first-apps")
        with open(listing, "w", encoding="utf-8") as f:
            f.writelines(f"{n} | {d} | x\n" for d, n in NAMES.items())
        patches = [mock.patch.object(tour.ready, "APPS_STATUS", status),
                   mock.patch.object(tour.ready, "APPS_DONE", os.path.join(tmp, "done")),
                   mock.patch.object(tour.ready, "APPS_LIST", listing),
                   mock.patch.object(tour.ready, "BACKUP_STATUS", backup_file),
                   mock.patch.object(tour, "WAITING", self.apps_dir),
                   mock.patch.object(tour, "network_now", lambda: net),
                   mock.patch.object(tour, "recovery_now", lambda: recovery)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        window = tour.Window()
        self.addCleanup(window.deleteLater)
        window.resize(360, 640)           # a small screen
        window.show()
        self.settle(window)
        return window

    def settle(self, window):
        from PySide6.QtCore import QDeadlineTimer, QEventLoop
        deadline = QDeadlineTimer(3000)
        while not deadline.hasExpired():
            self.app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
            if window.network_known and window.recovery != ready.CHECKING:
                break
        self.app.processEvents()

    def shown(self, window):
        from PySide6.QtWidgets import QLabel
        return " ".join(label.text() for label in window.findChildren(QLabel) if label.isVisible())

    def test_hotel_wifi_small_screen(self):
        tour = self.tour
        window = self.make(PORTAL, {"available": True, "recovery_key": True, "recovery_confirmed": False},
                           five_ready(phase="portal")["status"],
                           {"spares": [spare("A", 0, old_recovery=True)], "old_recovery": "A"})
        cards = window.cards
        self.assertEqual(set(cards), {tour.WIFI, tour.PASSWORD, tour.BACKUP, "flint-help.desktop"})
        self.assertEqual(cards[tour.WIFI].button.text(), "Open the sign-in page")
        self.assertEqual(cards[tour.PASSWORD].button.text(), "Make a new recovery key")
        self.assertEqual(cards[tour.BACKUP].button.text(), "Back up now")
        text = self.shown(window)
        self.assertIn("Signal is waiting for you to sign in to this Wi-Fi.", text)
        self.assertIn("Still to do: sign in to this Wi-Fi, finish your recovery key and back up to your spare.",
                      text)
        # One button per step, plus the two small ones and Close: no step twice.
        from PySide6.QtWidgets import QPushButton
        names = [b.text() for b in window.findChildren(QPushButton) if b.isVisible()]
        self.assertEqual(len(names), len(set(names)), names)
        self.assertIn("Check this PC", names)
        self.assertIn("Bring my files from Windows", names)
        self.assertEqual(sum("sign-in" in n for n in names), 1)
        # Small screen: nothing wider than the window.
        inside = window.findChild(tour.QScrollArea).widget()
        self.assertLessEqual(inside.width(), window.width())
        # Screen readers hear the state with the button.
        self.assertIn("To do:", cards[tour.WIFI].button.accessibleDescription())

    def test_reinstall_after_restart_without_start_menu_entry(self):
        # The installer's temporary menu entries are gone from the session.
        # Welcome can still open its confirmation using the packaged launcher.
        tour = self.tour
        done = os.path.join(self.tmp.name, "done")
        with open(done, "w"):
            pass
        self.addCleanup(os.unlink, done)
        data = five_ready("removed", phase="done")["status"]
        with mock.patch.object(tour.ready, "installed_now", return_value=data) as check:
            window = self.make(ONLINE, None, None, {})
            from PySide6.QtCore import QDeadlineTimer
            deadline = QDeadlineTimer(3000)
            while window.installed is None and not deadline.hasExpired():
                self.app.processEvents()
            window.look()
            check.assert_called_once()
        self.assertIn("You removed Signal", self.shown(window))
        self.assertTrue(window.again.isVisible())
        actions = window.again.menu().actions()
        self.assertEqual([a.text() for a in actions], ["Signal…"])
        with mock.patch.object(tour.flint_launch, "launch", return_value=True) as launch:
            actions[0].trigger()
            self.assertEqual(launch.call_args.args[0].get_filename(), os.path.join(self.apps_dir, "signal-desktop.desktop"))
        window.got_apps(five_ready("installed", phase="done")["status"])
        self.assertFalse(window.again.isVisible())

    def test_metered_install_now(self):
        tour = self.tour
        window = self.make(METERED, {"available": True, "recovery_key": True, "recovery_confirmed": True},
                           five_ready(phase="metered")["status"], {"spares": [spare("A", 0)]})
        card = window.cards[tour.WIFI]
        self.assertEqual(card.button.text(), "Install now")
        with mock.patch.object(tour.subprocess, "Popen") as popen:
            card.button.click()
        self.assertEqual(popen.call_args[0][0], ["systemctl", "start", "--no-block", tour.INSTALL_UNIT])
        self.assertIn("Flint is starting to download Signal.", self.shown(window))
        self.assertNotEqual(card.button.text(), "Install now")
        self.assertEqual(window.cards[tour.PASSWORD].item.state, ready.DONE)
        self.assertEqual(window.cards[tour.BACKUP].item.state, ready.DONE)

    def test_launch_and_opening(self):
        tour = self.tour
        window = self.make(ONLINE, None, five_ready("installed", phase="done")["status"], {})
        card = window.cards[tour.PASSWORD]
        self.assertEqual(card.button.text(), "Open Password")         # couldn't ask: honest
        self.assertIn("couldn't check", self.shown(window))
        self.assertIn("Some steps couldn't be checked.", self.shown(window))
        before = len(self.launched)
        card.button.click()
        self.assertEqual(self.launched[before:], ["flint-password.desktop"])
        self.assertEqual((card.button.text(), card.button.isEnabled()), (tour.OPENING, False))
        window.show_state()          # a look meanwhile doesn't undo "Opening…"
        self.assertEqual(card.button.text(), tour.OPENING)
        card.opened()
        self.assertEqual((card.button.text(), card.button.isEnabled()), ("Open Password", True))

    def test_all_ready(self):
        window = self.make(ONLINE, {"available": True, "recovery_key": True, "recovery_confirmed": True},
                           five_ready("installed", phase="done")["status"], {"spares": [spare("A", 1)]})
        self.assertIn("Yes. Your stick is ready", self.shown(window))


if __name__ == "__main__":
    unittest.main(verbosity=1)
