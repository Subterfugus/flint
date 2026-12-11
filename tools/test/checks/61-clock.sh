#!/bin/bash
# The host PC's hardware clock is read as local time (as Windows keeps it) and
# never written: not by the kernel's 11-minute sync, not when the time zone or
# the time is changed (CK-C1, CK-C2; decisions G1). The signed-in user may set
# the time zone without a password, as on Windows.
# smoke-timeout: 180
. "$FLINT_REPO/tools/test/lib/common.sh"

timedatectl
[ "$(sed -n 3p /etc/adjtime 2>/dev/null)" = LOCAL ] || fail "/etc/adjtime doesn't say LOCAL"
[ "$(timedatectl show -p LocalRTC --value)" = yes ] || fail "timedated doesn't read the PC's clock as local time"
[ "$(systemctl is-enabled systemd-timesyncd)" = enabled ] || fail "systemd-timesyncd is not enabled"
[ "$(systemctl show -p PrivateDevices --value systemd-timedated.service)" = yes ] \
    || fail "timedated can still reach the PC's clock (PrivateDevices not set)"

# Wait for network time (CK-C2: within 60 s of network).
for _ in $(seq 60); do
    [ "$(timedatectl show -p NTPSynchronized --value)" = yes ] && break
    sleep 1
done
[ "$(timedatectl show -p NTPSynchronized --value)" = yes ] || fail "clock not synchronised from the network within 60 s"

# The kernel's 11-minute "copy the time into the PC's clock" mode is off: it
# only runs while STA_UNSYNC (0x40) is clear, and timesyncd leaves it set when
# the PC's clock is local time.
status=$(python3 - <<'PY'
import ctypes
buf = ctypes.create_string_buffer(512)          # struct timex, modes = 0 (read)
ctypes.CDLL(None, use_errno=True).adjtimex(buf)
print(int.from_bytes(buf.raw[40:44], "little", signed=True))   # .status
PY
)
echo "kernel time status: $status"
(( status & 0x40 )) || fail "the kernel would copy the time into the PC's clock every 11 minutes (STA_UNSYNC clear)"

# Changing the zone and setting the time leave the PC's clock alone (CK-C1).
offset() { echo $(( $(cat /sys/class/rtc/rtc0/since_epoch) - $(date +%s) )); }
zone=$(timedatectl show -p Timezone --value)
trap 'timedatectl set-ntp true; timedatectl set-timezone "$zone"' EXIT
d0=$(offset)
timedatectl set-timezone Europe/Paris
sleep 2; d1=$(offset)
timedatectl set-timezone America/New_York
sleep 2; d2=$(offset)
timedatectl set-ntp false
timedatectl set-time "$(date '+%Y-%m-%d %H:%M:%S')"
timedatectl set-ntp true
sleep 2; d3=$(offset)
timedatectl set-timezone "$zone"
echo "PC clock minus system time: start $d0, after Paris $d1, after New York $d2, after setting the time $d3"
for d in $d1 $d2 $d3; do
    (( d - d0 <= 2 && d0 - d <= 2 )) || fail "the PC's clock was changed (offset $d0 -> $d)"
done

# The person at the PC may change the time zone without a password.
pid=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n1)
[ -n "$pid" ] || fail "no plasmashell of $FLINT_USER to ask polkit for"
pkcheck --action-id org.freedesktop.timedate1.set-timezone --process "$pid" \
    || fail "setting the time zone asks the user for a password"
pass "PC clock read as local time and never written (zone and time changes, 11-minute mode off); zone change needs no password"
