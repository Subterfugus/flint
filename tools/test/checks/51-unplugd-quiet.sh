#!/bin/bash
# flint-unplugd (packages/flint-unplugd) must never switch the PC off by
# mistake. Does harmless things to the Flint stick that look a little like a
# pull or a wake-up, and checks that it keeps running and stays quiet:
#   - the partition table is read again
#   - "change" announcements for the disk, and a replayed "remove"
#   - a USB port reset that succeeds (a hiccup, as with a loose plug)
#   - the clock being set (looks like waking up: it must check the stick and
#     find that all is well)
. "$FLINT_REPO/tools/test/lib/common.sh"

state() { systemctl show -p ActiveState,MainPID,NRestarts --value flint-unplugd | tr '\n' ' '; }
log() { journalctl --sync; journalctl -b -u flint-unplugd -o cat --no-pager; }

before=$(state); echo "before: $before"
[[ "$before" == *active* && "$before" != *inactive* ]] || fail "flint-unplugd is not running"

found=$(/usr/sbin/flint-unplugd --check 2>&1) || { echo "$found"; fail "flint-unplugd --check failed"; }
echo "$found"
disk=$(sed -n 's/.* is on disk \([^ ]*\) (.*/\1/p' <<< "$found")
usb=/sys$(sed -n 's/.* on USB device \([^ ]*\) \[.*/\1/p' <<< "$found")
[ -b "/dev/$disk" ] && [ -r "$usb/busnum" ] || fail "can't read the disk and USB device from --check"
interface=$(find "$usb/" -maxdepth 1 -name "$(basename "$usb"):*" | head -n 1)
[ -n "$interface" ] || fail "no USB interface under $usb"

echo "=== partition table read again"
partx -u "/dev/$disk" || fail "partx -u /dev/$disk failed"

echo "=== change and replayed remove announcements"
udevadm trigger --action=change "/sys/block/$disk"
udevadm trigger --action=remove "$interface"
udevadm settle --timeout=20
udevadm trigger --action=add "$interface"        # put udev's own records right again
udevadm settle --timeout=20
# A replayed "remove" also makes systemd stop the mounts bound to the stick's
# partitions (/boot, /boot/efi). A stick that is still there never sends one,
# so put them back as a start would, for the checks after this one.
systemctl start local-fs.target
mountpoint -q /boot || fail "/boot didn't come back after the replayed events"
# (flint-unplugd gives each announced removal a second to come true.)
for _ in {1..15}; do ! log | grep -qF 'ignored a "remove"' || break; sleep 1; done
log | grep -F 'ignored a "remove"' || fail "the replayed remove never reached it (nothing in its log)"

echo "=== USB port reset"
python3 - "$usb" <<'EOF' || fail "the USB reset failed"
import fcntl, os, sys
bus, dev = (int(open(os.path.join(sys.argv[1], n)).read()) for n in ("busnum", "devnum"))
USBDEVFS_RESET = 21780
fcntl.ioctl(os.open(f"/dev/bus/usb/{bus:03d}/{dev:03d}", os.O_WRONLY), USBDEVFS_RESET, 0)
EOF
journalctl -k -b --no-pager -o cat | grep -i 'reset .*USB device' | tail -n 1

echo "=== the clock is set (to the time it already shows)"
count=$(log | grep -c 'still the same stick')
date -s "@$(date +%s.%N)" > /dev/null || fail "can't set the clock"
for _ in {1..20}; do
    now=$(log | grep -c 'still the same stick')
    [ "$now" -gt "$count" ] && break
    sleep 1
done
[ "$now" -gt "$count" ] || fail "it never checked the stick after the clock was set"

sleep 12       # longer than the 10 seconds it gives a stick that stopped working
echo "=== its log"; log | tail -n 12
after=$(state); echo "after: $after"
[ "$after" = "$before" ] || fail "flint-unplugd restarted or stopped: $before -> $after"
! journalctl -k -b --no-pager -o cat | grep -F 'powering off now' || fail "it asked for a power-off"
touch "/root/.flint-51" && sync -f /root && rm -f /root/.flint-51 || fail "/ can't be written any more"
pass "quiet through a partition re-read, replayed events, a USB reset and a clock change"
