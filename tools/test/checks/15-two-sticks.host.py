#!/usr/bin/env python3
# smoke-timeout: 7200
# smoke-stage: 2 two sticks from a release image through first setup (about 30 minutes)
"""Runs on the BUILD PC, after the VM has stopped; starts its own VMs (about 30
minutes; only in "uefi" and "bios" mode).

Two sticks made from the same image, in the same PC (first-boot-handover.md
§4.2 step 3a; tests HO-17, HO-18). Both begin with the same IDs. Setup gives
each its own, so that a start never mixes them up:
  1. set up the first stick while the second, still fresh, is plugged in
  2. set up the second while the first, finished, is plugged in. On the way: a
     start-up menu without the entry for the password check must stop setup
     with an error, not restart the PC
  3. both finished: start from each, with the other one plugged in
After every start, /, /boot and the EFI partition must be one stick's."""
import os
import sys

sys.path.insert(0, os.path.join(os.environ["FLINT_DIR"], "tools", "test", "lib"))
import setup_vm as sv
import unlock_vm as vm
from setup_vm import ask, wait_for
from unlock_vm import MODE, VMError, guest, note

SIZE = 24
PASSWORDS = ("marble tulip 31 cargo", "copper violin 44 meadow")


def missing_entry():
    """HO-18: without its entry in the menu, the check can't be started."""
    guest("chmod a-x /etc/grub.d/05_flint")
    problem = ask("PrepareCheck", "ay", PASSWORDS[1], wait=900)
    if problem not in ("start-entry", "start-files"):
        note(f"a menu without the check's entry: '{problem}'")
    now = sv.wait_engine("after a menu without the check's entry")
    if now["Phase"] not in ("preparing", "proof-failed") or now["Job"]:
        note(f"after a menu without the check's entry: {now}")
    if guest("grub-editenv /boot/grub/grubenv list | grep next_entry=. || true"):
        note("the next start is still set to the missing entry")
    guest("chmod a+x /etc/grub.d/05_flint")


def set_up(image, other, number, name):
    """The whole of setup, as short as possible. Returns the finished disk."""
    password = PASSWORDS[number]
    sv.start(image, other=other)
    sv.vmctl.agent_wait(MODE, 240)
    # With two fresh sticks, either can be the one that was unlocked: they are
    # the same in every respect. Setup then works on the one it runs from, and
    # the next start, from the first stick, finds only one with the old IDs.
    for attempt in (1, 2):
        now = sv.wait_engine(f"{name}: the first start")
        if now["Phase"] != "factory":
            raise VMError(f"{name}: the first start: {now}")
        sv.choose("en_US.UTF-8", "us", "")
        if number == 1:
            missing_entry()
        on_other = sv.vmctl.agent_run(MODE, "lsblk -n -s -l -o SERIAL \"$(findmnt -n -v -o SOURCE /)\" "
                                      "| grep -q flint-extra1", timeout=30)[0] == 0
        print(f"{name}: setup runs on the {'second' if on_other else 'first'} stick", flush=True)
        boot = sv.check_password(password)
        if not on_other:
            break
        if attempt == 2 or not vm.wait_up(boot, 90):
            raise VMError(f"{name}: setup on the other stick, and then no start from the first one")
    sv.type_password(f"{name}-check", boot, vm.us_keys(password))
    now = sv.wait_engine(f"{name}: after the check")
    if now["UnlockedBy"] != "password":
        note(f"{name}: after the check: {now}")
    sv.mine()
    wait_for(lambda p: p["Phase"] == "grown" and not p["Job"], 5400, f"{name}: securing")
    problem = ask("SetPersonal", "a{sv}", {"full_name": f"Stick {number + 1}", "user_name": f"stick{number + 1}",
                                           "timezone": "Europe/Berlin", "look": "dark"})
    boot = sv.boot_id()
    problem = problem or ask("Finish")
    if problem:
        raise VMError(f"{name}: the end of setup: {problem}")
    sv.wait_gone(boot, 300, f"{name}: finishing")
    sv.type_password(f"{name}-desktop", boot, vm.us_keys(password))
    check(number, name)
    guest("for i in $(seq 600); do grep -qx phase=done /var/lib/flint/handover/state && exit 0; sleep 1; done; "
          "echo 'tidying up after setup takes too long'; exit 1", timeout=620)
    sv.mine()
    guest("systemd-run --quiet --on-active=1 systemctl poweroff")
    sv.wait_off(180)
    return sv.keep_disk(name)


def check(number, name):
    vm.wait_desktop()
    sv.mine()
    user = guest("cat /var/lib/flint/user")
    if user != f"stick{number + 1}":
        note(f"{name}: this is the stick of {user}")


if MODE not in ("uefi", "bios"):
    print("only run for uefi and bios")
    sys.exit(77)
try:
    fresh = sv.factory_image(SIZE)
    first = set_up(fresh, fresh, 0, "first")
    second = set_up(fresh, first, 1, "second")
    for number, (stick, other) in enumerate(((first, second), (second, first))):
        name = f"both-finished-{number + 1}"
        sv.start(stick, other=other)
        sv.type_password(name, "", vm.us_keys(PASSWORDS[number]))
        check(number, name)
        sv.power_cut()
except (VMError, ValueError, IndexError, KeyError, TypeError, OSError) as e:
    vm.screenshot("two-sticks-stopped")
    note(f"{type(e).__name__}: {e}")
finally:
    sv.clean_up()
vm.finish("two sticks from one image: each set up and started next to the other, never mixed up; "
          "a missing menu entry stops setup with an error")
