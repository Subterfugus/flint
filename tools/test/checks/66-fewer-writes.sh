#!/bin/bash
# Fewer writes to the stick (CK-W2; decisions G7): file search indexes names
# only; Plasma's own low-space warning is off; downloaded update packages are
# deleted; updates never stop to ask about a changed setting file; the time
# service saves its stamp hourly; the journal is no-copy-on-write and small.
. "$FLINT_REPO/tools/test/lib/common.sh"

as_user() { sudo -u "$FLINT_USER" XDG_RUNTIME_DIR=/run/user/$(id -u "$FLINT_USER") "$@"; }
basic=$(as_user kreadconfig6 --file baloofilerc --group General --key "only basic indexing")
echo "baloo only basic indexing: $basic"
[ "$basic" = true ] || fail "file search indexes the contents of files"
# ...and is on (audit E4), so the Start menu finds files by name.
enabled=$(as_user kreadconfig6 --file baloofilerc --group "Basic Settings" --key "Indexing-Enabled")
echo "baloo Indexing-Enabled: $enabled"
[ "$enabled" != false ] || fail "file search is off"
as_user balooctl6 status 2>&1 | head -3 || true
fsn=$(as_user kreadconfig6 --file freespacenotifierrc --group General --key enableNotification)
echo "freespacenotifier enableNotification: $fsn"
[ "$fsn" = false ] || fail "Plasma's own low-space warning is on"
modules=$(as_user busctl --user call org.kde.kded6 /kded org.kde.kded6 loadedModules)
grep -q statusnotifierwatcher <<< "$modules" || fail "can't ask Plasma which helpers it started: $modules"
! grep -q freespacenotifier <<< "$modules" || fail "Plasma's low-space watcher runs (it keeps /boot/efi open)"
aptc=$(apt-config dump); grep -E 'Keep-Downloaded|force-conf' <<< "$aptc"
grep -q 'APT::Keep-Downloaded-Packages "false"' <<< "$aptc" || fail "apt keeps downloaded packages"
grep -q -- '--force-confdef' <<< "$aptc" && grep -q -- '--force-confold' <<< "$aptc" \
    || fail "apt doesn't pass --force-confdef --force-confold"
ts=$(systemd-analyze cat-config systemd/timesyncd.conf | grep -v '^#' | grep .); echo "$ts"
grep -qx 'SaveIntervalSec=3600' <<< "$ts" || fail "timesyncd saves its clock stamp more often than hourly"
attr=$(lsattr -d /var/log/journal); echo "$attr"
[[ "$(awk '{print $1}' <<< "$attr")" == *C* ]] || fail "/var/log/journal is copy-on-write"
journalctl --disk-usage
pass "names-only search, one low-space voice, no kept downloads, no conffile prompts, hourly clock stamp, journal no-COW"
