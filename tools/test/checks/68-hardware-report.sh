#!/bin/bash
# "Save a hardware report" (decisions M5): the Start menu entry exists; the
# report is written to Documents as the user, private to them, with no
# network addresses, IDs, serial numbers, or user or computer names in it.
# smoke-timeout: 150
. "$FLINT_REPO/tools/test/lib/common.sh"

desk=/usr/share/applications/flint-hw-report.desktop
[ -f "$desk" ] || fail "no Start menu entry $desk"
desktop-file-validate "$desk" 2>&1 || true
uid=$(id -u "$FLINT_USER")
out=$(sudo -u "$FLINT_USER" XDG_RUNTIME_DIR=/run/user/$uid \
      DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$uid/bus /usr/lib/flint/hw-report | tail -n1)
echo "report: $out"
[ -f "$out" ] || fail "no report file written"
trap 'rm -f "$out"' EXIT
home=$(getent passwd "$FLINT_USER" | cut -d: -f6)
[[ "$out" == "$home"/*/"Flint hardware report "*.txt ]] || fail "report not in the user's Documents: $out"
[ "$(stat -c '%U %a' "$out")" = "$FLINT_USER 600" ] || fail "report is not private to the user: $(stat -c '%U %a' "$out")"
wc -l "$out"
for section in Computer "PCI devices" "USB devices" Disks "Warnings since start-up"; do
    grep -q "===== $section =====" "$out" || fail "report has no '$section' section"
done
leaks=$(grep -nE '([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-|\b([0-9]{1,3}\.){3}[0-9]{1,3}\b' "$out" | grep -v 'XX:XX' | head)
[ -z "$leaks" ] || { echo "$leaks"; fail "the report contains addresses or IDs"; }
grep -nw "$FLINT_USER" "$out" | head -3 && fail "the report contains the user name"
grep -n 'flint-extra\|iSerial *[0-9]* [^<]' "$out" | head -3 | grep . && fail "the report contains serial numbers"
pass "report saved to Documents ($(wc -l < "$out") lines), private, no addresses, IDs, serials or names"
