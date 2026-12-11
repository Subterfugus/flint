#!/bin/bash
# flint-unplugd (packages/flint-unplugd) is running and armed: it found the USB
# stick that holds / and will really power off when it is pulled (no test
# mode). The real pull is the last thing the smoke test does:
# 99-pull-stick.last.host.py.
. "$FLINT_REPO/tools/test/lib/common.sh"

state=$(systemctl is-active flint-unplugd)
echo "flint-unplugd: $state ($(systemctl is-enabled flint-unplugd 2>&1))"
[ "$state" = active ] || fail "flint-unplugd is $state, not active"

echo "=== flint-unplugd --check"
out=$(/usr/sbin/flint-unplugd --check 2>&1); rc=$?
echo "$out"; echo "(exit $rc)"
[ "$rc" -eq 0 ] || fail "flint-unplugd --check exit $rc: / is not seen on a USB device"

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

pass "active, armed (not test mode), locked in RAM; --check: $(tail -n 1 <<< "$out")"
