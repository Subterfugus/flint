#!/bin/bash
# flint-unplugd (packages/flint-unplugd) is running and armed: it found the USB
# stick that holds /, will really act when it is pulled (no test mode), and can
# then wipe the stick's key, clear memory and take over the screen. The real tests: 51 to 54, and the pull itself, 99-pull-stick.last.host.py.
. "$FLINT_REPO/tools/test/lib/common.sh"

state=$(systemctl is-active flint-unplugd)
echo "flint-unplugd: $state ($(systemctl is-enabled flint-unplugd 2>&1))"
[ "$state" = active ] || fail "flint-unplugd is $state, not active"

echo "=== flint-unplugd --check"
out=$(/usr/sbin/flint-unplugd --check 2>&1); rc=$?
echo "$out"; echo "(exit $rc)"
case $rc in
    0) ;;
    4) fail "flint-unplugd --check: the stick looks like another one than the one Flint started from" ;;
    *) fail "flint-unplugd --check exit $rc: / is not seen on a USB device" ;;
esac
grep -q '^flint-unplugd: check after sleep: ' <<< "$out" \
    || fail "it can't check after sleep that the stick is still the same one"

# What it needs to clear memory after a pull.
grep -q "a pull forgets the stick's key: yes; clears memory: yes" <<< "$out" \
    || fail "a pull would not clear everything (see its notes above)"
grep -q "can't open" <<< "$out" && fail "it can't open something it needs (see above)"
grep -qw 'watchdog.stop_on_reboot=0' /proc/cmdline \
    || fail "the kernel would stop the PC's watchdog before switching off (watchdog.stop_on_reboot=0 is missing)"

# Test mode must be off: no option file, nothing on the kernel command line.
if [ -e /etc/default/flint-unplugd ]; then
    cat /etc/default/flint-unplugd
    fail "/etc/default/flint-unplugd exists (test-mode settings)"
fi
! grep -qw 'flint.unplugd=[a-z-]*' /proc/cmdline || fail "flint.unplugd= is on the kernel command line"

echo "=== this boot's log"
log=$(journalctl -u flint-unplugd -b --no-pager -o cat); echo "$log"
armed=$(grep 'watching for the stick to be pulled out' <<< "$log" | tail -n 1)
[ -n "$armed" ] || fail "its log never says it is watching the stick"
[[ "$armed" != *"DRY RUN"* ]] || fail "it runs in test mode (DRY RUN)"

# Locked into RAM (it must never read the stick after a pull).
pid=$(systemctl show -p MainPID --value flint-unplugd)
grep -E '^Vm(Lck|RSS):' "/proc/$pid/status"
lck=$(awk '/^VmLck:/ {print $2}' "/proc/$pid/status")
[ "${lck:-0}" -gt 0 ] || fail "it is not locked into RAM (VmLck 0)"

# It must see the same disks and programs as everybody else, or it would take
# away /tmp and /run only for itself. And it must have the rights it needs.
[ "$(readlink "/proc/$pid/ns/mnt")" = "$(readlink /proc/1/ns/mnt)" ] \
    || fail "it has its own view of the disks (a Protect... or Private... setting in its unit)"
caps=$(capsh --decode="$(awk '/^CapEff:/ {print $2}' "/proc/$pid/status")" 2>/dev/null); echo "rights: $caps"
open_files=$(find "/proc/$pid/fd" -type l -printf '%l\n' | sort -u); echo "open: $open_files"
for needed in /dev/mapper/control /sys/fs/cgroup/init.scope/cgroup.freeze /proc/sys/vm/drop_caches \
              /proc/sys/kernel/printk /proc/sysrq-trigger; do
    grep -qxF "$needed" <<< "$open_files" || fail "the running service doesn't have $needed open"
done

pass "active, armed (not test mode), locked in RAM; $(grep -m 1 ' is on disk ' <<< "$out")"
