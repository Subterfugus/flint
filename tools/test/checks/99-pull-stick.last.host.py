#!/usr/bin/env python3
"""Runs on the BUILD PC, while the VM is still running, after every other check
(a ".last.host" check: it ends the VM, so it must come last).

Pulls the Flint stick out of the running VM, the way a person yanks it out of
a USB port (QMP device_del of the stick, tools/run-vm.sh's "stick-dev"), and
checks that flint-unplugd powers the PC off at once (packages/flint-unplugd)."""
import importlib.util
import os
import sys
import time

FLINT_DIR = os.environ["FLINT_DIR"]
MODE = os.environ["FLINT_MODE"]
LIMIT = 5.0          # seconds; C1 measured 0.16 s in a VM

spec = importlib.util.spec_from_file_location("vmctl", os.path.join(FLINT_DIR, "tools", "vm-ctl.py"))
vmctl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vmctl)


def done(status, text):
    print(text)
    sys.exit(status)


def running(pid):
    """Is QEMU still there? (A zombie counts as gone.)"""
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


try:
    pid = int(open(os.path.join(FLINT_DIR, "out", "vm", f"{MODE}.pid")).read().strip())
except (OSError, ValueError) as e:
    done(1, f"no QEMU pid file: {e}")
if not running(pid):
    done(1, "the VM was not running before the pull")

print("devices before:", [d.get("name") for d in vmctl.qmp(MODE, "qom-list", {"path": "/machine/peripheral"})
                          if d.get("type", "").startswith("child<")])
t0 = time.monotonic()
try:
    vmctl.qmp(MODE, "device_del", {"id": "stick-dev"})
except vmctl.VMError as e:
    done(1, f"couldn't pull the stick (QMP device_del stick-dev): {e}")
print("device_del sent")
while running(pid) and time.monotonic() - t0 < LIMIT * 2:
    time.sleep(0.01)
took = time.monotonic() - t0
if running(pid):
    try:
        status = vmctl.qmp(MODE, "query-status")
    except vmctl.VMError as e:
        status = e
    done(1, f"the VM still runs {took:.0f} s after the stick was pulled (status: {status})")
if took > LIMIT:
    done(1, f"the VM powered off, but only {took:.1f} s after the pull (limit {LIMIT:.0f} s)")
done(0, f"pulling the stick powered the VM off in {took * 1000:.0f} ms")
