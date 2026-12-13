#!/bin/bash
# While a person is signed in, Brave's profile (history, tabs, cookies) is in
# memory and reaches the stick in whole, regular saves (package flint-apps,
# /usr/lib/flint/brave-profile; decision D3 of trial 1):
#   - the service runs for the signed-in person, and its memory lies over
#     ~/.config/BraveSoftware/Brave-Origin and under /run (which flint-unplugd
#     empties when the stick is pulled);
#   - Brave works in it; a save ("systemctl reload") puts what it wrote on the
#     stick, under the mount, stops Brave for less than a second, and Brave
#     goes on;
#   - closing Brave saves by itself; a killed service starts again and goes on;
#   - when the service ends (sign-out, shut-down), the memory is gone and the
#     folder on the stick has everything;
#   - a save that was cut off after its rename is finished, one cut off before
#     it is thrown away.
# On a PC with under 5 GB (the VMs) the profile normally stays on the stick:
# the check sees that first, then lowers the limit for itself.
# smoke-timeout: 300
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }
[ -x /usr/bin/brave-origin-stable ] || skip "Brave isn't installed (smoke.py --apps off?)"
uid=$(id -u "$FLINT_USER"); home=$(getent passwd "$FLINT_USER" | cut -d: -f6)
unit=flint-brave-profile@$uid.service
folder=$home/.config/BraveSoftware/Brave-Origin
state=/run/flint/brave-profile/$uid.json
programs=/opt/brave.com/
shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" "$@"; }
says() { python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get(sys.argv[2], ""))' "$state" "$1" 2>/dev/null; }
brave_pids() {
    local p
    for p in $(pgrep -u "$FLINT_USER"); do
        case "$(readlink "/proc/$p/exe" 2>/dev/null)" in "$programs"*) echo "$p" ;; esac
    done
}
stop_brave() {
    local p; p=$(brave_pids); [ -z "$p" ] || kill $p 2>/dev/null
    for _ in $(seq 20); do [ -n "$(brave_pids)" ] || return 0; sleep 0.5; done
    p=$(brave_pids); [ -z "$p" ] || kill -9 $p 2>/dev/null
    sleep 1
}
until_true() {   # SECONDS COMMAND...
    local end=$((SECONDS + $1)); shift
    while [ "$SECONDS" -lt "$end" ]; do "$@" && return 0; sleep 1; done
    return 1
}
in_memory() { [ "$(says where)" = memory ]; }

# --- The service as it came with the session ------------------------------------------------
cat "$state" 2>/dev/null; echo
in_memory || [ -n "$(says why)" ] || note "$unit isn't there for $FLINT_USER"
[ "$(systemctl show -p Before --value "$unit" | grep -c "user@$uid.service")" = 1 ] \
    || note "$unit isn't ordered before the session: it would end, and save, before Brave does"
total=$(awk '/^MemTotal/ {print $2}' /proc/meminfo)
if [ "$total" -lt $((5 * 1024 * 1024)) ]; then
    in_memory && note "the profile is in memory although this PC has only $((total / 1024)) MB"
    case "$(says why)" in *"little memory"*) ;; *) note "no reason given for a PC with little memory: $(says why)" ;; esac
fi
stop_brave
conf=/run/systemd/system/flint-brave-profile@.service.d
cleanup() {
    stop_brave; umount /run/flint-test-home 2>/dev/null; rm -rf "$conf" /run/flint-test-home
    systemctl daemon-reload; systemctl restart "$unit"
}
trap cleanup EXIT
mkdir -p "$conf"
printf '[Service]\nEnvironment=FLINT_BRAVE_MIN_MEMORY=1000000000\n' > "$conf/check.conf"
systemctl daemon-reload
systemctl restart "$unit"
until_true 30 in_memory || { journalctl -b -u "$unit" --no-pager | tail -n 20; fail "the profile never came into memory ($(says why))"; }

# The stick's own folder, under the memory: a second look at /home without what is mounted in it.
mkdir -p /run/flint-test-home && mount --bind /home /run/flint-test-home && mount --make-private /run/flint-test-home
stick=/run/flint-test-home/${folder#/home/}
[ "$(stat -f -c %T "$folder")" = tmpfs ] || note "$folder isn't in memory ($(stat -f -c %T "$folder"))"
[ "$(stat -f -c %T "/run/flint/brave-profile/$uid")" = tmpfs ] || note "the memory isn't mounted under /run"
[ "$(stat -f -c %T "$stick")" = btrfs ] || note "the profile on the stick isn't visible under the memory"
[ "$(stat -c '%U %a' "$folder")" = "$FLINT_USER 700" ] || note "$folder: $(stat -c '%U %a' "$folder"), not $FLINT_USER 700"

# --- Brave at work, and a save ------------------------------------------------------------------
as_user systemd-run --user --scope --quiet /usr/bin/brave-origin-stable "file:///usr/share/doc/flint-apps/README.brave" \
    > /tmp/flint-brave78p.log 2>&1 < /dev/null &
until_true 60 test -s "$folder/Default/Preferences" || note "Brave wrote no settings into the folder in memory"
sleep 8
token=flint-check-$RANDOM
as_user sh -c "echo $token > '$folder/Default/flint-check'; mkdir -p '$folder/Default/GPUCache'; echo x > '$folder/Default/GPUCache/flint-check'"
[ ! -e "$stick/Default/flint-check" ] || note "what is written in memory is on the stick at once: not a copy in memory"
systemctl reload "$unit" || note "saving on request failed"
cat "$state"; echo
[ "$(cat "$stick/Default/flint-check" 2>/dev/null)" = "$token" ] || note "a save on request didn't reach the stick"
[ ! -e "$stick/Default/GPUCache/flint-check" ] || note "a cache is written to the stick"
[ -z "$(says error)" ] || note "the save says: $(says error)"
ms=$(says brave_stopped_ms); [ "${ms:-9999}" -lt 1000 ] || note "Brave was stopped for ${ms:-?} ms"
pids=$(brave_pids)
[ -n "$pids" ] || note "Brave didn't survive the save"
for p in $pids; do
    ! grep -q '^State:.*T' "/proc/$p/status" 2>/dev/null || { note "Brave is still stopped after the save"; break; }
done

# --- The service killed, Brave still open ---------------------------------------------------------
systemctl kill -s KILL "$unit"; sleep 4
systemctl -q is-active "$unit" && in_memory || note "the service didn't go on after being killed"
[ "$(cat "$folder/Default/flint-check")" = "$token" ] || note "the copy in memory was lost with the service"

# --- Brave closed: a save by itself -----------------------------------------------------------------
as_user sh -c "echo closed-$token > '$folder/Default/flint-check'"
stop_brave
saved() { [ "$(cat "$stick/Default/flint-check" 2>/dev/null)" = "closed-$token" ]; }
until_true 45 saved || note "closing Brave didn't save"

# --- The end of the session ----------------------------------------------------------------------------
as_user sh -c "echo end-$token > '$folder/Default/flint-check'; rm -f '$folder/Default/flint-gone'"
systemctl stop "$unit"
[ "$(stat -f -c %T "$folder")" = btrfs ] || note "the memory still lies over the folder after the service ended"
[ "$(cat "$folder/Default/flint-check" 2>/dev/null)" = "end-$token" ] || note "the last save is missing on the stick"
! findmnt -n "/run/flint/brave-profile/$uid" > /dev/null || note "the memory under /run stayed mounted"
[ -z "$(ls -A "$(dirname "$folder")" | grep '^\.Brave-Origin')" ] || note "a save left something behind: $(ls -A "$(dirname "$folder")" | xargs)"

# --- Cut off in the middle of a save --------------------------------------------------------------------
as_user python3 - "$(dirname "$folder")" <<'PY'
import json, os, sys
top = sys.argv[1]
os.mkdir(f"{top}/.Brave-Origin.saved"); os.mkdir(f"{top}/.Brave-Origin.saving")
open(f"{top}/.Brave-Origin.saved/1", "w").write("finished")
open(f"{top}/.Brave-Origin.saving/0", "w").write("half")
json.dump({"version": 1, "files": ["Default/moved-already", "Default/flint-check"], "dirs": [], "links": [],
           "delete": ["Default/flint-gone"]}, open(f"{top}/.Brave-Origin.saved/manifest", "w"))
PY
systemctl start "$unit"
until_true 30 in_memory || note "the profile didn't come back into memory after a cut"
[ "$(cat "$folder/Default/flint-check")" = finished ] || note "a save cut off while moving wasn't finished"
[ -z "$(ls -A "$(dirname "$stick")" | grep '^\.Brave-Origin')" ] || note "the cut-off save left something behind"
as_user rm -f "$folder/Default/flint-check"

journalctl -b -u "$unit" --no-pager -o cat | tail -n 15
[ ${#problems[@]} -eq 0 ] || fail "${#problems[@]} problem(s): $(IFS=';'; echo "${problems[*]:0:4}")"
pass "Brave's profile is in memory, saved on request, at Brave's end and at the service's end; a cut save is finished"
