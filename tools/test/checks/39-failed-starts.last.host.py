#!/usr/bin/env python3
# smoke-timeout: 1500
"""Runs on the BUILD PC while the VM is still running. It restarts the VM five
times and leaves it running for the checks after it.

Starts that go wrong (packages/flint-boot; updates-and-recovery.md §7.3 and
§7.4, decisions D5 and M3; tests UP-20 and HW-T2):
  1. Two starts are cut off before they count as good. The third must use the
     previous kernel (here a copy of the same one under an older name) by itself,
     and Flint must stay with it and say so.
  2. The sign-in screen is gone: Flint must restart by itself with basic
     graphics, reach the desktop, and go back to normal when told to."""
import os
import sys

sys.path.insert(0, os.path.join(os.environ["FLINT_DIR"], "tools", "test", "lib"))
import unlock_vm as vm  # noqa: E402

OLD = "0.0.1-flint-test"


def cut_off():
    """The reset button. Returns the ID of the start that it ended."""
    boot = vm.guest("sync; cat /proc/sys/kernel/random/boot_id")
    vm.vmctl.qmp(vm.MODE, "system_reset")
    return boot


def up(boot, what, seconds=240):
    if not vm.wait_up(boot, seconds):
        vm.screenshot("failed-starts-stuck")
        raise vm.VMError(f"{what} never came up (see failed-starts-stuck.png)")


def options():
    return vm.guest("cat /proc/cmdline").split()


def grub_value(name):
    """Debian's grub-common.service writes this file anew a few seconds into each
    start, and it's empty for a moment then ("invalid environment block"): a read
    that fails says nothing, so read again. No good read at all is an error."""
    return vm.guest(f"""for i in 1 2 3 4 5; do
    list=$(grub-editenv /boot/grub/grubenv list) && {{ sed -n 's/^{name}=//p' <<< "$list"; exit 0; }}
    sleep 1
done
echo "grubenv can't be read"; exit 1""")


try:
    # ---- 1. A kernel that doesn't start ----------------------------------------------------
    vm.guest(f"""set -e
kver=$(uname -r)
systemctl stop flint-boot-ok.service flint-graphics-watchdog.service
# The next starts are cut off after the desktop is up, which would be a good start
# for Flint: it isn't looking.
systemctl disable --quiet flint-boot-ok.service
cp /boot/vmlinuz-$kver /boot/vmlinuz-{OLD}
cp /boot/initrd.img-$kver /boot/initrd.img-{OLD}
# An older kernel that is installed has its drivers. (Without them it counts as
# an undone one, which update-grub leaves out of the menu on purpose.)
mkdir -p /lib/modules/{OLD}/kernel
echo {OLD} > /var/lib/flint/kernel-ok
grub-editenv /boot/grub/grubenv unset flint_tries
update-grub 2>&1 | tail -n 3
grep -q -- '--id flint-previous ' /boot/grub/grub.cfg
sync""", timeout=180)
    up(vm.restart(), "the first start")
    if grub_value("flint_tries") != "1":
        vm.note("GRUB didn't count the first start")
    up(cut_off(), "the second start")
    if grub_value("flint_tries") != "2" or "flint.fallback=1" in options():
        vm.note("GRUB didn't count the second start, or gave up too early")
    up(cut_off(), "the third start")
    if "flint.fallback=1" not in options():
        vm.note("the third start didn't use the previous kernel")
    else:
        vm.wait_desktop()
        vm.guest("FLINT_BOOT_OK_AFTER=10 /usr/lib/flint/boot-ok", timeout=180)
        if grub_value("saved_entry") != "flint-previous":
            vm.note("Flint doesn't stay with the previous kernel")
        if vm.guest("cat /var/lib/flint/updates/notices/U-15.json 2>/dev/null || true") == "":
            vm.note("no notice (U-15) about the previous kernel")
    vm.guest(f"""systemctl enable --quiet flint-boot-ok.service
grub-editenv /boot/grub/grubenv unset saved_entry
grub-editenv /boot/grub/grubenv unset flint_tries
rm -f /boot/vmlinuz-{OLD} /boot/initrd.img-{OLD} /var/lib/flint/updates/notices/U-15.json
rm -rf /lib/modules/{OLD}
uname -r > /var/lib/flint/kernel-ok
update-grub 2>&1 | tail -n 3""", timeout=180)

    # ---- 2. No picture -----------------------------------------------------------------------------
    boot = vm.guest("cat /proc/sys/kernel/random/boot_id")
    vm.guest("systemctl stop flint-graphics-watchdog.service display-manager.service; "
             "systemd-run --quiet --setenv=FLINT_GRAPHICS_LIMIT=20 /usr/lib/flint/graphics-watchdog", timeout=90)
    up(boot, "the start with basic graphics")
    vm.screenshot("basic-graphics")
    have = options()
    if "nomodeset" not in have or "flint.safegfx=1" not in have:
        vm.note("the restart didn't use basic graphics")
    vm.wait_desktop()
    vm.guest("for i in {1..12}; do systemctl -q is-active flint-graphics-watchdog.service || break; sleep 5; done; "
             "journalctl -b -u flint-graphics-watchdog.service -o cat --no-pager | tail -n 3")
    # No graphics driver then, so the desktop must have come up on X11 (basic-session).
    vm.guest("for i in {1..30}; do pgrep -x plasmashell > /dev/null && break; sleep 3; done; "
             "ls /dev/dri 2>&1; pgrep -a 'kwin|plasmashell'; pgrep -x plasmashell > /dev/null "
             "|| echo 'no desktop with basic graphics'", timeout=120)
    if vm.guest("pgrep -x plasmashell || true") == "":
        vm.note("with basic graphics, signing in doesn't lead to a desktop")
    if vm.guest("for i in {1..20}; do pgrep -f 'notify-send.*basic graphics' && break; sleep 3; done || true", timeout=90) == "":
        vm.note("nobody is told about basic graphics")
    vm.screenshot("basic-graphics-desktop")
    vm.guest("/usr/lib/flint/pc-graphics forget")
    up(vm.restart(), "the start after that")
    if "nomodeset" in options():
        vm.note("basic graphics stays although it was told to go")
    vm.wait_desktop()
    if vm.guest("for i in {1..30}; do pgrep -x kwin_wayland && break; sleep 2; done", timeout=90) == "":
        vm.note("the desktop isn't back on Wayland after basic graphics")
except vm.VMError as e:
    vm.note(str(e))

vm.finish("two failed starts lead to the previous kernel; no picture leads to basic graphics; both can be left again")
