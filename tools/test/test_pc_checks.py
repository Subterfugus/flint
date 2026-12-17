"""Check this PC. Everything runs offline with made-up devices."""
import importlib.util
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

DESKTOP = Path(__file__).resolve().parents[2] / "packages/flint-desktop/root/usr"
PROGRAM = DESKTOP / "lib/flint/check-pc"
pc = runpy.run_path(str(PROGRAM))


class PcChecks(unittest.TestCase):
    def test_wireless_not_confused_with_cable_or_internet(self):
        status = pc["wifi_status"]
        self.assertIn("No Wi-Fi", status("ethernet:connected\nloopback:connected (externally)"))
        self.assertIn("available", status("ethernet:connected\nwifi:disconnected"))
        self.assertIn("airplane mode", status("wifi:unavailable"))
        self.assertIn("Connected to Wi-Fi", status("wifi:unavailable\nwifi:connected"))
        self.assertNotIn("Connected to Wi-Fi", status("wifi:connecting (getting IP configuration)"))

    def test_quiet_chime_and_live_meter(self):
        level = pc["level"]
        notes = pc["chime"]()
        self.assertEqual(level(b"\x00" * 20), 0)
        self.assertEqual(level(b""), 0)
        self.assertEqual(level(b"\x01"), 0)
        self.assertEqual(level((-32768).to_bytes(2, sys.byteorder, signed=True)), 100)
        self.assertGreater(level(notes), 10)
        self.assertLess(level(notes), 60)
        self.assertLess(len(notes), pc["RATE"] * 2)

    def test_windows_guide_is_available_offline(self):
        entry = (DESKTOP / "share/applications/flint-from-windows.desktop").read_text(encoding="utf-8")
        page = (DESKTOP / "share/flint/help/page.html").read_text(encoding="utf-8")
        self.assertIn("file:///usr/share/flint/help/index.html#from-windows", entry)
        section = page.split('<section id="from-windows">')[1].split("</section>")[0]
        for phrase in ("separate USB drive", "From Windows", "Eject", "Keep the originals", "Home"):
            self.assertIn(phrase, section)

    @unittest.skipUnless(sys.platform.startswith("linux") and importlib.util.find_spec("PySide6")
                         and importlib.util.find_spec("gi"), "requires Flint's desktop libraries")
    def test_offscreen_controls(self):
        with tempfile.TemporaryDirectory() as folder:
            for command, body in (
                ("nmcli", 'print("wifi:connected")'),
                ("pacat", '''
import sys, time
if "--playback" in sys.argv:
    assert len(sys.stdin.buffer.read()) > 1000
elif "--record" in sys.argv:
    sys.stdout.buffer.write(b"\\x00\\x40" * 100)
    sys.stdout.buffer.flush()
    time.sleep(20)
else:
    sys.exit(2)
''')):
                stub = Path(folder, command)
                stub.write_text(f"#!{sys.executable}\n" + body + "\n")
                stub.chmod(0o700)
            # The child has only the two stubs on PATH, even when run on a live desktop.
            result = subprocess.run([sys.executable, "-B", "-c", UI_CHECK, str(PROGRAM)],
                                    env=dict(os.environ, PATH=folder, HOME=folder, QT_QPA_PLATFORM="offscreen"),
                                    cwd=folder, capture_output=True, text=True, timeout=12)
            self.assertEqual(result.returncode, 0, result.stderr)


UI_CHECK = """
import runpy, sys
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QPushButton, QProgressBar, QLabel
sys.path.insert(0, str(Path(sys.argv[1]).parent))
main = runpy.run_path(sys.argv[1])['main']
main.__globals__['MIC_SECONDS'] = 1
run = QApplication.exec
steps = []
def tick():
    w = QApplication.activeWindow()
    buttons = {b.text(): b for b in w.findChildren(QPushButton)}
    words = ' '.join(label.text() for label in w.findChildren(QLabel))
    meter = w.findChild(QProgressBar)
    if not steps and 'Connected to Wi-Fi' in words:
        assert not meter.isVisible()
        steps.append('sound')
        buttons['Play sound'].click()
    elif steps == ['sound'] and 'hear both notes' in words:
        steps.append('microphone')
        buttons['Test microphone'].click()
    elif len(steps) == 2 and meter.isVisible() and meter.value() > 10:
        steps.append('meter')
    elif len(steps) == 3 and not meter.isVisible() and buttons['Play sound'].isEnabled():
        steps.append('stopped')
        buttons['Close'].click()
def check():
    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(20)
    QTimer.singleShot(7000, QApplication.quit)
    return run()
QApplication.exec = staticmethod(check)
main()
assert steps == ['sound', 'microphone', 'meter', 'stopped'], steps
"""


if __name__ == "__main__":
    unittest.main()
