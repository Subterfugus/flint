"""flint-health's notices reach the desktop, once (first-use review 7 and 9).

Run on Linux (WSL is enough) with python3 -B tools/test/test_health_delivery.py.
Everything happens in a scratch folder: systemd-run, notify-send, kde-open and
Make room are stand-ins first on PATH, the facts are made up (FLINT_HEALTH_FAKE)
and so is the memory file. Nothing is shown on a real desktop and nothing is
started as a service.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
HEALTH = Path(os.environ.get("FLINT_HEALTH_BIN") or
              ROOT / "packages/flint-system/root/usr/lib/flint/flint-health")
GiB = 1 << 30
DAY = 86400
T0 = 1797400000.0

BASE = {
    "now": T0, "session": "s1", "stick": "", "free": 20 * GiB,
    "errors": {"write_errs": 0, "read_errs": 0, "flush_errs": 0,
               "corruption_errs": 0, "generation_errs": 0},
    "scrub": {}, "reserve_released": None, "reserve_exists": True,
    "backup_last_success": T0 - DAY, "backup_last_failure": None,
    "spare_untried": False, "backup_tool": False, "unclean": None,
    "usb_reset_days": [], "mem_total": 8 * GiB, "stick_speed": 5000,
    "stick_usb3": True, "host_usb3": True, "zone": "America/New_York",
    "zone_offset": -18000, "ntp_synced": True, "rtc_offset": -18000,
    "updates": [], "pc": "pcA", "this_is_spare": None,
    "spare_old_password": "", "spare_old_recovery": "", "spare_errors": "",
    "spare_plugged": None, "backup_running": False,
}

# systemd-run: logs each start; "fail" refuses it, "lose" keeps the payload
# without running it (a sender that never reports), otherwise runs it at once.
SYSTEMD_RUN = r'''#!/usr/bin/env python3
import json, os, subprocess, sys
d = os.environ["T_DIR"]
args = sys.argv[1:]
while args and args[0].startswith("--"):
    args = args[2:] if args[0] == "--unit" else args[1:]
mode = open(f"{d}/launch").read().strip() if os.path.exists(f"{d}/launch") else "run"
with open(f"{d}/launches", "a") as fh:
    fh.write(json.dumps({"mode": mode, "payload": args[-1]}) + "\n")
if mode == "fail":
    sys.exit(1)
if mode == "run":
    subprocess.run(args)
'''
# notify-send: "fail" (no notification service), "hang" (no answer), or
# deliver: print an ID at once, then the button in the file "action".
NOTIFY_SEND = r'''#!/usr/bin/env python3
import json, os, sys, time
d = os.environ["T_DIR"]
mode = open(f"{d}/send").read().strip() if os.path.exists(f"{d}/send") else "ok"
with open(f"{d}/sends", "a") as fh:
    fh.write(json.dumps({"mode": mode, "argv": sys.argv[1:]}) + "\n")
if mode == "fail":
    print("Failed to show notification: no service", file=sys.stderr)
    sys.exit(1)
if mode == "hang":
    time.sleep(30)
    sys.exit(1)
print(17, flush=True)
action = open(f"{d}/action").read().strip() if os.path.exists(f"{d}/action") else ""
if action:
    print(action)
'''
MARK = r'''#!/bin/sh
echo "$0 $*" >> "$T_DIR/opened"
'''


@unittest.skipUnless(os.name == "posix", "needs Unix file locking, executable scripts and pipes")
class Delivery(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="flint-health-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.bin = self.d / "bin"
        self.bin.mkdir()
        for name, text in (("systemd-run", SYSTEMD_RUN), ("notify-send", NOTIFY_SEND),
                           ("kde-open", MARK), ("make-room", MARK)):
            (self.bin / name).write_text(text)
            (self.bin / name).chmod(0o755)
        self.state = self.d / "health.json"
        self.env = dict(os.environ, T_DIR=str(self.d), PATH=f"{self.bin}:/usr/bin:/bin",
                        FLINT_HEALTH_STATE=str(self.state), FLINT_HEALTH_LIB=str(self.d),
                        FLINT_HEALTH_FAKE=str(self.d / "facts.json"),
                        FLINT_HEALTH_MAKE_ROOM=str(self.bin / "make-room"))
        self.run_health()           # first sign-in: the counters' baseline, nothing to show

    def set(self, name, value):
        path = self.d / name
        if value is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(value)

    def run_health(self, *extra, **facts):
        with open(self.d / "facts.json", "w") as fh:
            json.dump(dict(BASE, **facts), fh)
        return subprocess.run([sys.executable, str(HEALTH), *extra], env=self.env,
                              capture_output=True, text=True, timeout=120, check=True).stdout

    def lines(self, name):
        path = self.d / name
        return [json.loads(l) for l in path.read_text().splitlines()] if path.exists() else []

    def titles(self, mode="ok"):
        """The notices notify-send was asked for (and, by default, delivered)."""
        return [s["argv"][-2] for s in self.lines("sends") if mode is None or s["mode"] == mode]

    def memory(self):
        return json.loads(self.state.read_text())

    def opened(self):
        for _ in range(50):         # (started in their own session: a moment later)
            if (self.d / "opened").exists():
                return (self.d / "opened").read_text().split("\n")[0]
            time.sleep(0.1)
        return ""

    U23 = [{"id": "U-23", "created": "2026-12-16T08:00:00Z", "args": {}}]

    def test_failed_undo_notice_is_sent_again_once_the_desktop_takes_it(self):
        # The review's case: notify-send fails while the Undo failure is posted.
        self.set("send", "fail")
        self.run_health(updates=self.U23)
        self.assertEqual(len(self.titles(None)), 1)
        self.assertNotIn("U-23@2026-12-16T08:00:00Z", self.memory()["shown"])
        # Not again at once (the next run is 2 minutes later, then a wait of 5).
        self.run_health(updates=self.U23, now=T0 + 60)
        self.assertEqual(len(self.titles(None)), 1)
        self.run_health(updates=self.U23, now=T0 + 120)
        self.assertEqual(len(self.titles(None)), 2)
        self.run_health(updates=self.U23, now=T0 + 240)
        self.assertEqual(len(self.titles(None)), 2)
        # The notification service is back: shown once, and only once.
        self.set("send", None)
        for k in range(10):
            self.run_health(updates=self.U23, now=T0 + 420 + 120 * k)
        self.assertEqual(self.titles(), ["Flint couldn't undo the update"])
        self.assertIn("--print-id", self.lines("sends")[-1]["argv"])
        self.assertEqual(self.memory()["inflight"], {})
        self.assertEqual(self.memory()["fail"], {})
        self.run_health(updates=self.U23, now=T0 + DAY, session="s2")
        self.assertEqual(len(self.titles()), 1)

    def test_a_sender_that_cannot_start_is_tried_again(self):
        self.set("launch", "fail")
        self.run_health(updates=self.U23)
        self.assertEqual([l["mode"] for l in self.lines("launches")], ["fail"])
        self.assertEqual(self.memory()["fail"]["U-23@2026-12-16T08:00:00Z"]["n"], 1)
        self.set("launch", None)
        self.run_health(updates=self.U23, now=T0 + 120)
        self.assertEqual(self.titles(), ["Flint couldn't undo the update"])

    def test_nothing_is_sent_twice_while_on_its_way(self):
        # The sender starts but never says anything (killed, stuck).
        self.set("launch", "lose")
        self.run_health(updates=self.U23)
        for t in (120, 240):
            self.run_health(updates=self.U23, now=T0 + t)
        self.assertEqual(len(self.lines("launches")), 1)
        first = self.lines("launches")[0]["payload"]
        # After INFLIGHT_FOR it counts as lost and is sent again ...
        self.set("launch", None)
        self.run_health(updates=self.U23, now=T0 + 360)
        self.assertEqual(self.titles(), ["Flint couldn't undo the update"])
        # ... and the lost sender, if it wakes up after all, shows nothing.
        subprocess.run([sys.executable, str(HEALTH), "--notify", first], env=self.env,
                       check=True, timeout=60)
        self.assertEqual(len(self.titles(None)), 1)

    def test_a_sender_without_an_answer_gives_up_and_counts_as_failed(self):
        health = self.load()
        health.SEND_WAIT = 1
        self.set("send", "hang")
        self.set("launch", "lose")
        self.run_health(updates=self.U23)
        payload = self.lines("launches")[0]["payload"]
        start = time.monotonic()
        health.notify(payload)
        self.assertLess(time.monotonic() - start, 10)
        self.assertEqual(self.memory()["fail"]["U-23@2026-12-16T08:00:00Z"]["n"], 1)
        self.assertNotIn("U-23@2026-12-16T08:00:00Z", self.memory()["shown"])

    def load(self):
        """The script as a module, set up like the runs above."""
        import importlib.machinery
        import importlib.util
        saved = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        for key in ("FLINT_HEALTH_STATE", "FLINT_HEALTH_LIB", "FLINT_HEALTH_FAKE",
                    "FLINT_HEALTH_MAKE_ROOM", "T_DIR", "PATH"):
            os.environ[key] = self.env[key]
        loader = importlib.machinery.SourceFileLoader("flint_health", str(HEALTH))
        health = importlib.util.module_from_spec(importlib.util.spec_from_loader("flint_health", loader))
        loader.exec_module(health)
        return health

    def test_retries_are_bounded_per_sign_in(self):
        self.set("send", "fail")
        for k in range(60):                      # two hours of runs, one sign-in
            self.run_health(updates=self.U23, now=T0 + 120 * k)
        self.assertEqual(len(self.titles(None)), 5)
        self.run_health(updates=self.U23, now=T0 + 3 * 3600, session="s2")
        self.assertEqual(len(self.titles(None)), 6)

    def test_the_days_notice_keeps_its_place_while_it_waits(self):
        facts = dict(free=int(2.5 * GiB), backup_last_success=T0 - 15 * DAY, session="s2")
        self.set("send", "fail")
        self.run_health(**facts)
        self.assertEqual(self.titles(None), ["Your Flint stick is getting full (2.7 GB left)"])
        self.run_health(**dict(facts, now=T0 + 60))        # not the backup notice instead
        self.assertEqual(len(self.titles(None)), 1)
        self.set("send", None)
        for k in range(1, 6):
            self.run_health(**dict(facts, now=T0 + 120 * k))
        self.assertEqual(self.titles(), ["Your Flint stick is getting full (2.7 GB left)"])

    U10 = [{"id": "U-10", "created": "2026-12-16T06:00:00Z", "args": {"n": 7}}]

    def test_remind_me_tomorrow_comes_back_the_next_day(self):
        self.set("action", "snooze1")
        self.run_health(updates=self.U10)
        self.assertEqual(self.titles(), ["Updates have been waiting for 7 days"])
        self.set("action", None)
        self.run_health(updates=self.U10, now=T0 + 3600)
        self.run_health(updates=self.U10, now=T0 + DAY - 60, session="s2")
        self.assertEqual(len(self.titles()), 1)
        self.run_health(updates=self.U10, now=T0 + DAY + 60, session="s2")
        self.assertEqual(len(self.titles()), 2)

    def test_remind_me_tomorrow_for_an_update_installed_meanwhile(self):
        self.set("action", "snooze1")
        self.run_health(updates=self.U10)
        self.run_health(updates=[], now=T0 + DAY + 60, session="s2")
        self.assertEqual(len(self.titles()), 1)

    def test_ok_keeps_the_usual_schedule(self):
        self.set("action", "ok")
        self.run_health(updates=self.U10)
        for day in (1, 2):
            self.run_health(updates=self.U10, now=T0 + day * DAY + 60, session=f"d{day}")
        self.assertEqual(len(self.titles()), 1)
        self.run_health(updates=[dict(self.U10[0], created="2026-12-19T06:00:00Z")],
                        now=T0 + 3 * DAY + 60, session="d3")
        self.assertEqual(len(self.titles()), 2)

    def test_low_space_opens_make_room(self):
        self.set("action", "makeroom")
        self.run_health(free=400 << 20, reserve_exists=False)
        self.assertIn("--action=makeroom=Make room", self.lines("sends")[-1]["argv"])
        self.assertEqual(self.opened(), f"{self.bin / 'make-room'} ")

    def test_low_space_opens_files_without_make_room(self):
        self.env["FLINT_HEALTH_MAKE_ROOM"] = str(self.d / "missing")
        self.set("action", "files")
        self.run_health(free=int(2.5 * GiB))
        argv = self.lines("sends")[-1]["argv"]
        self.assertIn("--action=files=Open Files", argv)
        self.assertFalse(any("makeroom" in a for a in argv))
        self.assertTrue(self.opened().startswith(f"{self.bin / 'kde-open'} "))

    def test_make_room_gone_after_the_notice_opens_files(self):
        self.set("action", "makeroom")
        (self.bin / "make-room").chmod(0o644)    # (not runnable any more)
        health = self.load()
        health.act("makeroom", {"id": "H-3", "args": {}})
        self.assertTrue(self.opened().startswith(f"{self.bin / 'kde-open'} "))

    def test_dry_run_counts_as_shown_and_sends_nothing(self):
        out = self.run_health("--dry-run", updates=self.U23)
        self.assertIn("SHOW U-23", out)
        self.assertEqual(self.lines("launches"), [])
        self.assertEqual(self.run_health("--dry-run", updates=self.U23, session="s2"), "")


if __name__ == "__main__":
    if os.name == "nt":
        sys.exit("Run this on Linux (WSL is enough): it needs fcntl and select on pipes.")
    unittest.main()
