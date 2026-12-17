#!/usr/bin/env python3
"""Format drive (packages/flint-desktop/.../format-drive) must make it plain which
drive is erased, and must never erase one before it knows the name will be taken
(first-use review, findings 1 and 4). On the build PC, with udisks, the windows
(kdialog) and the kernel's drive numbers made up: no VM, no drive is touched.

  - two 32 GB USB drives named "BACKUP" but of different makes: the list and the
    warning name the make and model, and nothing is chosen for the owner;
  - two drives that would be described alike (same make, size and names): nothing
    is erased, from the list, from the tray, and when the second is plugged in
    while the questions are open; the owner is asked to unplug one;
  - started in the tray from the second part of a drive: the questions and the
    warning name both parts and say that all of the drive goes;
  - an exFAT name that udisks would refuse ("Photos📷2026": 12 UTF-16 units) keeps
    the name box open with a shorter suggestion, and nothing is erased; also not
    by --format-now or by UDisks.format itself; "Photo📷2026" is formatted;
  - the checks that the chosen drive is still there still stop a swap.

    python3 tools/test/test_format_drive.py
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
import sys
import types
import unittest
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TOOL = os.path.join(ROOT, "packages/flint-desktop/root/usr/lib/flint/format-drive")
UD = "org.freedesktop.UDisks2"


# --- dbus, made up (the tool only needs these names) ------------------------------
class DBusException(Exception):
    def get_dbus_message(self):
        return str(self)

    def get_dbus_name(self):
        return "org.freedesktop.UDisks2.Error.Failed"


def no_bus(*_a, **_k):
    raise DBusException("no bus in this test")


fake_dbus = types.ModuleType("dbus")
fake_dbus.Array = type("Array", (list,), {})
fake_dbus.Dictionary = lambda d=None, signature=None: dict(d or {})
fake_dbus.UInt64 = int
fake_dbus.Byte = int
fake_dbus.DBusException = DBusException
fake_dbus.SystemBus = fake_dbus.SessionBus = no_bus
fake_dbus.Interface = no_bus


def load():
    loader = importlib.machinery.SourceFileLoader("format_drive", TOOL)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("format_drive", loader))
    with mock.patch.dict(sys.modules, {"dbus": fake_dbus}):
        loader.exec_module(module)
    return module


fd = load()


def raw(s):
    return fake_dbus.Array(list(s.encode()) + [0])


class Machine:
    """What udisks and the kernel know: drives with their parts."""

    def __init__(self):
        self.objects, self.seq = {}, {}
        self.next_seq = 40

    def drive(self, name, vendor, model, serial, size=32_000_000_000, parts=(), bus="usb"):
        """parts: names of its partitions ("" for none)."""
        drive = f"/org/freedesktop/UDisks2/drives/{name}"
        disk = f"/org/freedesktop/UDisks2/block_devices/{name}"
        self.next_seq += 1
        self.seq[name] = str(self.next_seq)
        self.objects[drive] = {UD + ".Drive": {
            "Optical": False, "MediaCompatibility": [], "ConnectionBus": bus, "Removable": True,
            "MediaRemovable": True, "Size": size, "Vendor": vendor, "Model": model,
            "Serial": serial, "WWN": ""}}
        self.objects[disk] = {
            UD + ".Block": self.block(f"/dev/{name}", drive, size, "", "",
                                      [f"/dev/disk/by-diskseq/{self.next_seq}"]),
            UD + ".PartitionTable": {"Type": "dos"}}
        for n, label in enumerate(parts, 1):
            self.objects[f"{disk}{n}"] = {
                UD + ".Block": self.block(f"/dev/{name}{n}", drive, size // len(parts), label, "filesystem", []),
                UD + ".Partition": {"Number": n, "IsContainer": False},
                UD + ".Filesystem": {"MountPoints": []}}
        return disk

    @staticmethod
    def block(dev, drive, size, label, usage, links):
        return {"Device": raw(dev), "Drive": drive, "Size": size, "IdLabel": label, "IdUsage": usage,
                "Symlinks": [raw(x) for x in links], "HintIgnore": False, "HintSystem": False,
                "CryptoBackingDevice": "/"}

    def sysfs(self, kname, what):
        if kname not in self.seq:
            return ""
        if what == "diskseq":
            return self.seq[kname]
        if what == "size":
            return "62500000"
        return ""


class Calls:
    """Every udisks method the tool calls (any of them changes the drive)."""

    def __init__(self):
        self.made = []

    def iface(self, path, name):
        calls = self

        class Proxy:
            def __getattr__(self, method):
                def call(*args, **kwargs):
                    calls.made.append((method, path, args))
                    if method == "CreatePartitionAndFormat":
                        return path + "1"
                    return ""
                return call
        return Proxy()

    def names(self):
        return [m for m, _, _ in self.made]


class Windows:
    """kdialog: answers in order, by kind; records what each window said."""

    def __init__(self, machine, answers):
        self.machine, self.answers, self.shown = machine, answers, []

    def __call__(self, *args, drive=None):
        kind = args[0].lstrip("-")
        self.shown.append(args)
        if drive is not None and not drive.there():
            raise fd.Swapped
        answer = self.answers.get(kind)
        if callable(answer):
            return answer(args)
        if isinstance(answer, list):
            return answer.pop(0) if answer else (False, "")
        return answer if answer is not None else (True, "")

    def of(self, kind):
        return [a for a in self.shown if a[0] == "--" + kind]

    def text(self, kind):
        return "\n".join(a[1] for a in self.of(kind))


class Base(unittest.TestCase):
    def setUp(self):
        self.m = Machine()
        self.calls = Calls()
        m, calls = self.m, self.calls

        class FakeUDisks(fd.UDisks):
            def __init__(self):
                self.objects, self.quiet, self.bus = m.objects, False, None

            def refresh(self):
                self.objects = m.objects

            def iface(self, path, name):
                return calls.iface(path, name)

        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        for name, value in (("UDisks", FakeUDisks), ("sysfs", m.sysfs), ("slept", lambda: 0.0),
                            ("own_disks", lambda: set()), ("guard_class", lambda k: "removable")):
            stack.enter_context(mock.patch.object(fd, name, value))
        stack.enter_context(mock.patch.object(fd.os.path, "realpath", lambda p: p))
        stack.enter_context(mock.patch.object(fd.time, "sleep", lambda s: None))
        stack.enter_context(contextlib.redirect_stderr(io.StringIO()))

    def run_tool(self, argv, answers):
        win = Windows(self.m, answers)
        with mock.patch.object(fd, "kdialog", win):
            code = fd.main(argv)
        return code, win

    def erased(self):
        return [c for c in self.calls.names() if c in ("Format", "CreatePartitionAndFormat", "Unmount", "Lock")]


class Finding1(Base):
    def test_same_name_different_makes_are_told_apart(self):
        self.m.drive("sdb", "SanDisk", "Cruzer Blade", "S1", parts=["BACKUP"])
        self.m.drive("sdc", "Kingston", "DataTraveler", "K1", parts=["BACKUP"])
        code, win = self.run_tool([], {"radiolist": [(True, "1"), (True, "exfat")],
                                       "inputbox": [(True, "BACKUP")],
                                       "warningcontinuecancel": (False, "")})
        self.assertEqual(code, 0)
        picker = win.of("radiolist")[0]
        items = picker[2:]
        self.assertNotIn("on", items[2::3], "the list must not choose a drive for the owner")
        lines = items[1::3]
        self.assertEqual(len(set(lines)), 2, lines)
        self.assertTrue(any("SanDisk Cruzer Blade" in x and "“BACKUP”" in x and "32 GB" in x for x in lines), lines)
        self.assertTrue(any("Kingston DataTraveler" in x and "“BACKUP”" in x for x in lines), lines)
        warning = win.text("warningcontinuecancel")
        self.assertIn("Kingston DataTraveler, 32 GB USB drive", warning)
        self.assertIn("“BACKUP”", warning)
        self.assertNotIn("SanDisk", warning)
        self.assertEqual(self.erased(), [], "cancelled: nothing may be changed")

    def test_nothing_chosen_in_the_list_asks_again(self):
        self.m.drive("sdb", "SanDisk", "Cruzer Blade", "S1", parts=["A"])
        self.m.drive("sdc", "Kingston", "DataTraveler", "K1", parts=["B"])
        code, win = self.run_tool([], {"radiolist": [(True, ""), (False, "")]})
        self.assertEqual(code, 0)
        self.assertEqual(len(win.of("radiolist")), 2)
        self.assertEqual(self.erased(), [])

    def test_lookalikes_from_the_list_erase_nothing(self):
        self.m.drive("sdb", "SanDisk", "Cruzer Blade", "S1", parts=["BACKUP"])
        self.m.drive("sdc", "SanDisk", "Cruzer Blade", "S2", parts=["BACKUP"])
        for pick in ("0", "1"):
            with self.subTest(pick=pick):
                code, win = self.run_tool([], {"radiolist": [(True, pick), (True, "exfat")],
                                               "inputbox": [(True, "BACKUP")]})
                self.assertEqual(code, 1)
                self.assertIn("look the same", win.text("error"))
                self.assertIn("unplug the drive you don't want to format", win.text("error"))
                self.assertEqual(win.of("warningcontinuecancel"), [])
                self.assertEqual(self.erased(), [])

    def test_lookalikes_from_the_tray_erase_nothing(self):
        self.m.drive("sdb", "SanDisk", "Cruzer Blade", "S1", parts=["BACKUP"])
        self.m.drive("sdc", "SanDisk", "Cruzer Blade", "S2", parts=["BACKUP"])
        code, win = self.run_tool(["/dev/sdc1"], {"radiolist": [(True, "exfat")], "inputbox": [(True, "X")]})
        self.assertEqual(code, 1)
        self.assertIn("look the same", win.text("error"))
        self.assertEqual(win.of("warningcontinuecancel"), [])
        self.assertEqual(self.erased(), [])

    def test_unnamed_lookalikes_erase_nothing(self):
        self.m.drive("sdb", "", "", "S1", parts=[""])
        self.m.drive("sdc", "", "", "S2", parts=[""])
        code, win = self.run_tool(["/dev/sdb"], {})
        self.assertEqual(code, 1)
        self.assertIn("look the same", win.text("error"))
        self.assertEqual(self.erased(), [])

    def test_lookalike_plugged_in_while_asking_erases_nothing(self):
        self.m.drive("sdb", "SanDisk", "Cruzer Blade", "S1", parts=["BACKUP"])

        def name(args):
            self.m.drive("sdc", "SanDisk", "Cruzer Blade", "S2", parts=["BACKUP"])
            return True, "BACKUP"
        code, win = self.run_tool([], {"radiolist": [(True, "exfat")], "inputbox": name,
                                       "warningcontinuecancel": (True, "")})
        self.assertEqual(code, 1)
        self.assertIn("look the same", win.text("error"))
        self.assertEqual(win.of("warningcontinuecancel"), [])
        self.assertEqual(self.erased(), [])

    def test_tray_from_the_second_part_names_the_whole_drive(self):
        self.m.drive("sdb", "SanDisk", "Cruzer Blade", "S1", parts=["BACKUP", "PHOTOS"])
        code, win = self.run_tool(["/dev/sdb2"], {"radiolist": [(True, "exfat")], "inputbox": [(True, "NEW")],
                                                  "warningcontinuecancel": (True, "")})
        self.assertEqual(code, 0)
        first = win.of("radiolist")[0][1]
        self.assertIn("“BACKUP” and “PHOTOS”", first)
        warning = win.text("warningcontinuecancel")
        for words in ("whole drive", "“BACKUP” and “PHOTOS”", "SanDisk Cruzer Blade, 32 GB USB drive",
                      "all 2 parts on it, not only “PHOTOS”"):
            self.assertIn(words, warning)
        names = self.calls.names()
        self.assertIn("Format", names)
        self.assertEqual([a for m, _, a in self.calls.made if m == "CreatePartitionAndFormat"][0][6],
                         {"label": "NEW"})

    def test_parts_without_names_are_counted(self):
        self.m.drive("sdb", "SanDisk", "Cruzer Blade", "S1", parts=["BACKUP", "", ""])
        code, win = self.run_tool([], {"radiolist": [(True, "exfat")], "inputbox": [(True, "X")],
                                       "warningcontinuecancel": (False, "")})
        self.assertIn("“BACKUP” and 2 parts without a name", win.text("warningcontinuecancel"))
        self.assertIn("That is all 3 parts on it.", win.text("warningcontinuecancel"))

    def test_swapped_before_erasing_is_still_stopped(self):
        self.m.drive("sdb", "SanDisk", "Cruzer Blade", "S1", parts=["BACKUP"])

        def swap(args):
            self.m.seq["sdb"] = "99"         # unplugged and something else in its place
            return True, ""
        win = Windows(self.m, {"radiolist": [(True, "exfat")], "inputbox": [(True, "X")],
                               "warningcontinuecancel": swap})
        info = fd.UDisks().drives()[0]
        with mock.patch.object(fd, "kdialog", win):
            with self.assertRaises(fd.Swapped):
                fd.ask_and_format(fd.UDisks(), info)
        self.assertEqual(self.erased(), [])


class Finding4(Base):
    def test_rules(self):
        for fstype, label, ok in (("exfat", "Photo📷2026", True), ("exfat", "Photos📷2026", False),
                                  ("exfat", "Éléphants 1", True), ("exfat", "ABCDEFGHIJKL", False),
                                  ("exfat", "TAB\there", False), ("vfat", "MY DRIVE", True),
                                  ("vfat", "DRIVE:1", False), ("vfat", "ÉTÉ", False),
                                  ("vfat", "ABCDEFGHIJKL", False)):
            with self.subTest(fstype=fstype, label=label):
                self.assertEqual(fd.label_problem(fstype, label) == "", ok, fd.label_problem(fstype, label))
        self.assertEqual(fd.fit("Photos📷2026"), "Photos📷202")
        self.assertEqual(fd.fit("Photos📷"), "Photos📷")

    def test_emoji_name_keeps_the_box_open_and_erases_nothing(self):
        self.m.drive("sdb", "SanDisk", "Cruzer Blade", "S1", parts=["OLD"])
        code, win = self.run_tool([], {"radiolist": [(True, "exfat")],
                                       "inputbox": [(True, "Photos📷2026"), (False, "")]})
        self.assertEqual(code, 0)
        self.assertIn("two letters", win.text("sorry"))
        boxes = win.of("inputbox")
        self.assertEqual(len(boxes), 2, "the name box must open again")
        self.assertLessEqual(fd.utf16_units(boxes[1][2]), 11)
        self.assertEqual(win.of("warningcontinuecancel"), [])
        self.assertEqual(self.erased(), [])
        self.assertEqual(self.calls.made, [])

    def test_shorter_emoji_name_is_formatted(self):
        self.m.drive("sdb", "SanDisk", "Cruzer Blade", "S1", parts=["OLD"])
        code, win = self.run_tool([], {"radiolist": [(True, "exfat")],
                                       "inputbox": [(True, "Photos📷2026"), (True, "Photo📷2026")],
                                       "warningcontinuecancel": (True, "")})
        self.assertEqual(code, 0)
        made = [a for m, _, a in self.calls.made if m == "CreatePartitionAndFormat"]
        self.assertEqual(made[0][5], "exfat")
        self.assertEqual(made[0][6], {"label": "Photo📷2026"})

    def test_format_now_refuses_before_any_change(self):
        self.m.drive("sdb", "SanDisk", "Cruzer Blade", "S1", parts=["OLD"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code, _ = self.run_tool(["--format-now", "/dev/sdb", "exfat", "Photos📷2026"], {})
        self.assertEqual(code, 1)
        self.assertIn("nothing was changed", out.getvalue())
        self.assertEqual(self.calls.made, [])

    def test_format_itself_refuses_before_any_change(self):
        self.m.drive("sdb", "SanDisk", "Cruzer Blade", "S1", parts=["OLD"])
        ud = fd.UDisks()
        info = ud.drives()[0]
        with self.assertRaises(fd.BadLabel):
            ud.format(info, "exfat", "Photos📷2026")
        self.assertFalse(info["erased"])
        self.assertEqual(self.calls.made, [])


if __name__ == "__main__":
    unittest.main()
