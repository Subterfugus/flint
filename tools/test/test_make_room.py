#!/usr/bin/env python3
"""Make room (/usr/lib/flint/make-room, first-use review feature 3), on the
build PC: no VM, no real stick, nothing outside a temporary folder is read for
the person's files or changed. apt, dpkg and flatpak are made up.

  - how much to free: 3 GB free, or 4 GB once the emergency space was used;
    "programs may stop working" below 1 GB; updates waiting for room (U-5);
  - the largest downloads (no symbolic links followed, hard links once, a
    limit on how much it looks at), the Trash, removable apps of the three
    kinds with the button that opens their own way to remove them;
  - the space Flint keeps (emergency space, Undo copies, backups) explained;
  - Start menu entries for the buttons that a desktop reads back unchanged;
  - nothing is deleted and nothing asks for a password: no such call in it;
  - with PySide6 (offscreen): the window is there before anything is looked
    at, each button opens the right thing, "Check again" says how much was
    really freed (the emergency space coming back counted), it fits a narrow
    window, and every button has a name a screen reader can say.

    python3 tools/test/test_make_room.py
(The window's tests are skipped where PySide6 can't be imported.)
"""
import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PROGRAM = os.path.join(ROOT, "packages/flint-desktop/root/usr/lib/flint/make-room")
ENTRY = os.path.join(ROOT, "packages/flint-desktop/root/usr/share/applications/flint-make-room.desktop")
GiB = 1 << 30
POSIX = os.name == "posix"


def load():
    loader = importlib.machinery.SourceFileLoader("make_room", PROGRAM)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("make_room", loader))
    loader.exec_module(module)
    return module


mr = load()


def write(path, size=0, data=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if data is not None else os.urandom(size))
    return path


def glib_exec(value):
    """How GLib reads a Start menu entry's Exec= (key file escapes, %%, then the
    shell's double quotes: the only quoting exec_line writes)."""
    unescaped, i = "", 0
    while i < len(value):
        c = value[i]
        if c == "\\":
            nxt = value[i + 1]
            assert nxt in "\\snt r", f"invalid key file escape \\{nxt}"
            unescaped += {"\\": "\\", "s": " ", "n": "\n", "t": "\t", "r": "\r"}[nxt]
            i += 2
            continue
        unescaped += c
        i += 1
    assert not re.search(r"%[^%]", unescaped.replace("%%", "")), "a field code"
    line = unescaped.replace("%%", "%")
    argv, i = [], 0
    while i < len(line):
        if line[i] == " ":
            i += 1
            continue
        assert line[i] == '"', line
        i += 1
        word = ""
        while line[i] != '"':
            if line[i] == "\\" and line[i + 1] in '$`"\\':
                word += line[i + 1]
                i += 2
            else:
                word += line[i]
                i += 1
        argv.append(word)
        i += 1
    return argv


class Place(unittest.TestCase):
    """A temporary Home, /var/lib/flint and /.snapshots."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="make-room-")
        t = self.tmp.name
        self.home = os.path.join(t, "home")
        self.lib = os.path.join(t, "lib")
        self.snaps = os.path.join(t, "snapshots")
        self.run_dir = os.path.join(t, "run")
        for d in (self.home, self.lib, self.snaps, self.run_dir):
            os.makedirs(d)
        if POSIX:
            os.chmod(self.run_dir, 0o700)
        self.patches = [
            mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home,
                                         "XDG_DATA_HOME": os.path.join(self.home, ".local", "share"),
                                         "XDG_CONFIG_HOME": os.path.join(self.home, ".config"),
                                         "XDG_RUNTIME_DIR": self.run_dir}),
            mock.patch.object(mr, "LIB", self.lib),
            mock.patch.object(mr, "SNAPSHOTS", self.snaps),
        ]
        for p in self.patches:
            p.start()
        self.downloads = os.path.join(self.home, "Downloads")
        os.makedirs(self.downloads)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()


class Amounts(Place):
    def test_words_for_sizes(self):
        self.assertEqual(mr.human(2.84e9), "2.8 GB")
        self.assertEqual(mr.human(350.4e6), "350 MB")
        self.assertEqual(mr.human(999.6e6), "1.0 GB")
        self.assertEqual(mr.human(2048), "2 KB")
        self.assertEqual(mr.about(0.81e9), "0.9 GB")          # rounded up: then it is enough
        self.assertEqual(mr.about(1e9), "1.0 GB")
        self.assertEqual(mr.about(1), "0.1 GB")

    def test_how_much_to_free(self):
        self.assertEqual(mr.need(2 * GiB, "kept"), (1 * GiB, "warn"))
        self.assertEqual(mr.need(3 * GiB, "kept"), (0, ""))
        self.assertEqual(mr.need(GiB // 2, "kept"), (3 * GiB - GiB // 2, "urgent"))
        self.assertEqual(mr.need(3 * GiB, "used"), (1 * GiB, "reserve"))
        self.assertEqual(mr.need(GiB // 2, "used"), (4 * GiB - GiB // 2, "urgent"))
        self.assertEqual(mr.need(5 * GiB, "unknown"), (0, ""))

    def test_emergency_space(self):
        self.assertEqual(mr.reserve_state(), "waiting")
        write(os.path.join(self.lib, "health", "reserve-released"), data=b"2026-12-16T10:00:00+00:00\n")
        self.assertEqual(mr.reserve_state(), "used")
        write(os.path.join(self.snaps, "flint-space-reserve"), data=b"")
        self.assertEqual(mr.reserve_state(), "kept")

    @unittest.skipUnless(POSIX and os.geteuid() != 0, "needs a folder that can't be read")
    def test_emergency_space_that_cant_be_seen(self):
        os.chmod(self.snaps, 0)
        try:
            self.assertEqual(mr.reserve_state(), "unknown")
            self.assertIsNone(mr.undo_copies())
        finally:
            os.chmod(self.snaps, 0o755)

    def test_updates_waiting_for_room(self):
        self.assertIsNone(mr.waiting_update())
        write(os.path.join(self.lib, "updates", "notices", "U-5.json"), data=json.dumps(
            {"id": "U-5", "created": "2026-12-03T10:15:00Z", "args": {"n": 2.3}}).encode())
        self.assertEqual(mr.waiting_update(), {"gb": "2.3 GB", "date": "3 December 2026"})
        write(os.path.join(self.lib, "updates", "notices", "U-5.json"), data=b'{"id": "U-5", "args": {}}')
        self.assertEqual(mr.waiting_update(), {"gb": "1.0 GB", "date": ""})

    def test_backups_and_undo_copies(self):
        self.assertFalse(mr.backups_hold())
        write(os.path.join(self.lib, "backup-status.json"), data=b'{"spares": [], "this_is_spare": null}')
        self.assertFalse(mr.backups_hold())
        write(os.path.join(self.lib, "backup-status.json"), data=b'{"spares": [{"uuid": "x"}]}')
        self.assertTrue(mr.backups_hold())
        write(os.path.join(self.lib, "backup-status.json"), data=b'{"spares": [], "this_is_spare": {"made": ""}}')
        self.assertTrue(mr.backups_hold())
        self.assertEqual(mr.undo_copies(), 0)
        updates = os.path.join(self.snaps, "updates")
        os.makedirs(os.path.join(updates, "update-20261201-101500"))
        write(os.path.join(updates, "update-20261201-101500.info"), data=b"")
        os.makedirs(os.path.join(updates, "update-20261210-101500"))      # never finished: no .info
        self.assertEqual(mr.undo_copies(), 1)


class Downloads(Place):
    def test_the_largest_first(self):
        # (Sizes a whole block apart: what counts is the space a file takes.)
        for name, size in (("small.txt", 100), ("film.mp4", 9000), ("setup.iso", 20000), ("photo.jpg", 4000)):
            write(os.path.join(self.downloads, name), size)
        write(os.path.join(self.downloads, "unpacked", "inner", "big.bin"), 14000)
        found = mr.largest_downloads(self.downloads, show=3, smallest=1000)
        self.assertTrue(found["complete"])
        self.assertEqual([f["name"] for f in found["files"]],
                         ["setup.iso", os.path.join("unpacked", "inner", "big.bin"), "film.mp4"])
        self.assertTrue(all(f["size"] >= 9000 for f in found["files"]))
        self.assertEqual(mr.downloads_folder(), self.downloads)

    def test_downloads_folder_from_user_dirs(self):
        elsewhere = os.path.join(self.home, "Fetched")
        os.makedirs(elsewhere)
        write(os.path.join(self.home, ".config", "user-dirs.dirs"),
              data=b'XDG_DOWNLOAD_DIR="$HOME/Fetched"\n')
        self.assertEqual(os.path.normpath(mr.downloads_folder()), os.path.join(self.home, "Fetched"))
        write(os.path.join(self.home, ".config", "user-dirs.dirs"), data=b'XDG_DOWNLOAD_DIR="$HOME/"\n')
        self.assertEqual(mr.downloads_folder(), self.downloads)        # (never all of Home)

    @unittest.skipUnless(POSIX, "symbolic and hard links")
    def test_links_are_not_followed_and_counted_once(self):
        outside = os.path.join(self.tmp.name, "elsewhere")
        write(os.path.join(outside, "huge.bin"), 50000)
        os.symlink(outside, os.path.join(self.downloads, "link-to-folder"))
        os.symlink(os.path.join(outside, "huge.bin"), os.path.join(self.downloads, "link-to-file"))
        write(os.path.join(self.downloads, "a.bin"), 8000)
        os.link(os.path.join(self.downloads, "a.bin"), os.path.join(self.downloads, "b.bin"))
        found = mr.largest_downloads(self.downloads, smallest=1000)
        self.assertEqual(len(found["files"]), 1)
        self.assertIn(found["files"][0]["name"], ("a.bin", "b.bin"))

    def test_it_stops_looking_after_a_while(self):
        for i in range(30):
            write(os.path.join(self.downloads, f"f{i:02}.bin"), 2000)
        found = mr.largest_downloads(self.downloads, smallest=1000, budget=mr.Budget(entries=10))
        self.assertFalse(found["complete"])
        self.assertLessEqual(len(found["files"]), 8)
        stopped = mr.largest_downloads(self.downloads, smallest=1000, budget=mr.Budget(stop=lambda: True))
        self.assertFalse(stopped["complete"])
        self.assertEqual(stopped["files"], [])

    def test_no_downloads_folder(self):
        os.rmdir(self.downloads)
        self.assertEqual(mr.largest_downloads(), {"folder": "", "files": [], "complete": True})

    def test_gone(self):
        path = write(os.path.join(self.downloads, "x.iso"), 10)
        thing = {"path": path}
        self.assertFalse(mr.gone(thing))
        os.unlink(path)
        self.assertTrue(mr.gone(thing))


class Trash(Place):
    def test_trash(self):
        self.assertEqual(mr.trash(), {"size": 0, "items": 0, "complete": True})
        files = os.path.join(self.home, ".local", "share", "Trash", "files")
        write(os.path.join(files, "old.odt"), 3000)
        write(os.path.join(files, "Old folder", "a.jpg"), 5000)
        write(os.path.join(self.home, ".local", "share", "Trash", "info", "old.odt.trashinfo"), 100)
        found = mr.trash()
        self.assertEqual(found["items"], 2)
        self.assertGreaterEqual(found["size"], 8000)
        self.assertTrue(found["complete"])


class Apps(Place):
    def test_appimages(self):
        share = os.path.join(self.home, ".local", "share")
        write(os.path.join(share, "flint-apps", "obsidian", "obsidian.AppImage"), 7000)
        write(os.path.join(share, "applications", "flint-app-obsidian.desktop"),
              data=b"[Desktop Entry]\nName=Obsidian\n\n[Desktop Action remove]\nName=Remove this app\n")
        os.makedirs(os.path.join(share, "flint-apps", ".new-x1"))           # (half an installation)
        apps = mr.appimages()
        self.assertEqual(len(apps), 1)
        self.assertEqual(apps[0]["name"], "Obsidian")
        self.assertGreaterEqual(apps[0]["size"], 7000)
        self.assertEqual(apps[0]["argv"], ["/usr/lib/flint/install-download", "--remove", "obsidian"])
        self.assertFalse(mr.gone(apps[0]))

    def test_makers_apps(self):
        share = os.path.join(self.home, ".local", "share", "applications")
        write(os.path.join(share, "signal-desktop.desktop"), data=b"[Desktop Entry]\nName=Signal\n")
        calls = []

        def run(argv, timeout=120):
            calls.append(argv)
            if argv[0].endswith("remove-app"):
                return ("signal-desktop.desktop signal-desktop\nbrave-origin.desktop brave-origin\n"
                        "../evil.desktop evil\nnonsense\n")
            if argv[0] == "dpkg-query":
                return "signal-desktop\t420000\nbrave-origin\t\n"
            return ""

        with mock.patch.object(mr, "run", run):
            apps = mr.maker_apps()
        self.assertEqual(calls[0], ["/usr/lib/flint/remove-app", "--list"])
        self.assertEqual(calls[1][:3], ["dpkg-query", "-W", "-f=${Package}\t${Installed-Size}\n"])
        self.assertEqual(calls[1][3:], ["--", "brave-origin", "signal-desktop"])
        by_name = {a["name"]: a for a in apps}
        self.assertEqual(set(by_name), {"Signal", "brave-origin"})
        self.assertEqual(by_name["Signal"]["size"], 420000 * 1024)
        self.assertEqual(by_name["Signal"]["argv"], ["/usr/lib/flint/remove-app", "signal-desktop.desktop"])
        self.assertEqual(by_name["brave-origin"]["size"], 0)

    def test_app_store_apps(self):
        out = ("org.gimp.GIMP\tGNU Image Manipulation Program\t1.2 GB\tsystem\n"
               "com.example.Tool\tTool\t350.5 MB\tuser\n"
               "bad id;rm\tX\t1 GB\tsystem\n")
        with mock.patch.object(mr.shutil, "which", lambda name: "/usr/bin/" + name), \
                mock.patch.object(mr, "run", lambda argv, timeout=120: out):
            apps = mr.flatpak_apps()
        self.assertEqual([a["name"] for a in apps], ["GNU Image Manipulation Program", "Tool"])
        self.assertEqual(apps[0]["size"], 1200000000)
        self.assertEqual(apps[1]["size"], 350500000)
        self.assertEqual(apps[0]["argv"], ["plasma-discover", "--backends", "packagekit-backend,flatpak-backend",
                                           "--application", "appstream://org.gimp.GIMP"])
        self.assertEqual(apps[0]["there"], os.path.join("/var/lib/flatpak", "app", "org.gimp.GIMP"))
        self.assertTrue(apps[1]["there"].endswith(os.path.join("flatpak", "app", "com.example.Tool")))
        with mock.patch.object(mr.shutil, "which", lambda name: None):
            self.assertEqual(mr.flatpak_apps(), [])

    def test_sizes_from_flatpak(self):
        self.assertEqual(mr.parse_size("512 bytes"), 512)
        self.assertEqual(mr.parse_size("1.5 kB"), 1500)
        self.assertEqual(mr.parse_size("2,5 GB"), 2500000000)
        self.assertEqual(mr.parse_size("?"), 0)

    def test_the_biggest_first(self):
        fake = [{"kind": "maker", "name": "b", "size": 5}, {"kind": "maker", "name": "a", "size": 9}]
        with mock.patch.object(mr, "maker_apps", lambda: fake), mock.patch.object(mr, "appimages", lambda b=None: []), \
                mock.patch.object(mr, "flatpak_apps", lambda: [{"kind": "flatpak", "name": "c", "size": 7}]):
            self.assertEqual([a["name"] for a in mr.removable_apps()], ["a", "c", "b"])


class Buttons(Place):
    def test_exec_lines_are_read_back_unchanged(self):
        for argv in (["dolphin", "--select", "/home/robin/Downloads/My \"best\" $HOME `x` \\ 100% film.mp4"],
                     ["/usr/lib/flint/remove-app", "signal-desktop.desktop"],
                     ["plasma-discover", "--backends", "packagekit-backend,flatpak-backend", "--mode", "installed"],
                     ["dolphin", "--select", "/home/robin/Downloads/%f %u ;&|<>(){}*?[]~#'"]):
            self.assertEqual(glib_exec(mr.exec_line(argv)), argv)
        with self.assertRaises(ValueError):
            mr.exec_line(["dolphin", "--select", "/home/robin/two\nlines"])

    @unittest.skipUnless(POSIX, "XDG_RUNTIME_DIR")
    def test_launchers_stay_private_and_in_memory(self):
        path = mr.launcher(["/usr/lib/flint/remove-app", "signal-desktop.desktop"])
        self.assertTrue(path.startswith(os.path.join(self.run_dir, "flint-make-room") + os.sep))
        with open(path, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("NoDisplay=true\n", text)
        line = re.search(r"^Exec=(.*)$", text, re.M).group(1)
        self.assertEqual(glib_exec(line), ["/usr/lib/flint/remove-app", "signal-desktop.desktop"])
        self.assertEqual(os.stat(os.path.dirname(path)).st_mode & 0o777, 0o700)
        os.utime(path, (time.time() - 600, time.time() - 600))       # an old one goes
        mr.launcher(["true"])
        self.assertFalse(os.path.exists(path))
        self.assertEqual(mr.launcher(["dolphin", "--select", "/a\nb"]), "")
        os.chmod(os.path.join(self.run_dir, "flint-make-room"), 0o755)  # someone else could read it: not used
        self.assertEqual(mr.launcher(["true"]), "")
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": ""}):
            self.assertEqual(mr.launcher(["true"]), "")


class DeletesNothing(unittest.TestCase):
    def test_no_deleting_and_no_password(self):
        with open(PROGRAM, encoding="utf-8") as f:
            source = f.read()
        code = "\n".join(line.split("#", 1)[0] for line in source.splitlines())
        for word in ("rmtree", "os.remove", "shutil.move", "os.rename", "os.replace", "send2trash", "ktrash",
                     "gio trash", "pkexec", "sudo", "polkit", "apt-get", "flatpak uninstall", "--uninstall",
                     "--delete", "rm -"):
            self.assertNotIn(word, code, word)
        # The only unlink: its own short-lived launchers, older than 5 minutes.
        self.assertEqual(code.count("unlink("), 1)
        self.assertRegex(code, r'if name\.endswith\("\.desktop"\) and now - os\.lstat\(path\)\.st_mtime > 300:\s+'
                               r'os\.unlink\(path\)')

    def test_start_menu_entry(self):
        entry = {}
        with open(ENTRY, encoding="utf-8") as f:
            for line in f:
                if "=" in line and not line.startswith("#"):
                    key, _, value = line.rstrip("\n").partition("=")
                    entry[key] = value
        self.assertEqual(entry["Exec"], "/usr/lib/flint/make-room")
        self.assertEqual(entry["Name"], "Make room")
        self.assertEqual(entry["Type"], "Application")
        self.assertIn("Trash", entry["Keywords"])
        with open(PROGRAM, encoding="utf-8") as f:
            self.assertTrue(f.readline().startswith("#!/usr/bin/python3"))


@unittest.skipUnless(POSIX, "os.statvfs")
class List(Place):
    def test_list(self):
        write(os.path.join(self.downloads, "small.txt"), 100)
        env = dict(os.environ, FLINT_MAKE_ROOM_ROOT=self.tmp.name, FLINT_MAKE_ROOM_LIB=self.lib,
                   FLINT_MAKE_ROOM_SNAPSHOTS=self.snaps, PATH="/nonexistent")
        out = subprocess.run([sys.executable, PROGRAM, "--list"], capture_output=True, text=True, env=env,
                             timeout=60, check=True).stdout
        facts = json.loads(out)
        for key in ("free", "total", "need", "why", "reserve", "update", "backups_hold", "undo_copies",
                    "downloads", "trash", "apps"):
            self.assertIn(key, facts)
        self.assertEqual(facts["downloads"]["folder"], self.downloads)
        self.assertEqual(facts["downloads"]["files"], [])
        self.assertEqual(facts["apps"], {"apps": []})
        bad = subprocess.run([sys.executable, PROGRAM, "--now"], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(bad.returncode, 2)


# --- The window -----------------------------------------------------------------------------------

try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QCoreApplication, QEventLoop
    from PySide6.QtWidgets import QApplication, QLabel, QProgressBar, QPushButton, QScrollArea
    QT = True
except ImportError:
    QT = False


@unittest.skipUnless(QT and POSIX, "PySide6 isn't here")
class Window(Place):
    APPS = [{"kind": "maker", "name": "Signal", "size": 420 * 10**6, "there": "/",
             "argv": ["/usr/lib/flint/remove-app", "signal-desktop.desktop"]},
            {"kind": "flatpak", "name": "GIMP", "size": 1200 * 10**6, "there": "/",
             "argv": ["plasma-discover", "--backends", "packagekit-backend,flatpak-backend",
                      "--application", "appstream://org.gimp.GIMP"]}]

    def setUp(self):
        super().setUp()
        self.app = QApplication.instance() or QApplication([])
        self.free = [int(2.2 * GiB)]
        self.patches2 = [mock.patch.object(mr, "space", lambda: (self.free[0], 32 * 10**9)),
                         mock.patch.object(mr, "removable_apps", lambda budget=None: list(self.APPS)),
                         mock.patch.object(mr, "BIG", 1000)]
        for p in self.patches2:
            p.start()
        self.classes = mr.ui()
        self.opened = []

    def tearDown(self):
        for p in reversed(self.patches2):
            p.stop()
        super().tearDown()

    def make(self):
        w = self.classes["Window"]()
        w.start = lambda argv: self.opened.append(list(argv)) or True
        w.open_url = lambda url: self.opened.append(url)
        self.addCleanup(lambda: (w.close(), w.looking and w.looking.wait(10000), w.deleteLater()))
        return w

    def settle(self, w):
        until = time.monotonic() + 20
        while time.monotonic() < until:
            QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
            if not (w.looking and w.looking.isRunning()) and not w.pending:
                QCoreApplication.processEvents()
                return
        self.fail("it kept looking")

    @staticmethod
    def texts(widget):
        return [label.text() for label in widget.findChildren(QLabel) if label.isVisibleTo(widget)]

    def button(self, w, name):
        found = [b for b in w.findChildren(QPushButton) if b.accessibleName() == name or b.text() == name]
        self.assertTrue(found, name)
        return found[0]

    def test_window_is_there_before_anything_is_looked_at(self):
        go = threading.Event()
        real = mr.look

        def slow(section, stop=None):
            go.wait(20)
            return real(section, stop)

        with mock.patch.object(mr, "look", slow):
            began = time.monotonic()
            w = self.make()
            w.show()
            QCoreApplication.processEvents()
            self.assertLess(time.monotonic() - began, 5)
            self.assertIn(mr.LOOKING, self.texts(w.downloads))
            self.assertIn(mr.FREE_HEAD % "2.4 GB", self.texts(w))
            self.assertFalse(w.again.isEnabled())
            go.set()
            self.settle(w)
        self.assertTrue(w.again.isEnabled())

    def test_what_it_shows_and_opens(self):
        film = write(os.path.join(self.downloads, "Holiday film.mp4"), 9000)
        write(os.path.join(self.downloads, "setup.iso"), 5000)
        trash = os.path.join(self.home, ".local", "share", "Trash", "files")
        write(os.path.join(trash, "old.odt"), 3000)
        write(os.path.join(self.lib, "updates", "notices", "U-5.json"),
              data=b'{"id": "U-5", "created": "2026-12-03T10:15:00Z", "args": {"n": 2.3}}')
        write(os.path.join(self.lib, "backup-status.json"), data=b'{"spares": [{"uuid": "x"}]}')
        write(os.path.join(self.snaps, "flint-space-reserve"), data=b"")
        w = self.make()
        w.show()
        self.settle(w)
        everything = " ".join(self.texts(w))
        self.assertIn(mr.NEED % "0.9 GB", everything)              # 3 GiB - 2.2 GiB = 0.86 GB
        self.assertIn("When Flint last tried (3 December 2026), it needed about 2.3 GB more.", everything)
        self.assertIn(mr.RESERVE_KEPT, everything)
        self.assertIn(mr.HELD, everything)
        self.assertNotIn("Undo the last update", everything)        # (there is no copy)
        self.assertIn(mr.TRASH_FULL % (mr.human(mr.trash()["size"]), "1 item"), everything)
        self.assertIn(mr.NOTHING_DELETED, everything)
        # The downloads, the largest first, and "Show in Files" shows that very file.
        rows = [t for t in w.downloads.things]
        self.assertEqual([r["name"] for r in rows], ["Holiday film.mp4", "setup.iso"])
        self.button(w, mr.SHOW_NAME % "Holiday film.mp4").click()
        self.assertTrue(self.opened[-1] == ["dolphin", "--select", film]
                        or self.opened[-1] == "file://" + self.downloads, self.opened)
        # Each app's own way to remove it.
        self.button(w, mr.REMOVE_NAME % "Signal").click()
        self.assertEqual(self.opened[-1], ["/usr/lib/flint/remove-app", "signal-desktop.desktop"])
        self.button(w, mr.IN_STORE_NAME % "GIMP").click()
        self.assertEqual(self.opened[-1][-1], "appstream://org.gimp.GIMP")
        self.button(w, "Show the list of installed apps in the App Store").click()
        self.assertEqual(self.opened[-1][-2:], ["--mode", "installed"])
        self.button(w, mr.TRASH_OPEN).click()
        self.assertIn(self.opened[-1], (["dolphin", "trash:/"], "trash:/"))
        # Nothing was deleted.
        self.assertTrue(os.path.exists(film) and os.path.exists(os.path.join(trash, "old.odt")))

    def test_check_again_says_what_was_really_freed(self):
        write(os.path.join(self.home, ".local", "share", "Trash", "files", "old.odt"), 3000)
        write(os.path.join(self.lib, "backup-status.json"), data=b'{"spares": [{"uuid": "x"}]}')
        w = self.make()
        w.show()
        self.settle(w)
        self.assertFalse(w.freed.isVisibleTo(w))
        w.check_again()
        self.settle(w)
        said = w.freed.text()
        for words in (mr.FREED_NONE, mr.FREED_TRASH, mr.FREED_HELD, mr.FREED_SLOW):
            self.assertIn(words, said)
        self.free[0] += 2 * 10**9
        w.check_again()
        self.settle(w)
        self.assertEqual(w.freed.text(), mr.FREED % "2.0 GB")
        self.assertIn(mr.ENOUGH, self.texts(w))
        # Another program took space.
        self.free[0] -= 3 * 10**9
        w.measure()
        self.assertEqual(w.freed.text(), mr.FREED_LESS % "1.0 GB")

    def test_emergency_space_coming_back_counts_as_freed(self):
        write(os.path.join(self.lib, "health", "reserve-released"), data=b"x")
        self.free[0] = int(3.5 * GiB)
        w = self.make()
        w.show()
        self.settle(w)
        self.assertIn(mr.NEED_RESERVE % "0.6 GB", self.texts(w))
        self.assertIn(mr.RESERVE_USED, " ".join(self.texts(w)))
        # 1.2 GB deleted; stick-check then sets 1 GiB aside again.
        self.free[0] += int(1.2e9) - GiB
        write(os.path.join(self.snaps, "flint-space-reserve"), data=b"")
        w.check_again()
        self.settle(w)
        self.assertEqual(w.freed.text(), mr.FREED % "1.2 GB" + " " + mr.FREED_RESERVE_BACK)
        self.assertIn(mr.RESERVE_KEPT, " ".join(self.texts(w)))

    def test_coming_back_drops_what_is_gone(self):
        film = write(os.path.join(self.downloads, "film.mp4"), 9000)
        w = self.make()
        w.show()
        self.settle(w)
        self.assertEqual(len(w.downloads.things), 1)
        os.unlink(film)                         # the person deleted it in Files
        self.free[0] += 600 * 10**6            # (and other things, emptying the Trash)
        w.came_back()
        self.settle(w)
        self.assertEqual(w.downloads.things, [])
        self.assertIn(mr.DOWNLOADS_NONE, self.texts(w.downloads))
        self.assertEqual(w.freed.text(), mr.FREED % "600 MB")

    def test_urgent(self):
        self.free[0] = 300 * 10**6
        w = self.make()
        self.assertIn(mr.NEED_URGENT % mr.about(3 * GiB - 300 * 10**6), self.texts(w))

    def test_narrow_window_and_screen_reader(self):
        write(os.path.join(self.downloads, "x" * 180 + ".iso"), 9000)
        w = self.make()
        w.show()
        self.settle(w)
        self.assertLessEqual(w.minimumSizeHint().width(), 420)
        w.resize(400, 600)
        QCoreApplication.processEvents()
        scroll = w.findChild(QScrollArea)
        self.assertFalse(scroll.horizontalScrollBar().isVisible())
        self.assertLessEqual(scroll.widget().width(), 400)
        self.assertFalse(w.downloads.picture.isVisible())          # (the words need the room)
        w.resize(900, 600)
        QCoreApplication.processEvents()
        self.assertTrue(w.downloads.picture.isVisible())
        for b in w.findChildren(QPushButton):
            self.assertTrue(b.text() or b.accessibleName())
            if b.text() in (mr.SHOW, mr.REMOVE, mr.IN_STORE):
                self.assertNotEqual(b.accessibleName(), b.text())       # which file or app it's about
        self.assertTrue(w.findChild(QProgressBar).accessibleName())
        self.assertTrue(w.findChild(QProgressBar).accessibleDescription().endswith("of 32.0 GB used"))
        # Keyboard: Close is the default, Escape closes, F5 checks again.
        self.assertTrue(self.button(w, mr.CLOSE).isDefault())


if __name__ == "__main__":
    unittest.main(verbosity=2)
