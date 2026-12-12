#!/bin/bash
# An installation that was cut off is finished by itself at the next start,
# without the internet (packages/flint-updates, update-repair;
# updates-and-recovery.md §6, tests UP-2 and UP-4; what a power cut leaves
# behind is made by hand here).
# smoke-timeout: 900
. "$FLINT_REPO/tools/test/lib/common.sh"
. "$FLINT_REPO/tools/test/lib/test-update.sh"

problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }
trap test_update_cleanup EXIT
repair() { /usr/lib/flint/update-repair --boot > /tmp/flint-repair.log 2>&1; }
show_log() { tail -n 15 /tmp/flint-repair.log; }
deb2=/var/cache/apt/archives/${TU_NAME}_2.0_all.deb

test_update_setup > /tmp/flint-up.log 2>&1 || { cat /tmp/flint-up.log; fail "the test app could not be set up"; }

# ---- Nothing to repair: nothing happens, at once -----------------------------------------
rm -f /var/lib/flint/updates/dpkg-running /var/lib/flint/updates/fast \
      /var/lib/flint/updates/repair-online /var/lib/PackageKit/offline-update-competed
start=$(date +%s%N)
repair || note "nothing to repair, but exit status not 0"
echo "nothing to repair: $(( ($(date +%s%N) - start) / 1000000 )) ms"
[ ! -s /tmp/flint-repair.log ] || { show_log; note "it did something although there was nothing to repair"; }

# ---- Unpacked, but never configured ---------------------------------------------------------
dpkg --unpack "$deb2" > /dev/null 2>&1
touch "$TU_UPD/dpkg-running"
[ -n "$(dpkg --audit)" ] || note "the test left nothing to repair"
repair || { show_log; note "the repair of an unpacked app failed"; }
[ "$(test_update_version)" = 2.0 ] || note "unpacked: version $(test_update_version) instead of 2.0"
[ -z "$(dpkg --audit)" ] || note "dpkg still has unfinished work"
[ ! -e "$TU_UPD/dpkg-running" ] || note "the marker is still there: it would repair at every start"
grep -q '"U-1"' "$TU_UPD/notices/U-1.json" 2>/dev/null || note "no notice U-1"

# ---- "Installed", but a file never reached the stick (the fast way of writing) ---------------------
cp "$TU_REPO/${deb2##*/}" "$deb2"
test_update_prepare; rm -f /system-update
echo "$TU_NAME 2.0 all" > "$TU_UPD/check-list"     # (the list of updates itself is gone)
rm -f "$TU_UPD/prepared-update"
touch "$TU_UPD/fast"
printf 'DPkg::Options { "--force-unsafe-io"; };\n' > /etc/apt/apt.conf.d/95flint-fast
: > "$TU_FILE"
repair || { show_log; note "the repair of an empty file failed"; }
[ "$(cat "$TU_FILE")" = "data of version 2.0" ] || note "an empty file was not repaired"
[ ! -e "$TU_UPD/fast" ] && [ ! -e /etc/apt/apt.conf.d/95flint-fast ] || note "the fast way of writing is still on"
[ ! -e "$TU_UPD/check-list" ] || note "the list of what to check is still there"

# ---- The same, and the list of what to check is gone as well --------------------------------------------------
cp "$TU_REPO/${deb2##*/}" "$deb2"
touch "$TU_UPD/fast"
sleep 1
dpkg -i "$TU_REPO/${deb2##*/}" > /dev/null 2>&1
: > "$TU_FILE"
repair || { show_log; note "the repair without a list failed"; }
[ "$(cat "$TU_FILE")" = "data of version 2.0" ] || note "without a list, an empty file was not repaired"

# ---- Cut off before anything was installed: offered again -----------------------------------------------
dpkg -i "$TU_REPO/${TU_NAME}_1.0_all.deb" > /dev/null 2>&1
cp "$TU_REPO/${deb2##*/}" "$deb2"
rm -f /var/lib/flint/updates/notices/U-1.json
test_update_prepare; rm -f /system-update
cp "$TU_PK/prepared-update" "$TU_UPD/prepared-update"
printf '[PackageKit Offline Update Results]\nSuccess=false\nErrorCode=transaction-cancelled\nErrorDetails=The transaction did not complete\n' \
    > "$TU_PK/offline-update-competed"
repair || { show_log; note "the repair after an early cut failed"; }
[ -e "$TU_UPD/rearm" ] || note "updates that were never installed aren't offered again"
[ ! -e "$TU_PK/offline-update-competed" ] || note "Plasma would report a failed update"
[ ! -e "$TU_UPD/notices/U-1.json" ] || note "it says 'everything is up to date' although it isn't"
/usr/lib/flint/update-rearm
[ -L /system-update ] || note "update-rearm didn't offer the updates"

# ---- The download is gone, too: needs the internet, and says so ----------------------------------------------
rm -f /system-update /var/lib/flint/updates/rearm
dpkg -i "$TU_REPO/${TU_NAME}_2.0_all.deb" > /dev/null 2>&1
echo "$TU_NAME 2.0 all" > "$TU_UPD/check-list"
rm -f /var/cache/apt/archives/flint-update-test_2.0_all.deb
touch "$TU_UPD/fast"
: > "$TU_FILE"
repair && note "an app that can't be repaired counts as repaired"
[ -e "$TU_UPD/repair-online" ] && [ -e "$TU_UPD/notices/U-2.json" ] || note "no repair with the internet, or no notice U-2"

# ---- Other updates must not be installed over it, nor make it forgotten -----------------------------------------
test_update_prepare
printf '[update]\nprepared_ids=flint-other;1.0;all;flint-test\n' > "$TU_PK/prepared-update"
echo "20 charging" > /etc/flint/test-battery
/usr/lib/flint/update-preflight; status=$?
[ "$status" = 75 ] || note "other updates would be installed while a repair is still owed (exit status $status)"
[ -e "$TU_UPD/rearm" ] || note "the other updates are not offered again"
repair          # (the next start, without the internet)
[ -e "$TU_UPD/fast" ] && grep -qx "$TU_NAME 2.0 all" "$TU_UPD/check-list" \
    || note "a second update made Flint forget what has to be repaired"
[ ! -s "$TU_FILE" ] || note "the test's damaged file isn't damaged any more"
rm -f /system-update "$TU_UPD/rearm" /etc/flint/test-battery

# With the internet again (here: the test's own source).
/usr/lib/flint/update-repair --online > /tmp/flint-repair.log 2>&1 || { show_log; note "the repair with the internet failed"; }
[ "$(cat "$TU_FILE")" = "data of version 2.0" ] || note "the damaged app was not repaired with the internet"
for f in fast check-list repair-online; do
    [ ! -e "$TU_UPD/$f" ] || note "$f is still there after the repair"
done

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "half-installed and damaged apps are repaired at start-up; updates that were never installed are offered again; others wait until a repair is done"
