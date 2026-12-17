#!/usr/bin/env python3
"""Get a file back (flint_restore.py): finding a file in the backups a spare
keeps, and putting a copy of it in Home. Needs Linux (folder handles, O_NOFOLLOW)
but no stick and no root:

    python3 tools/test/test_file_restore.py

The backups are scratch folders laid out as flint_rescue.OpenFiles shows them
(other-stick/ACCOUNT and other-stick-DATE-N/ACCOUNT); Home is another. Links that
lead out of them, a folder the person can't open, a FIFO and a full disk are
in it on purpose. If PySide6 is there, the window is tried too, offscreen."""
import errno
import importlib.util
import os
import shutil
import stat
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "..", "..", "packages", "flint-backup", "root", "usr", "lib", "flint", "flint_restore.py")
POSIX = os.name == "posix" and hasattr(os, "O_NOFOLLOW")


def load():
    spec = importlib.util.spec_from_file_location("flint_restore", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fr = load() if POSIX else None
NEWEST, OLDER, OLDEST = "2026-12-15T12:00:00Z", "2026-12-14T12:00:00Z", "2026-12-10T12:00:00Z"
T1, T2 = 1_765_000_000_000_000_000, 1_765_500_000_000_000_000      # two save times (ns)


def write(path, data, mtime_ns=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    if mtime_ns:
        os.utime(path, ns=(mtime_ns, mtime_ns))


def listing(folder):
    return sorted(os.listdir(folder))


@unittest.skipUnless(POSIX, "needs Linux")
class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="flint-restore-")
        self.run_dir = os.path.join(self.tmp, "run")
        self.new = os.path.join(self.run_dir, "other-stick", "robin")
        self.mid = os.path.join(self.run_dir, "other-stick-2026-12-14-4", "robin")
        self.old = os.path.join(self.run_dir, "other-stick-2026-12-10-3", "robin")
        self.home = os.path.join(self.tmp, "home", "robin")
        self.outside = os.path.join(self.tmp, "outside")
        for d in (self.new, self.mid, self.old, self.home, self.outside):
            os.makedirs(d)
        # The essay: changed in Home since; the newest and the one before have v2, the oldest v1.
        write(os.path.join(self.new, "Documents", "Essay final.odt"), b"version two", T2)
        write(os.path.join(self.mid, "Documents", "Essay final.odt"), b"version two", T2)
        write(os.path.join(self.old, "Documents", "Essay final.odt"), b"version one", T1)
        write(os.path.join(self.home, "Documents", "Essay final.odt"), b"version three, today")
        # Deleted from Home since; only in the oldest backup, in a folder that is gone too.
        write(os.path.join(self.old, "School", "Résumé.txt"), b"Hello\nworld\n", T1)
        # The same in Home as in the newest backup.
        write(os.path.join(self.new, "notes essay.txt"), b"same", T2)
        write(os.path.join(self.home, "notes essay.txt"), b"same", T2)
        # Hidden, linked, outside, unreadable, odd: none of it is listed.
        write(os.path.join(self.new, ".cache", "essay-cache.odt"), b"hidden")
        write(os.path.join(self.outside, "essay-outside.odt"), b"SECRET outside")
        os.symlink(os.path.join(self.outside, "essay-outside.odt"), os.path.join(self.new, "Documents", "essay-link.odt"))
        os.symlink(self.outside, os.path.join(self.new, "Linked"))
        write(os.path.join(self.new, "Locked", "essay-locked.odt"), b"locked")
        os.chmod(os.path.join(self.new, "Locked"), 0)
        os.mkfifo(os.path.join(self.new, "essay-pipe"))
        self.result = {"folder": self.new, "earlier": [
            {"made": OLDEST, "folder": self.old}, {"made": OLDER, "folder": self.mid},
            {"made": OLDER, "folder": "/etc"}, {"made": "junk", "folder": self.outside}]}
        self.sources = fr.sources_from_open(self.result, NEWEST, tops=[self.run_dir], user="robin")

    def tearDown(self):
        for root, dirs, _files in os.walk(self.tmp):
            for d in dirs:
                p = os.path.join(root, d)
                if not os.path.islink(p):
                    os.chmod(p, 0o700)
        shutil.rmtree(self.tmp)

    def find(self, query, **kw):
        return {f.rel: f for f in fr.search(self.sources, query, self.home, **kw).found}


class Sources(Fixture):
    def test_only_open_files_folders_newest_first(self):
        self.assertEqual([s.root for s in self.sources], [self.new, self.mid, self.old])
        self.assertEqual([s.made for s in self.sources], [NEWEST, OLDER, OLDEST])
        self.assertTrue(self.sources[0].newest)
        self.assertTrue(self.sources[0].label.startswith("Newest backup ("))
        self.assertRegex(self.sources[2].label, r"^Backup of \w+day 10 December")

    def test_account_folder_of_a_stick_with_several(self):
        top = os.path.dirname(self.new)
        os.makedirs(os.path.join(top, "sam"))
        got = fr.sources_from_open({"folder": top}, tops=[self.run_dir], user="robin")
        self.assertEqual([s.root for s in got], [self.new])
        self.assertEqual(got[0].made, "")
        self.assertEqual(got[0].label, "Newest backup")

    def test_a_link_out_of_the_folders_is_refused(self):
        os.symlink(self.outside, os.path.join(self.run_dir, "other-stick-2026-12-01-1"))
        got = fr.sources_from_open({"folder": os.path.join(self.run_dir, "other-stick-2026-12-01-1")},
                                   tops=[self.run_dir], user="robin")
        self.assertEqual(got, [])

    def test_the_real_folders(self):
        ok = fr.ROOTS.fullmatch
        self.assertTrue(ok("/run/flint/other-stick"))
        self.assertTrue(ok("/run/flint/other-stick/robin"))
        self.assertTrue(ok("/run/flint/other-stick-2026-12-14-3/robin"))
        for bad in ("/run/flint/other-stickx", "/run/flint/other-stick/robin/Documents", "/home/robin",
                    "/run/flint/other-stick-a/b/c", "/run/flint"):
            self.assertFalse(ok(bad), bad)
        self.assertIsNone(fr.allowed_root("/etc"))
        self.assertEqual(fr.sources_from_open({"folder": "/etc", "earlier": [{"folder": "/"}]}), [])


class Search(Fixture):
    def test_different_drafts_with_same_size_and_time(self):
        write(os.path.join(self.mid, "Documents", "Essay final.odt"), b"other draft", T2)
        versions = self.find("essay")["Documents/Essay final.odt"].versions
        self.assertEqual([fr.read_head(v) for v in versions], [b"version two", b"other draft", b"version one"])

    def test_finds_versions_across_dates(self):
        found = self.find("ESSAY")
        self.assertEqual(sorted(found), ["Documents/Essay final.odt", "notes essay.txt"])
        essay = found["Documents/Essay final.odt"]
        self.assertEqual(len(essay.versions), 2)            # v2 (twice) and v1
        v2, v1 = essay.versions
        self.assertEqual([s.root for s in v2.sources], [self.new, self.mid])
        self.assertEqual([s.root for s in v1.sources], [self.old])
        self.assertEqual((essay.state(v2), essay.state(v1)), ("changed", "changed"))
        self.assertEqual(essay.summary(), "Changed since the backup")
        notes = found["notes essay.txt"]
        self.assertEqual(notes.state(notes.versions[0]), "same")

    def test_every_word_no_case_no_accents(self):
        found = self.find("resume")
        self.assertEqual(list(found), ["School/Résumé.txt"])
        gone = found["School/Résumé.txt"]
        self.assertEqual((gone.now_kind, gone.state(gone.versions[0])), ("missing", "gone"))
        self.assertEqual(list(self.find("final essay")), ["Documents/Essay final.odt"])
        self.assertEqual(self.find("essay résumé"), {})

    def test_gone_files_come_first(self):
        write(os.path.join(self.old, "a essay gone.txt"), b"x", T1)
        report = fr.search(self.sources, "essay", self.home)
        self.assertEqual(report.found[0].rel, "a essay gone.txt")

    def test_no_links_no_hidden_no_fifo_and_locked_folders_counted(self):
        report = fr.search(self.sources, "essay", self.home)
        names = {f.rel for f in report.found}
        for bad in ("Documents/essay-link.odt", "Linked/essay-outside.odt", ".cache/essay-cache.odt", "essay-pipe",
                    "Locked/essay-locked.odt"):
            self.assertNotIn(bad, names)
        if os.geteuid() != 0:
            self.assertEqual(report.unreadable, 1)
        self.assertIn(".cache/essay-cache.odt", {f.rel for f in fr.search(self.sources, "essay", self.home,
                                                                          hidden=True).found})

    def test_something_else_in_home_now(self):
        os.makedirs(os.path.join(self.home, "School", "Résumé.txt"))
        f = self.find("resume")["School/Résumé.txt"]
        self.assertEqual((f.now_kind, f.state(f.versions[0])), ("other", "gone"))

    def test_partial_results_and_limit(self):
        for n in range(8):
            write(os.path.join(self.mid, "many", f"essay {n}.txt"), b"x", T1)
        seen = []
        report = fr.search(self.sources, "essay", self.home, partial=seen.append, limit=5)
        self.assertTrue(report.more)
        self.assertEqual(len(report.found), 5)
        self.assertEqual([r.done for r in seen], [1, 2, 3])
        self.assertIsNot(seen[-1], report)

    def test_cancel(self):
        stop = threading.Event()
        stop.set()
        with self.assertRaises(fr.Cancelled):
            fr.search(self.sources, "essay", self.home, cancel=stop)

    def test_empty_query(self):
        self.assertEqual(fr.search(self.sources, "   ", self.home).found, [])


class Restore(Fixture):
    def version(self, query, rel, n=0):
        return self.find(query)[rel].versions[n]

    def assert_no_leftovers(self, folder):
        self.assertEqual([n for n in os.listdir(folder) if n.endswith(".flint-restore")], [])

    def test_a_copy_next_to_the_file_never_replacing_it(self):
        v1 = self.version("essay", "Documents/Essay final.odt", 1)
        docs = os.path.join(self.home, "Documents")
        got = fr.restore_copy(v1, self.home)
        self.assertEqual(got.name, "Essay final (backup 10 December 2026).odt")
        self.assertEqual((got.folder, got.elsewhere), (docs, False))
        with open(got.path, "rb") as f:
            self.assertEqual(f.read(), b"version one")
        self.assertEqual(os.stat(got.path).st_mtime_ns, T1)
        with open(os.path.join(docs, "Essay final.odt"), "rb") as f:
            self.assertEqual(f.read(), b"version three, today")
        again = fr.restore_copy(v1, self.home)
        self.assertEqual(again.name, "Essay final (backup 10 December 2026 2).odt")
        self.assertEqual(listing(docs), ["Essay final (backup 10 December 2026 2).odt",
                                         "Essay final (backup 10 December 2026).odt", "Essay final.odt"])

    def test_a_link_with_the_name_isnt_followed_or_replaced(self):
        v2 = self.version("essay", "Documents/Essay final.odt")
        docs = os.path.join(self.home, "Documents")
        trap = os.path.join(self.outside, "trap")
        write(trap, b"keep me")
        os.symlink(trap, os.path.join(docs, "Essay final (backup 15 December 2026).odt"))
        got = fr.restore_copy(v2, self.home)
        self.assertEqual(got.name, "Essay final (backup 15 December 2026 2).odt")
        with open(trap, "rb") as f:
            self.assertEqual(f.read(), b"keep me")
        self.assert_no_leftovers(docs)

    def test_a_deleted_folder_is_made_again(self):
        gone = self.version("resume", "School/Résumé.txt")
        got = fr.restore_copy(gone, self.home)
        self.assertEqual(got.path, os.path.join(self.home, "School", "Résumé (backup 10 December 2026).txt"))
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.home, "School")).st_mode), 0o700)

    def test_a_linked_folder_in_home_isnt_used(self):
        os.symlink(self.outside, os.path.join(self.home, "School"))
        got = fr.restore_copy(self.version("resume", "School/Résumé.txt"), self.home)
        self.assertTrue(got.elsewhere)
        self.assertEqual(got.folder, os.path.join(self.home, "Restored files"))
        self.assertEqual(listing(self.outside), ["essay-outside.odt"])

    def test_nothing_behind_a_link_in_the_backup_is_opened(self):
        src = self.sources[0]
        for rel in ("Linked/essay-outside.odt", "Documents/essay-link.odt", "../outside/essay-outside.odt",
                    "/etc/passwd", "Documents/./Essay final.odt", "essay-pipe"):
            v = fr.Version(rel, 1, T1, 0o644, [src])
            with self.assertRaises(fr.RestoreError, msg=rel):
                fr.restore_copy(v, self.home)
        self.assertEqual(listing(self.home), ["Documents", "notes essay.txt"])

    def test_a_file_that_became_a_link_after_the_search(self):
        v2 = self.version("essay", "Documents/Essay final.odt")
        path = os.path.join(self.new, "Documents", "Essay final.odt")
        os.unlink(path)
        os.symlink(os.path.join(self.outside, "essay-outside.odt"), path)
        with self.assertRaises(fr.RestoreError):
            fr.read_head(v2)
        with self.assertRaises(fr.RestoreError):
            fr.restore_copy(v2, self.home)

    def test_cancelled_leaves_nothing(self):
        v1 = self.version("essay", "Documents/Essay final.odt", 1)
        stop = threading.Event()
        stop.set()
        with self.assertRaises(fr.Cancelled):
            fr.restore_copy(v1, self.home, cancel=stop)
        self.assertEqual(listing(os.path.join(self.home, "Documents")), ["Essay final.odt"])

    def test_no_room(self):
        v1 = self.version("essay", "Documents/Essay final.odt", 1)
        tiny = os.statvfs_result((4096, 4096, 100, 1, 1, 100, 1, 1, 0, 255))
        with mock.patch.object(fr.os, "fstatvfs", return_value=tiny), self.assertRaises(fr.RestoreError) as e:
            fr.restore_copy(v1, self.home)
        self.assertIn("enough room", str(e.exception))
        real_write = os.write

        def full(fd, data):
            if os.path.basename(os.readlink(f"/proc/self/fd/{fd}")).endswith(".flint-restore"):
                raise OSError(errno.ENOSPC, "No space left on device")
            return real_write(fd, data)
        with mock.patch.object(fr.os, "write", side_effect=full), self.assertRaises(fr.RestoreError) as e:
            fr.restore_copy(v1, self.home)
        self.assertIn("enough room", str(e.exception))
        self.assertEqual(listing(os.path.join(self.home, "Documents")), ["Essay final.odt"])

    def test_without_hard_links(self):
        v1 = self.version("essay", "Documents/Essay final.odt", 1)
        docs = os.path.join(self.home, "Documents")
        write(os.path.join(docs, "Essay final (backup 10 December 2026).odt"), b"mine")
        with mock.patch.object(fr.os, "link", side_effect=OSError(errno.EPERM, "Operation not permitted")):
            got = fr.restore_copy(v1, self.home)
        self.assertEqual(got.name, "Essay final (backup 10 December 2026 2).odt")
        with open(os.path.join(docs, "Essay final (backup 10 December 2026).odt"), "rb") as f:
            self.assertEqual(f.read(), b"mine")
        with open(got.path, "rb") as f:
            self.assertEqual(f.read(), b"version one")
        self.assert_no_leftovers(docs)

    def test_failed_move_without_hard_links_leaves_no_placeholder(self):
        v1 = self.version("essay", "Documents/Essay final.odt", 1)
        docs = os.path.join(self.home, "Documents")
        with mock.patch.object(fr.os, "link", side_effect=OSError(errno.EPERM, "No hard links")), \
                mock.patch.object(fr, "_move_new", side_effect=OSError(errno.EIO, "Write failed")), \
                self.assertRaises(fr.RestoreError):
            fr.restore_copy(v1, self.home)
        self.assertEqual(listing(docs), ["Essay final.odt"])

    def test_progress_and_a_big_file(self):
        write(os.path.join(self.new, "big essay.bin"), os.urandom(3 * fr.CHUNK + 5), T2)
        v = self.version("big essay", "big essay.bin")
        steps = []
        with mock.patch.object(fr.time, "monotonic", side_effect=lambda: time.perf_counter() * 1000):
            got = fr.restore_copy(v, self.home, progress=lambda done, whole: steps.append((done, whole)))
        self.assertTrue(steps and steps[-1][1] == 3 * fr.CHUNK + 5)
        with open(got.path, "rb") as a, open(os.path.join(self.new, "big essay.bin"), "rb") as b:
            self.assertEqual(a.read(), b.read())


class Preview(Fixture):
    def test_read_head_is_limited(self):
        v = self.find("resume")["School/Résumé.txt"].versions[0]
        self.assertEqual(fr.read_head(v, 5), b"Hello")
        self.assertEqual(fr.read_head(v), b"Hello\nworld\n")
        self.assertEqual(fr.path_of(v), os.path.join(self.old, "School", "Résumé.txt"))

    def test_fifo_doesnt_hang(self):
        v = fr.Version("essay-pipe", 0, T1, 0o644, [self.sources[0]])
        with self.assertRaises(fr.RestoreError):
            fr.read_head(v)


@unittest.skipUnless(POSIX, "needs Linux")
class Words(unittest.TestCase):
    def test_copy_names(self):
        self.assertEqual(fr.copy_name("photos.tar.gz", OLDER), "photos (backup 14 December 2026).tar.gz")
        self.assertEqual(fr.copy_name(".bashrc", OLDER), ".bashrc (backup 14 December 2026)")
        self.assertEqual(fr.copy_name("notes", "", 3), "notes (from a backup 3)")
        long = "é" * 200 + ".odt"
        name = fr.copy_name(long, OLDER, 12)
        self.assertLessEqual(len(name.encode()), 255)
        self.assertTrue(name.endswith(" (backup 14 December 2026 12).odt"))
        name.encode("utf-8")                                    # (no half letter left)
        odd = os.fsdecode(b"caf\xe9.txt")
        self.assertEqual(os.fsencode(fr.copy_name(odd, OLDER)), b"caf\xe9 (backup 14 December 2026).txt")
        self.assertEqual(fr.shown(odd), "caf�.txt")

    def test_sizes_and_places(self):
        self.assertEqual([fr.size(n) for n in (0, 10, 1500, 12_500_000, 3_200_000_000)],
                         ["empty", "1 KB", "1.5 KB", "12 MB", "3.2 GB"])
        self.assertEqual(fr.where("a.txt"), "In Home")
        self.assertEqual(fr.where("Documents/School/a.txt"), "In Documents/School")


@unittest.skipUnless(POSIX and importlib.util.find_spec("PySide6"), "needs PySide6")
class Window(Fixture):
    def test_search_and_restore_offscreen(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])

        def wait_for(test, seconds=10):
            end = time.monotonic() + seconds
            while not test() and time.monotonic() < end:
                app.processEvents()
                time.sleep(0.01)
            self.assertTrue(test())
        dialog = fr.RestoreDialog(self.sources, self.home)
        dialog.show()
        dialog.query.setText("essay final")
        dialog.search()
        wait_for(lambda: dialog.searching is None or not dialog.searching.isRunning())
        wait_for(lambda: dialog.results.count() == 1)
        dialog.results.setCurrentRow(0)
        self.assertEqual(dialog.versions.count(), 2)
        dialog.versions.setCurrentRow(1)
        wait_for(lambda: dialog.preview.currentWidget() is dialog.preview_text)
        self.assertEqual(dialog.preview_text.toPlainText(), "version one")
        dialog.restore()
        wait_for(lambda: dialog.restored is not None)
        self.assertTrue(os.path.exists(os.path.join(self.home, "Documents", "Essay final (backup 10 December 2026).odt")))
        dialog.close()
        wait_for(lambda: not fr._RUNNING)


if __name__ == "__main__":
    unittest.main(verbosity=2)
