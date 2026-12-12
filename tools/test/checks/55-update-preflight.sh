#!/bin/bash
# Before updates are installed at start-up: the checks, and postponing
# (packages/flint-updates, update-preflight and update-rearm;
# updates-and-recovery.md §3, tests UP-5, UP-7, UP-8, UP-17).
# smoke-timeout: 900
. "$FLINT_REPO/tools/test/lib/common.sh"
. "$FLINT_REPO/tools/test/lib/test-update.sh"

[ ! -e /var/lib/flint/handover/active ] || skip "first setup isn't finished; updates wait for it"
problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }
trap test_update_cleanup EXIT

# ---- How it's switched on -------------------------------------------------------------
unit=packagekit-offline-update.service
show() { systemctl show -P "$1" "$unit"; }
[[ $(show ExecStartPre) == *update-preflight* ]] || note "the checks don't run before the update"
[[ $(show ExecStopPost) == *update-finish* ]] || note "update-finish doesn't run after the update"
[ "$(show FailureAction)" = none ] || note "systemd still restarts the PC when an update fails"
[ "$(show TimeoutStopUSec)" = infinity ] || note "update-finish can be cut off after $(show TimeoutStopUSec)"
grep -A9 '^\[Software\]' /etc/xdg/discoverrc | grep -qxF 'UseOfflineUpdates[$i]=true' \
    || note "the App Store isn't set to install updates at restart"
[ "$(apt-config shell p DPkg::Path)" = "p='/usr/lib/flint/dpkg-path:/usr/sbin:/usr/bin:/sbin:/bin'" ] \
    || note "apt doesn't use Flint's search path"
PATH=/usr/lib/flint/dpkg-path:$PATH mokutil --sb-state | grep -q "doesn't support Secure Boot" \
    || note "this PC's Secure Boot list could stop an update"

# ---- The marker around every installation -----------------------------------------------
test_update_setup > /tmp/flint-up.log 2>&1 || { cat /tmp/flint-up.log; fail "the test app could not be set up"; }
pre=$(apt-config dump --format '%v%n' DPkg::Pre-Invoke | grep -c dpkg-running)
[ "$pre" = 1 ] || note "apt doesn't set the marker before dpkg"
apt-get install -y -q --reinstall "$TU_NAME=1.0" > /tmp/flint-up.log 2>&1 || { tail -n 5 /tmp/flint-up.log; note "apt-get install failed"; }
[ ! -e "$TU_UPD/dpkg-running" ] || note "the marker stays after a good installation"

# ---- Postponing: a low battery ---------------------------------------------------------------
test_update_prepare
echo "20 discharging" > /etc/flint/test-battery
/usr/lib/flint/update-preflight; status=$?
[ "$status" = 75 ] || note "low battery: exit status $status, not 75"
[ ! -L /system-update ] || note "low battery: the PC would start the update again and again"
[ -e "$TU_UPD/rearm" ] || note "low battery: the updates aren't offered again"
grep -q '"id": "U-4"' "$TU_UPD/notices/U-4.json" 2>/dev/null || note "low battery: no notice U-4"
python3 -m json.tool "$TU_UPD/notices/U-4.json" > /dev/null || note "U-4.json isn't valid"
[ "$(cat "$TU_UPD/after")" = reboot ] || note "what to do afterwards wasn't saved"
[ ! -e "$TU_PK/offline-update-action" ] || note "PackageKit would restart the PC by itself"

# Offered again, even after PackageKit forgot the list.
rm -f /var/lib/PackageKit/prepared-update
/usr/lib/flint/update-rearm || note "update-rearm failed"
[ "$(readlink /system-update)" = "$TU_PK/prepared-update" ] || note "the updates aren't offered again"
grep -q "$TU_NAME;2.0;all;" "$TU_PK/prepared-update" || note "the list of updates is gone"
[ "$(cat "$TU_PK/offline-update-action")" = reboot ] || note "no action for the next restart"
[ ! -e "$TU_UPD/rearm" ] || note "update-rearm would run at every start"
pkcon offline-get-prepared 2>&1 | grep -q "$TU_NAME" || note "PackageKit doesn't see the prepared update"

# ---- Plugged in: everything is fine, with an undo copy ------------------------------------------
echo "20 charging" > /etc/flint/test-battery
before=$(/usr/lib/flint/undo-copies newest | cut -d' ' -f1)
/usr/lib/flint/update-preflight; status=$?
[ "$status" = 0 ] || note "charging: exit status $status, not 0"
[ "$(cat /run/flint/update-state)" = ready ] || note "update-finish wouldn't know that the checks passed"
[ -L /system-update ] || note "PackageKit needs /system-update to install"
after=$(/usr/lib/flint/undo-copies newest | cut -d' ' -f1)
echo "undo copy: ${before:-none} -> ${after:-none}"
if [ -n "$after" ] && [ "$after" != "$before" ]; then
    apt-config dump DPkg::Options | grep -q force-unsafe-io || note "the fast way of writing isn't on"
    [ -e "$TU_UPD/fast" ] || note "the fast way of writing left no note for the repair"
    grep -qx "$TU_NAME 2.0 all" "$TU_UPD/check-list" || note "the repair wouldn't know what to check"
    # Not a copy to keep; tidy then removes its note, too.
    btrfs subvolume delete "/.snapshots/updates/$after" > /dev/null
    /usr/lib/flint/undo-copies tidy
elif [ ! -e /run/flint/no-undo-copy ]; then
    note "neither an undo copy nor a note that there is none"
fi

# ---- The list of what to check can't be saved: no fast writing ------------------------------------------
rm -f "$TU_UPD/fast" "$TU_UPD/check-list" /etc/apt/apt.conf.d/95flint-fast
test_update_prepare
mkdir "$TU_UPD/check-list.new"          # (stands in for a full stick)
/usr/lib/flint/update-preflight; status=$?
[ "$status" = 0 ] || note "list not saved: exit status $status, not 0"
[ ! -e "$TU_UPD/fast" ] && [ ! -e /etc/apt/apt.conf.d/95flint-fast ] \
    || note "fast writing is on although the list of what to check couldn't be saved"
rmdir "$TU_UPD/check-list.new"
extra=$(/usr/lib/flint/undo-copies newest | cut -d' ' -f1)
if [ -n "$extra" ] && [ "$extra" != "$before" ]; then
    btrfs subvolume delete "/.snapshots/updates/$extra" > /dev/null
    /usr/lib/flint/undo-copies tidy
fi

# ---- A start-up area that is full (UP-5) -------------------------------------------------------------
rm -f /etc/flint/test-battery /var/lib/flint/updates/fast /etc/apt/apt.conf.d/95flint-fast
room=$(( $(df -B1 --output=avail /boot | tail -n 1) - 150 * 1048576 ))
if [ "$room" -gt 0 ] && fallocate -l "$room" /boot/flint-test-fill; then
    test_update_prepare
    /usr/lib/flint/update-preflight; status=$?
    [ "$status" = 75 ] && [ -e "$TU_UPD/notices/U-6.json" ] || note "full /boot: exit status $status, or no notice U-6"
fi
rm -f /boot/flint-test-fill

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "updates wait for the charger and for room, are offered again, and start with an undo copy"
