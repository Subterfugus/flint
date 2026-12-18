"""Startup screen settings. All writes use a temporary folder, no real dracut."""
import importlib.util
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree

PACKAGES = Path(__file__).resolve().parents[2] / "packages"
DESKTOP = PACKAGES / "flint-desktop/root/usr"
LIB = DESKTOP / "lib/flint"
ART = PACKAGES / "flint-theme/root/usr/share/flint/startup"


class StartupScreen(unittest.TestCase):
    def test_launchers_and_permission(self):
        for folder in ("applications", "plasma/systemsettings/externalmodules"):
            entry = DESKTOP / "share" / folder / "flint-startup-screen.desktop"
            self.assertIn("Exec=/usr/lib/flint/startup-screen", entry.read_text(encoding="utf-8"))
        self.assertIn("Parent-Category=themes", entry.read_text(encoding="utf-8"))
        policy = DESKTOP / "share/polkit-1/actions/org.flint.startup-look.policy"
        action = ElementTree.parse(policy).find("action")
        self.assertEqual(action.findtext("annotate"), "/usr/lib/flint/set-startup-look")
        self.assertEqual(action.findtext("defaults/allow_active"), "auth_admin")
        self.assertEqual(action.findtext("defaults/allow_inactive"), "no")
        self.assertEqual(action.findtext("defaults/allow_any"), "no")

    @unittest.skipUnless(sys.platform.startswith("linux"), "uses flock")
    def test_only_built_in_names_and_checked_rebuild(self):
        unlock = PACKAGES / "flint-unlock/root/usr/lib/flint"
        with patch.object(sys, "path", [str(LIB), str(unlock)] + sys.path):
            helper = runpy.run_path(str(LIB / "set-startup-look"))
        apply = helper["apply"]
        look, fl = helper["look"], helper["fl"]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            choice, pending = root / "choice", root / "pending"
            user = Mock(wraps=os)
            with (patch.multiple(look, CHOICE=choice, PENDING=pending, ART=ART),
                  patch.dict(apply.__globals__, LOCK=str(root / "locks/screen"), os=user),
                  patch.object(fl, "run") as run):
                user.geteuid.return_value = 1000
                self.assertNotEqual(apply(["afterglow"]), 0)
                user.geteuid.return_value = 0
                for args in ([], ["../other"], ["afterglow", "obsidian"], ["afterglow\n"], ["--help"]):
                    self.assertNotEqual(apply(args), 0)
                with patch.object(look, "ART", root):
                    self.assertNotEqual(apply(["afterglow"]), 0)
                self.assertEqual(look.current(), "obsidian")
                self.assertEqual(apply(["obsidian"]), 0)
                self.assertFalse(choice.exists())
                run.assert_not_called()
                choice.write_bytes(b" afterglow\n")
                self.assertIsNone(look.current())

                def interrupted(args):
                    self.assertEqual(choice.read_bytes(), b"afterglow\n")
                    self.assertEqual(choice.stat().st_mode & 0o777, 0o644)
                    self.assertTrue(pending.exists())
                    self.assertEqual(args, ["/usr/lib/flint/rebuild-initramfs", "--refuse",
                                            str((ART / "obsidian.png").relative_to("/")), "--want",
                                            str((ART / "afterglow.png").relative_to("/"))])
                    self.assertEqual(apply(["obsidian"]), 3)   # concurrent writer refused
                    raise fl.LuksError("simulated interrupted rebuild")

                run.side_effect = interrupted
                with self.assertRaises(fl.LuksError):
                    apply(["afterglow"])
                self.assertTrue(pending.exists())
                run.side_effect = None
                self.assertEqual(apply(["afterglow"]), 0)
                self.assertFalse(pending.exists())
                self.assertEqual(apply(["afterglow"]), 0)
                self.assertEqual(run.call_count, 2)  # retry then no-op
                self.assertEqual(apply(["obsidian"]), 0)
                self.assertEqual(choice.read_bytes(), b"obsidian\n")

    @unittest.skipUnless(sys.platform.startswith("linux") and importlib.util.find_spec("PySide6"),
                         "requires Qt")
    def test_offscreen(self):
        with tempfile.TemporaryDirectory() as folder:
            stub = Path(folder, "pkexec")
            stub.write_text("""#!/bin/sh
test "$*" = '--disable-internal-agent /usr/lib/flint/set-startup-look afterglow' || exit 2
test -e permit || exit 126
echo afterglow > choice
""")
            stub.chmod(0o700)
            result = subprocess.run([sys.executable, "-B", "-c", CHECK, str(LIB), str(ART)],
                                    env=dict(os.environ, PATH=folder, HOME=folder, QT_QPA_PLATFORM="offscreen"),
                                    cwd=folder, capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)


CHECK = """
import runpy, sys
from pathlib import Path
from PySide6.QtCore import Qt, QEvent
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication
sys.path.insert(0, sys.argv[1])
import startup_look as look
look.ART, look.CHOICE, look.PENDING = Path(sys.argv[2]), Path('choice'), Path('pending')
app = QApplication([])
ui = runpy.run_path(str(Path(sys.argv[1], 'startup-screen')))
ui['Window'].change.__globals__['PKEXEC'] = str(Path('pkexec').resolve())
window = ui['Window']()
window.show()
app.processEvents()
assert window.selected() == 'obsidian' and not window.apply.isEnabled()
for card in window.cards.values():
    assert card.findChild(ui['Picture']).height() > 80
key = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier)
app.sendEvent(app.focusWidget(), key)
assert window.selected() == 'afterglow' and window.apply.isEnabled()
for permit in (False, True):
    if permit:
        Path('permit').touch()
    window.apply.click()
    window.reject()
    assert window.isVisible() and not window.apply.isEnabled()
    assert window.work.waitForFinished(3000)
    app.processEvents()
    assert window.apply.isEnabled() != permit
    assert look.CHOICE.exists() == permit
assert 'next time' in window.status.text()
window.close()
look.PENDING.touch()
again = ui['Window']()
assert again.selected() == 'afterglow' and again.apply.isEnabled()
"""


if __name__ == "__main__":
    unittest.main()
