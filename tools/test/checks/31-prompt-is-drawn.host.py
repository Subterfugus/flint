#!/usr/bin/env python3
# smoke-timeout: 2400
# smoke-needs: slow-stick or any
"""Runs on the BUILD PC, after the VM has stopped; starts its own VMs (about 15
minutes per mode).

The password prompt is a drawn box at EVERY start, never a line of plain text
(first real-PC trial, 2026-12-12, point 2). The fault came in about one start in
fifteen and was filed as known, so this switches the PC on again and again:

  the usual screen            FLINT_PROMPT_STARTS times (default 6; 20 before a release)
  two screens                 twice
  a screen without a driver   twice (UEFI modes): the start-up picture waits for a
                              graphics driver that never comes, as on a PC
                              whose driver is late

Each start is timed to the prompt (lib/limits.py), and its picture is kept as
prompt-*.png in the results folder: look through them."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.environ["FLINT_DIR"], "tools", "test", "lib"))
import limits
import setup_vm as sv
import unlock_vm as vm
from unlock_vm import MODE, VMError, guest, note, vmctl

PASSWORD = "walnut ferry 62 bamboo"
USUAL = int(os.environ.get("FLINT_PROMPT_STARTS", "6"))
starts = [("usual", [])] * USUAL + [("two-screens", ["--screens", "2"])] * 2
if MODE != "bios":
    starts += [("no-driver", ["--gpu", "plain"])] * 2
times, good = [], 0
try:
    sv.start(sv.IMAGE)
    vmctl.agent_wait(MODE, 300 * vm.SLOW)
    vm.wait_desktop()
    vm.prepare(PASSWORD)
    for number, (kind, options) in enumerate(starts, 1):
        # The one-time entry without the key file, then off and on again.
        # (The entry exists only while a password change waits for its proof.)
        guest(f"echo '{{\"state\": \"pending-proof\"}}' > {vm.CHANGE}; chmod 0600 {vm.CHANGE}; "
              "/usr/lib/flint/boot-once flint-check", timeout=180)
        boot = sv.boot_id()
        guest("sync; systemd-run --quiet --on-active=1 systemctl poweroff")
        sv.wait_off(180 * vm.SLOW)
        begun = time.monotonic()
        sv.start(sv.IMAGE, keep=True, options=options)
        before = len(vm.problems)
        if not vm.wait_prompt(boot, 90):
            note(f"start {number} ({kind}) didn't ask for a password")
            continue
        took = time.monotonic() - begun
        vm.screenshot(f"prompt-{number:02d}-{kind}")
        if len(vm.problems) == before:
            good += 1
            times.append(took)
        print(f"start {number} ({kind}): {'the box' if len(vm.problems) == before else 'NO BOX'} "
              f"after {took:.0f} s", flush=True)
        # A wrong password first (owner's report 2026-12-13): the box must come back,
        # and the PC must not restart. (Written 2026-12-13, not run yet.)
        firmware = sv.firmware_starts()
        vm.keys(vm.us_keys(f"not it {number}"))
        time.sleep(2)               # (the box goes away as soon as Enter is pressed)
        end = time.monotonic() + 30 * vm.SLOW
        while time.monotonic() < end and not vm.prompt_shown():
            time.sleep(1)
        vm.screenshot(f"prompt-{number:02d}-after-wrong")
        if sv.firmware_starts() != firmware:
            raise VMError(f"start {number} ({kind}): a wrong password restarted the PC")
        if not vm.prompt_shown():
            note(f"start {number} ({kind}): no password box after a wrong password")
        vm.keys(vm.us_keys(PASSWORD))
        if not vm.wait_up(boot, 240 * vm.SLOW):
            vm.screenshot(f"prompt-{number:02d}-stuck")
            raise VMError(f"start {number} ({kind}): the password doesn't start Flint")
        vm.wait_desktop()
    late = limits.over("start_to_prompt_s", max(times)) if times else "no start had a password box"
    if late:
        note(late)
except (VMError, OSError, ValueError) as e:
    vm.screenshot("prompt-stopped")
    note(f"{type(e).__name__}: {e}")
finally:
    sv.clean_up()
vm.finish(f"the password box was drawn in all {good} starts, after {max(times, default=0):.0f} s at most")
