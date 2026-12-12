#!/bin/bash
# The system is running from a USB stick (the VM attaches the image as a
# removable USB drive), and /, /boot and the EFI partition are all on it.
. "$FLINT_REPO/tools/test/lib/common.sh"

# The disk under a mount point: walk down from it (crypt -> partition -> disk).
disk_of() {
    local dev only=()
    # The EFI partition is mounted only while something uses it. Open it, and
    # ask for the file system itself, not for the automount ("systemd-1").
    if [ "$1" = /boot/efi ]; then ls "$1" > /dev/null; only=(-t vfat); fi
    dev=$(findmnt -n "${only[@]}" -o SOURCE --mountpoint "$1") || return 1
    dev=${dev%%\[*}
    lsblk -s -n -r -o NAME,TYPE "$dev" | awk '$2 == "disk" {print $1; exit}'
}

stick=$(disk_of /)
[ -n "$stick" ] || fail "couldn't find the disk the system runs from"
lsblk -o NAME,TYPE,TRAN,RM,SIZE,MOUNTPOINTS "/dev/$stick"

for mnt in /boot /boot/efi; do
    d=$(disk_of "$mnt")
    [ "$d" = "$stick" ] || fail "$mnt is on ${d:-nothing}, not on the stick ($stick)"
done
tran=$(lsblk -dno TRAN "/dev/$stick" | tr -d ' ')
removable=$(lsblk -dno RM "/dev/$stick" | tr -d ' ')
[ "$tran" = usb ] || fail "the system disk $stick is connected as '${tran:-unknown}', not usb"
[ "$removable" = 1 ] || fail "the system disk $stick is USB but not marked removable"
pass "/, /boot and /boot/efi are on $stick, a removable USB drive"
