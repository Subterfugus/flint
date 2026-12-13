#!/usr/bin/env python3
# smoke-timeout: 1500
"""Runs on the BUILD PC while the VM is still running (a ".last.host" check).
It puts the VM to sleep several times and starts it again twice.

flint-unplugd (packages/flint-unplugd) and the Flint stick around sleep:
  1. another USB stick, plugged in and pulled out again, is ignored
  2. sleep and wake up: nothing happens
  3. the stick is pulled while the PC sleeps: off soon after waking (CK-S3)
  4. while the PC sleeps, the stick is swapped for another one with the same
     model and serial number (here: an older copy of the same stick, the
     hardest case, because the encryption key fits): off soon after waking,
     before it is written to
Skips 2-4 if the VM can't sleep."""
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.environ["FLINT_DIR"], "packages/flint-unplugd/test"))
import vmstick                                                   # noqa: E402
from vmstick import failed, passed, VMError                      # noqa: E402

# After a "bios" VM has slept once, QEMU ignores both power-off and sleep (any
# power-off, see tools/exp/hardware/RESULTS.md) until its next start.
SLEEPS_ONCE = os.environ["FLINT_MODE"] == "bios"

# Seconds from waking up to power-off, 3 of them to show the text. In such a VM flint-unplugd has to restart
# the PC instead, which takes it longer.
LIMIT = 75 if SLEEPS_ONCE else 30


def backing_file(overlay):
    """The image the VM's throwaway copy was made from."""
    out = subprocess.run(["qemu-img", "info", "-U", "--output=json", overlay],
                         check=True, capture_output=True, text=True).stdout
    info = json.loads(out)
    return info["full-backing-filename"], info["backing-filename-format"]


def second_stick(vm, folder):
    print("--- 1. another USB stick, in and out")
    image = os.path.join(folder, "other.img")
    with open(image, "wb") as f:
        f.truncate(64 * 1024 * 1024)
    vm.plug(image, "raw", device="other-dev", bootindex=None)
    vm.run("for i in {1..20}; do lsblk -dnbo SIZE | grep -qx ' *67108864' && exit 0; sleep 1; done; "
           "echo 'the second stick never showed up'; exit 1")
    vm.unplug("other-dev")
    vm.run("sleep 3; systemctl is-active flint-unplugd")


def plain_sleep(vm):
    print("--- 2. sleep and wake up")
    before = vm.log_lines("still the same stick")
    vm.sleep()
    vm.wake()
    vmstick.vmctl.agent_wait(vm.mode, 60)
    vm.run("sleep 15; systemctl is-active flint-unplugd; "
           "echo awake > /root/.flint-52 && sync -f /root && rm /root/.flint-52")
    if vm.log_lines("still the same stick") <= before:
        raise VMError("flint-unplugd didn't notice that the PC woke up (nothing in its log)")


def off_after_wake(vm, what):
    vm.wake()
    took = vm.wait_state("shutdown", LIMIT)
    if took is None:
        failed(f"{what}: the VM still runs {LIMIT} s after waking up (state: {vm.state()})")
    print(f"off {took:.1f} s after waking up")
    return took


vm = vmstick.VM()
try:
    with tempfile.TemporaryDirectory(dir=vmstick.VMDIR) as tmp:
        with vm.catch_power_off():
            second_stick(vm, tmp)
            if not vm.can_sleep():
                passed("another stick was ignored; the sleep cases were left out (this VM can't sleep)")
            plain_sleep(vm)
            if SLEEPS_ONCE:
                vm.run("systemd-run --quiet --on-active=1 systemctl reboot")
                if vm.wait_state("shutdown", 120) is None:
                    raise VMError(f"the VM didn't restart (state: {vm.state()})")
                vm.start_again(replug=False)

        with vm.catch_power_off():
            print("--- 3. the stick is pulled while the PC sleeps")
            vm.sleep()
            vm.unplug()
            pulled = off_after_wake(vm, "stick pulled during sleep")
            vm.start_again(replug=True)

        with vm.catch_power_off():
            print("--- 4. the stick is swapped for an older copy while the PC sleeps")
            # The copy is the stick as it came out of the factory. Make sure that
            # the VM's stick has moved on from there: each of these is one batch
            # of writes, +1 on the filesystem's counter.
            vm.run("for i in {1..10}; do echo $i > /root/.flint-52; sync; done; rm /root/.flint-52; sync\n"
                   "cat /sys/fs/btrfs/*-*/generation")
            old = os.path.join(tmp, "older-copy.qcow2")
            image, image_format = backing_file(vm.overlay)
            subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-b", image, "-F", image_format, old],
                           check=True)
            vm.sleep()
            vm.unplug()
            vm.plug(old)
            swapped = off_after_wake(vm, "stick swapped during sleep")
            vm.unplug()
            vm.start_again(replug=True)
except (VMError, OSError, subprocess.CalledProcessError) as e:
    failed(f"{e}")
passed(f"quiet with another stick and a normal sleep; off {pulled:.1f} s after waking without the stick, "
       f"{swapped:.1f} s with another stick in its place")
