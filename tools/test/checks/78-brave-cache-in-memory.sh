#!/bin/bash
# Brave Origin reads Flint's policy file (/etc/brave/policies/managed/
# flint.json, package flint-apps) and keeps its web cache in memory: after
# opening a web page, the cache is in /tmp/brave-cache-USER (/tmp is a
# tmpfs, i.e. RAM) and not on the stick in ~/.cache/BraveSoftware
# (decision G7, docs/design/clock-power-health.md CK-W1). Needs the VM's
# network for the page.
# smoke-timeout: 180
. "$FLINT_REPO/tools/test/lib/common.sh"

POLICY=/etc/brave/policies/managed/flint.json
python3 -m json.tool "$POLICY" || fail "$POLICY is not valid JSON"
python3 - "$POLICY" <<'PY' || fail "$POLICY lacks MetricsReportingEnabled=false or the DiskCacheDir/DiskCacheSize settings"
import json, sys
p = json.load(open(sys.argv[1]))
ok = (p.get("MetricsReportingEnabled") is False
      and p.get("DiskCacheDir") == "/tmp/brave-cache-${user_name}"
      and p.get("DiskCacheSize") == 268435456)
sys.exit(0 if ok else 1)
PY
fstype=$(findmnt -n -o FSTYPE /tmp)
echo "/tmp is $fstype"
[ "$fstype" = tmpfs ] || fail "/tmp is $fstype, not in memory (tmpfs)"

shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" "$@"; }
home=$(getent passwd "$FLINT_USER" | cut -d: -f6)
DIR=/opt/brave.com/brave-origin
pids_under() {
    local p exe
    for p in $(pgrep -u "$FLINT_USER"); do
        exe=$(readlink "/proc/$p/exe" 2>/dev/null) || continue
        case "$exe" in "$1"/*) echo "$p" ;; esac
    done
}
stop_brave() {
    local pids
    pids=$(pids_under "$DIR"); [ -z "$pids" ] || kill $pids 2>/dev/null
    sleep 3
    pids=$(pids_under "$DIR"); [ -z "$pids" ] || kill -9 $pids 2>/dev/null
}
trap stop_brave EXIT
stop_brave

ram=/tmp/brave-cache-$FLINT_USER
disk=$home/.cache/BraveSoftware/Brave-Origin
# Count cache files before, so a cache left over from earlier doesn't count.
count() { find "$1" -type f 2>/dev/null | wc -l; }
disk_before=$(count "$disk")
as_user systemd-run --user --scope --quiet /usr/bin/brave-origin-stable https://www.debian.org/ \
    >/tmp/flint-brave78.log 2>&1 < /dev/null &
for _ in $(seq 1 30); do
    sleep 2
    [ "$(count "$ram")" -gt 3 ] && break
done
sleep 5
echo "=== in memory: $ram"; find "$ram" -maxdepth 3 2>/dev/null | head -n 15; echo "($(count "$ram") files, $(du -sh "$ram" 2>/dev/null | cut -f1))"
echo "=== on the stick: $disk"; find "$disk" -maxdepth 3 2>/dev/null | head -n 15; echo "($(count "$disk") files, was $disk_before)"
owner=$(stat -c %U "$ram" 2>/dev/null)

[ "$(count "$ram")" -gt 3 ] || fail "Brave wrote no cache to $ram (policy not applied, or no network?)"
[ "$owner" = "$FLINT_USER" ] || fail "$ram belongs to ${owner:-nobody}, not $FLINT_USER"
grew=$(( $(count "$disk") - disk_before ))
[ "$grew" -le 0 ] || fail "Brave still wrote $grew cache file(s) to $disk"
pass "Brave's cache is in memory ($ram, $(count "$ram") files), none written to ~/.cache"
