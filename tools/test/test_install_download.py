#!/usr/bin/env python3
"""Installing a downloaded AppImage (packages/flint-desktop/.../install-download):
first-use review, findings 8 and 14. On the build PC under Linux (WSL is fine):
the AppImages are made up in a temporary folder, the Start menu and the apps'
folder are temporary too; nothing on this PC is changed.

Finding 8, a broken file must not look installed:
  - the review's 64-byte file with an AppImage's first bytes ("Exec format error"),
    a file that stops part way (its app image is shorter than it says), a file
    the kernel won't start although its parts look right, and one whose own
    program fails: each is refused as "damaged" ("Download it again"), no Start
    menu entry is made, and an app installed before stays as it was;
  - the install window says so before it asks (AppImage.whole);
  - an AppImage that works but has no picture and no Start menu entry of its own
    is installed, with the plain picture; one with both gets its own.
Finding 14, one entry per app:
  - "Tool" (one maker) in tool, "Tool" (another) in tool-2; the first is removed;
    an update of the second goes to tool-2 again, and only one entry for it stays;
  - an old entry with only the same name doesn't win over one with the same identity;
  - a third, different app still takes the first free place.

    python3 tools/test/test_install_download.py
"""
import contextlib
import importlib.machinery
import importlib.util
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TOOL = os.path.join(ROOT, "packages/flint-desktop/root/usr/lib/flint/install-download")
LINUX = sys.platform.startswith("linux") and os.path.exists("/bin/true") and os.path.exists("/bin/false")


def load():
    loader = importlib.machinery.SourceFileLoader("install_download", TOOL)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("install_download", loader))
    loader.exec_module(module)
    return module


inst = load()

# The review's file: the first 64 bytes of a 64-bit AppImage (ELF, "AI" 2, x86-64), nothing more.
BROKEN_64 = (b"\x7fELF\x02\x01\x01\x00AI\x02" + bytes(5) + b"\x02\x00\x3e\x00" + bytes(44))


def squashfs(used=4096):
    """The start of a squashfs image that says it is `used` bytes long, and those bytes."""
    block = bytearray(used)
    block[:4] = b"hsqs"
    struct.pack_into("<Q", block, 40, used)
    return bytes(block)


def appimage(path, runtime="/bin/true", image=None, cut=0):
    """A runtime program followed by an app image (as an AppImage is), optionally cut short."""
    with open(runtime, "rb") as f:
        data = f.read() + (image if image is not None else squashfs())
    with open(path, "wb") as f:
        f.write(data[:len(data) - cut] if cut else data)
    os.chmod(path, 0o755)
    return path


def unstartable(path):
    """Looks like an AppImage in every part, but the kernel won't run it: an ELF header
    without a program in it, one section, then an app image."""
    head = bytearray(BROKEN_64)
    struct.pack_into("<Q", head, 40, 64)            # sections at 64
    struct.pack_into("<HH", head, 58, 64, 1)         # one, 64 bytes long
    with open(path, "wb") as f:
        f.write(bytes(head) + bytes(64) + squashfs())
    os.chmod(path, 0o755)
    return path


def extracting(apps):
    """subprocess.run, with the AppImages in apps answering --appimage-extract the way
    their own program would. apps: {file size: {file name: content}}. Any other
    file (the damaged ones) is really started."""
    real = subprocess.run

    def run(args, **kwargs):
        if len(args) == 3 and args[1] == "--appimage-extract" and os.path.getsize(args[0]) in apps:
            files = apps[os.path.getsize(args[0])]
            root = os.path.join(kwargs["cwd"], "squashfs-root")
            for name, content in files.items():
                if args[2] == "*.desktop" and name.endswith(".desktop") or \
                        args[2] in ("*.svg", "*.png") and name.endswith(args[2][1:]):
                    os.makedirs(root, exist_ok=True)
                    with open(os.path.join(root, name), "wb") as f:
                        f.write(content)
            return subprocess.CompletedProcess(args, 0)
        return real(args, **kwargs)
    return run


def entry(name, icon="tool"):
    return f"[Desktop Entry]\nType=Application\nName={name}\nExec=tool %U\nIcon={icon}\n".encode()


@unittest.skipUnless(LINUX, "needs Linux (WSL is fine): the AppImages are started for real")
class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="flint-install-download-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.apps = os.path.join(self.tmp, "data/flint-apps")
        self.menu = os.path.join(self.tmp, "data/applications")
        self.downloads = os.path.join(self.tmp, "Downloads")
        os.makedirs(self.downloads)
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.object(inst, "APPS", self.apps))
        stack.enter_context(mock.patch.object(inst, "MENU", self.menu))
        real_which = shutil.which
        stack.enter_context(mock.patch.object(inst.shutil, "which",
                                              lambda n, *a, **k: None if n == "update-desktop-database"
                                              else real_which(n, *a, **k)))

    def file(self, name):
        return os.path.join(self.downloads, name)

    def install(self, path):
        app = inst.look(path)
        app.install()
        return app

    def launchers(self):
        return sorted(os.listdir(self.menu)) if os.path.isdir(self.menu) else []

    def launcher(self, slug):
        with open(os.path.join(self.menu, f"flint-app-{slug}.desktop"), encoding="utf-8") as f:
            main = f.read().split("\n[Desktop Action", 1)[0]     # (the entry, not its actions)
        return dict(line.split("=", 1) for line in main.splitlines() if "=" in line)

    def snapshot(self):
        found = {}
        for top in (self.apps, self.menu):
            for folder, _, files in os.walk(top):
                for name in files:
                    with open(os.path.join(folder, name), "rb") as f:
                        found[os.path.relpath(os.path.join(folder, name), self.tmp)] = f.read()
        return found


class Finding8(Base):
    def damaged_files(self):
        broken = self.file("Tool-2.0-x86_64.AppImage")
        with open(broken, "wb") as f:
            f.write(BROKEN_64)
        os.chmod(broken, 0o755)
        return {
            "the review's 64 bytes": broken,
            "cut short": appimage(self.file("Tool-2.1.AppImage"), cut=1000),
            "app image missing": appimage(self.file("Tool-2.2.AppImage"), image=b""),
            "the kernel won't start it": unstartable(self.file("Tool-2.3.AppImage")),
            "its own program fails": appimage(self.file("Tool-2.4.AppImage"), runtime="/bin/false",
                                             image=squashfs(5120)),   # (a size of its own)
        }

    def test_the_review_file_really_is_refused_by_the_kernel(self):
        path = self.damaged_files()["the review's 64 bytes"]
        with self.assertRaises(OSError):
            subprocess.run([path, "--appimage-extract", "*.desktop"], capture_output=True, check=False)

    def test_damaged_files_install_nothing(self):
        for why, path in self.damaged_files().items():
            with self.subTest(why=why):
                app = inst.look(path)           # (recognised as an AppImage by its first bytes)
                self.assertIsInstance(app, inst.AppImage)
                with self.assertRaises(inst.Bad) as caught:
                    app.install()
                self.assertEqual(str(caught.exception), "damaged")
                self.assertIn("Download it again", inst.ERRORS["damaged"])
                self.assertEqual(self.launchers(), [])
                self.assertEqual(os.listdir(self.apps), [], "nothing may be left in the apps' folder")

    def test_the_window_says_so_before_asking(self):
        damaged = self.damaged_files()
        for why in ("the review's 64 bytes", "cut short", "app image missing"):
            with self.subTest(why=why), self.assertRaises(inst.Bad):
                inst.AppImage.whole(damaged[why])
        inst.AppImage.whole(appimage(self.file("Good.AppImage")))

    def test_damaged_update_leaves_the_installed_app(self):
        good = appimage(self.file("Tool-1.0.AppImage"))
        files = {os.path.getsize(good): {"tool.desktop": entry("Tool"), "tool.svg": b"<svg/>"}}
        with mock.patch.object(inst.subprocess, "run", extracting(files)):
            self.install(good)
        before = self.snapshot()
        self.assertEqual(self.launchers(), ["flint-app-tool.desktop"])
        for why, path in self.damaged_files().items():
            with self.subTest(why=why):
                with mock.patch.object(inst.subprocess, "run", extracting(files)), self.assertRaises(inst.Bad):
                    self.install(path)
                self.assertEqual(self.snapshot(), before, "the app installed before must stay as it was")

    def test_working_app_without_pictures_is_installed(self):
        path = appimage(self.file("Plain-3.0-x86_64.AppImage"))     # its program finds nothing to extract
        app = self.install(path)
        self.assertEqual(self.launchers(), ["flint-app-plain.desktop"])
        menu = self.launcher("plain")
        self.assertEqual(menu["Icon"], "application-x-executable")
        self.assertEqual(menu["Name"], "Plain")
        self.assertTrue(os.access(app.target(), os.X_OK))
        with open(app.target(), "rb") as f, open(path, "rb") as g:
            self.assertEqual(f.read(), g.read())

    def test_working_app_with_its_own_entry_and_picture(self):
        path = appimage(self.file("Editor-1.0.AppImage"))
        files = {os.path.getsize(path): {"org.example.Editor.desktop": entry("Fine Editor", "editor"),
                                         "editor.svg": b"<svg/>"}}
        with mock.patch.object(inst.subprocess, "run", extracting(files)):
            self.install(path)
        menu = self.launcher("editor")
        self.assertEqual(menu["Name"], "Fine Editor")
        self.assertEqual(menu["X-Flint-App-Id"], "org.example.Editor.desktop")
        self.assertTrue(menu["Icon"].endswith("/editor/icon.svg"), menu["Icon"])


class Finding14(Base):
    def two_tools(self):
        """Two apps called Tool, from two makers, in tool and tool-2."""
        a = appimage(self.file("Tool-1.0.AppImage"))
        b = appimage(self.file("Tool_2.0.AppImage"), image=squashfs(8192))
        self.files = {os.path.getsize(a): {"com.one.Tool.desktop": entry("Tool")},
                      os.path.getsize(b): {"org.two.Tool.desktop": entry("Tool")}}
        with mock.patch.object(inst.subprocess, "run", extracting(self.files)):
            self.install(a)
            self.install(b)
        self.assertEqual(self.launcher("tool")["X-Flint-App-Id"], "com.one.Tool.desktop")
        self.assertEqual(self.launcher("tool-2")["X-Flint-App-Id"], "org.two.Tool.desktop")
        return a, b

    def remove(self, slug):         # (what "Remove this app" does)
        os.unlink(os.path.join(self.menu, f"flint-app-{slug}.desktop"))
        shutil.rmtree(os.path.join(self.apps, slug))

    def test_update_after_the_first_is_removed_keeps_one_entry(self):
        _, b = self.two_tools()
        self.remove("tool")
        update = appimage(self.file("Tool_2.1.AppImage"), image=squashfs(8192))
        with mock.patch.object(inst.subprocess, "run", extracting(self.files)):
            app = self.install(update)
        self.assertEqual(app.slug, "tool-2")
        self.assertEqual(self.launchers(), ["flint-app-tool-2.desktop"])
        self.assertEqual(sorted(os.listdir(self.apps)), ["tool-2"])

    def test_same_identity_wins_over_an_old_entry_with_the_same_name(self):
        _, b = self.two_tools()
        # An entry made before Flint noted identities: same name, no X-Flint-App-Id.
        with open(os.path.join(self.menu, "flint-app-tool.desktop"), "w", encoding="utf-8") as f:
            f.write("[Desktop Entry]\nType=Application\nName=Tool\nExec=tool\n")
        update = appimage(self.file("Tool_2.1.AppImage"), image=squashfs(8192))
        with mock.patch.object(inst.subprocess, "run", extracting(self.files)):
            app = self.install(update)
        self.assertEqual(app.slug, "tool-2")

    def test_a_different_app_takes_the_first_free_place(self):
        self.two_tools()
        self.remove("tool")
        c = appimage(self.file("Tool-9.AppImage"), image=squashfs(12288))
        self.files[os.path.getsize(c)] = {"net.three.Tool.desktop": entry("Tool")}
        with mock.patch.object(inst.subprocess, "run", extracting(self.files)):
            app = self.install(c)
        self.assertEqual(app.slug, "tool")
        self.assertEqual(self.launchers(), ["flint-app-tool-2.desktop", "flint-app-tool.desktop"])


if __name__ == "__main__":
    unittest.main()
