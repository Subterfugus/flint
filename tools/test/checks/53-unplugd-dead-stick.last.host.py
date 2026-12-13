#!/usr/bin/env python3
# smoke-timeout: 600
"""Runs on the BUILD PC while the VM is still running (a ".last.host" check).
It switches the VM off and starts it again.

flint-unplugd (packages/flint-unplugd) when the Flint stick is still plugged
in but dead (CK-U2): the kernel marks a stick it has given up on "offline".
Here that mark is set by hand. The PC must power off after about 10 seconds,
not at once."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.environ["FLINT_DIR"], "packages/flint-unplugd/test"))
import vmstick                                                   # noqa: E402
from vmstick import failed, passed, VMError                      # noqa: E402

EARLIEST, LATEST = 8, 60      # seconds; meant to be 10 to 17 (10 to wait, the rest to clear memory and
                              # show the text), more if the PC must be restarted instead

vm = vmstick.VM()
try:
    with vm.catch_power_off():
        # From a separate service, a second later, so that the test agent can
        # still answer: after this nothing new can be started from the stick.
        vm.run("""
disk=$(/usr/sbin/flint-unplugd --check 2>&1 | sed -n 's/.* is on disk \\([^ ]*\\) (.*/\\1/p')
[ -w "/sys/block/$disk/device/state" ] || { echo "no state file for the stick ($disk)"; exit 1; }
cat "/sys/block/$disk/device/state"
systemd-run --quiet --on-active=1 bash -c "echo offline > /sys/block/$disk/device/state"
""")
        start = time.monotonic()
        if vm.wait_state("shutdown", LATEST) is None:
            failed(f"the VM still runs {LATEST} s after its stick died (state: {vm.state()})")
        took = time.monotonic() - start
        vm.start_again(replug=False)
except (VMError, OSError) as e:
    failed(f"{e}")
if took < EARLIEST:
    failed(f"powered off {took:.1f} s after the stick went offline: too soon, it should wait 10 s")
passed(f"powered off {took:.1f} s after the stick stopped working")
