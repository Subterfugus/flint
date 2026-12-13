#!/bin/bash
# Stick health runs (CK-H2 scheduling part, CK-H5 marker part): the hourly
# stick check, the emergency space, the "not shut down properly" marker and
# the per-user notifier are on; the stick check finds the stick's USB port
# and does not start the monthly check on a fresh stick; the signed-in user
# may give back the emergency space (and nothing else).
. "$FLINT_REPO/tools/test/lib/common.sh"

for u in flint-scrub.timer flint-space-reserve.service flint-session-marker.service; do
    echo "$u: $(systemctl is-enabled $u)"
    [ "$(systemctl is-enabled $u)" = enabled ] || fail "$u is not enabled"
done
systemctl is-active --quiet flint-scrub.timer || fail "flint-scrub.timer is not running"
systemctl is-active --quiet flint-session-marker.service || fail "flint-session-marker.service did not run"
[ -e /var/lib/flint/session-running ] || fail "no /var/lib/flint/session-running marker"

uid=$(id -u "$FLINT_USER")
as_user() { sudo -u "$FLINT_USER" XDG_RUNTIME_DIR=/run/user/$uid DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$uid/bus "$@"; }
echo "user timer: $(as_user systemctl --user is-enabled flint-health.timer) $(as_user systemctl --user is-active flint-health.timer)"
as_user systemctl --user is-active --quiet flint-health.timer || fail "flint-health.timer is not running for $FLINT_USER"

# The stick check: USB port found, no monthly check on a fresh stick.
out=$(/usr/lib/flint/stick-check --dry-run 2>&1); echo "$out"
grep -q '^usb resets: port [0-9]' <<< "$out" || fail "stick-check didn't find the stick's USB port"
grep -q '^monthly check: not now (last check 0 days ago' <<< "$out" \
    || fail "stick-check would start the monthly check on a fresh stick"

# The monthly check itself, on a stick where it is due and was cut short before:
# never faster than 10 MB/s (also when it carries on), a wireless mouse's battery
# doesn't keep it from running, and shutdown and sleep can stop it.
python3 - <<'EOF' || fail "the monthly check wouldn't run as it should"
import importlib.machinery, importlib.util, sys
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("stick_check", "/usr/lib/flint/stick-check")
check = importlib.util.module_from_spec(importlib.util.spec_from_loader("stick_check", loader))
loader.exec_module(check)
for resume in (False, True):
    command = check.scrub_command(resume)
    print(*command)
    assert command[-2:] == ["--limit", "10M"], "no speed limit"
real = check.run
asked = []
def pretend(*cmd, **kw):
    asked.append(cmd[0])
    return check.subprocess.CompletedProcess(cmd, pretend.answer, "", "")
check.run = pretend
for pretend.answer, mains in ((0, True), (1, False), (127, True)):
    assert check.on_mains() is mains, f"systemd-ac-power {pretend.answer}"
assert set(asked) == {"systemd-ac-power"}
EOF
type=$(systemctl show -P Type flint-scrub.service)
[ "$type" = exec ] || fail "flint-scrub.service is Type=$type: shutting down would wait for the monthly check"
grep -qw sleep.target <<< "$(systemctl show -P Conflicts flint-scrub.service)" \
    || fail "the PC can't go to sleep while the monthly check runs"

# Emergency space: present when there was room at start-up.
free_kib=$(df --output=avail -k / | tail -n1 | tr -d ' ')
if [ -e /.snapshots/flint-space-reserve ]; then
    alloc=$(du -k /.snapshots/flint-space-reserve | cut -f1)
    echo "emergency space: $alloc KiB set aside"
    [ "$alloc" -ge $((1024 * 1024)) ] || fail "emergency space is only $alloc KiB"
    reserve="1 GiB emergency space set aside"
else
    echo "no emergency space; free now: $free_kib KiB (it is set aside only with more than 4 GiB free)"
    [ "$free_kib" -lt $((5 * 1024 * 1024)) ] || fail "more than 5 GiB free but no emergency space"
    reserve="no emergency space ($((free_kib >> 20)) GiB free, too little)"
fi

# polkit: the user may start the release service, but not other units.
pid=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n1)
pkcheck --action-id org.freedesktop.systemd1.manage-units --process "$pid" \
    --detail unit flint-space-reserve-release.service --detail verb start \
    || fail "the user can't give back the emergency space"
pkcheck --action-id org.freedesktop.systemd1.manage-units --process "$pid" \
    --detail unit flint-unplugd.service --detail verb stop 2>/dev/null \
    && fail "the user may stop other services without a password"

# The notifier runs cleanly as the user on the real system.
as_user /usr/lib/flint/flint-health --dry-run || fail "flint-health failed"
pass "stick check, session marker, notifier on; fresh stick not scrubbed; $reserve"
