#!/bin/sh
# Runs in the initramfs when the start-up menu names a copy made by Back up
# Flint (kernel option flint.gen=N, only on a spare stick until its first start
# has made its own menu): finds the stick, already unlocked, and lets
# flint-spare-switch put that copy's system and files in place before they are
# mounted. If that doesn't work, the stick starts with what is there.
option() {      # option NAME: the last value on the kernel's command line
    tr ' ' '\n' < /proc/cmdline | sed -n "s/^$1=//p" | tail -n 1
}
gen=$(option 'flint\.gen')
luks=$(option 'rd\.luks\.uuid')
luks=${luks#luks-}
root=$(option root)
[ -n "$gen" ] || exit 0

# The unlocked stick. ("root=UUID=..." is the same file system.)
device=""
tries=0
while [ "$tries" -lt 60 ]; do
    for d in "/dev/mapper/luks-$luks" "/dev/disk/by-uuid/${root#UUID=}"; do
        if [ -b "$d" ]; then device=$d; break 2; fi
    done
    tries=$((tries + 1))
    sleep 1
done
[ -n "$device" ] || { echo "flint-spare: the stick's file system did not appear" >&2; exit 1; }

top=/run/flint-spare-top
mkdir -p "$top"
mount -t btrfs -o subvolid=5,noatime "$device" "$top" || exit 1
/usr/lib/flint/flint-spare-switch "$top" "$gen"
status=$?
umount "$top"
exit "$status"
