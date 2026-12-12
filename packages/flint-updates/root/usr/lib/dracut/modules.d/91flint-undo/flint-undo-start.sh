#!/bin/sh
# Runs in the initramfs when the start-up menu entry "Undo the last update" was
# chosen (kernel option flint.undo=NAME): finds the stick, already unlocked,
# and lets flint-undo-swap do the work. If it doesn't work, Flint starts
# normally, as it was.
option() {      # option NAME: the last value on the kernel's command line
    tr ' ' '\n' < /proc/cmdline | sed -n "s/^$1=//p" | tail -n 1
}
name=$(option 'flint\.undo')
luks=$(option 'rd\.luks\.uuid')
luks=${luks#luks-}
root=$(option root)
[ -n "$name" ] || exit 0

plymouth change-mode --firmware-upgrade 2>/dev/null
plymouth display-message --text="Undoing the last update. Please don't unplug Flint or turn off the computer." 2>/dev/null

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
[ -n "$device" ] || { echo "flint-undo: the stick's file system did not appear" >&2; exit 1; }

top=/run/flint-top
mkdir -p "$top"
mount -t btrfs -o subvolid=5 "$device" "$top" || exit 1
/usr/lib/flint/flint-undo-swap "$top" "$name"
status=$?
umount "$top"
plymouth change-mode --boot-up 2>/dev/null
plymouth display-message --text="" 2>/dev/null
[ "$status" = 3 ] && exit 0
exit "$status"
