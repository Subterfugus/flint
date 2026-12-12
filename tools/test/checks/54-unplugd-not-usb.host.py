#!/usr/bin/env python3
# smoke-timeout: 600
"""Runs on the BUILD PC, after the VM has stopped. It starts its own VM.

flint-unplugd (packages/flint-unplugd) on a PC where Flint does not run from a
USB device (CK-U3): starts the image from a virtio disk, as in a virtual
machine. It must say that there is nothing to watch, end without an error, and
never power off. One kind of PC is enough for this: "uefi"."""
import glob
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.environ["FLINT_DIR"], "packages/flint-unplugd/test"))
import vmstick                                                   # noqa: E402
from vmstick import failed, passed, skipped, VMError             # noqa: E402

MODE = os.environ["FLINT_MODE"]
if MODE != "uefi":
    skipped("only run for uefi")

image = os.environ.get("FLINT_IMAGE")          # the image smoke.py tests, if it says so
if not image:
    images = sorted(glob.glob(os.path.join(vmstick.FLINT_DIR, "out", "flint-*.img")), key=os.path.getmtime)
    if not images:
        failed("no out/flint-*.img to start")
    image = images[-1]

started = subprocess.run([os.path.join(vmstick.FLINT_DIR, "tools", "run-vm.sh"), MODE, "--headless",
                          "--virtio", "--memory", "2560", "--image", image], capture_output=True, text=True)
print(started.stdout + started.stderr)
if started.returncode != 0:
    failed("run-vm.sh couldn't start the VM")

vm = vmstick.VM(MODE)
try:
    print(f"up after {vmstick.vmctl.agent_wait(MODE, 300):.0f} s")
    log = vm.run("""
for i in {1..60}; do
    [ "$(systemctl show -p SubState --value flint-unplugd)" = dead ] && break; sleep 1
done
systemctl show -p ActiveState,SubState,Result,ExecMainStatus flint-unplugd
/usr/sbin/flint-unplugd --check; echo "--check: $?"
journalctl -b -u flint-unplugd -o cat --no-pager
sleep 15; echo 'still running'
""", timeout=120)
except VMError as e:
    failed(f"{e}")
finally:
    try:
        vm.qmp("quit")
    except VMError:
        pass
    for name in ("qcow2", "base"):
        try:
            os.remove(os.path.join(vmstick.VMDIR, f"{MODE}.{name}"))
        except OSError:
            pass
for wanted in ("ActiveState=inactive", "Result=success", "--check: 3", "not on a USB device; nothing to watch"):
    if wanted not in log:
        failed(f"expected \"{wanted}\" from flint-unplugd")
passed("from a virtio disk: \"nothing to watch\", ended without an error, VM kept running")
