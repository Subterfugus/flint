#!/bin/bash
# Extra disks (smoke.py --disk) are treated by how they're attached
# (packages/flint-hostguard/TESTS.md T1, T3, T4, T6, T7, T11, T15):
#  - internal-style disks (nvme, sata, virtio) are the PC's own: classed
#    "host", hidden from Files, read-only in the kernel, root's raw writes
#    fail, and the desktop user can't mount them: udisks' answer is a flat no,
#    with no password prompt;
#  - a USB disk is the user's own removable drive: classed "removable", shown,
#    writable, and the desktop user may mount and format it with no password
#    box (check 83 formats it for real). It's attached with fixed media, like
#    a hard disk in a USB case, which Flint treats the same as a USB stick
#    (decision in TESTS.md T15). Then the same disk is made to look as if it
#    sat on a port the PC's firmware calls built in ("fixed", like the
#    internal USB disk of some mini PCs): it must become "host", hidden and
#    read-only, and go back to normal when that is undone;
#  - no RAID array or LVM volume was assembled from any of them.
# smoke-timeout: 180
. "$FLINT_REPO/tools/test/lib/common.sh"

[ -n "${FLINT_EXTRA_DISKS:-}" ] || skip "no extra disks attached (smoke.py --disk)"
read -r -a types <<< "$FLINT_EXTRA_DISKS"

problems=()
# The desktop session's main process: polkit judges requests from it the
# way it judges a click in Files.
shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
in_session() {
    runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" \
        systemd-run --user --wait --pipe --quiet -p RuntimeMaxSec=60 "$@"
}
bprop() { udisksctl info -b "$1" 2>/dev/null | awk -v k="$2:" '$1 == k {print $2; exit}'; }
# pkcheck exit status: 0 allowed, 1 refused outright, 2 or 3 would ask for a
# password (an authentication prompt).
pk() { pkcheck --action-id "org.freedesktop.udisks2.$1" --process "$shell" >/dev/null 2>&1; echo $?; }
# The disk and its partitions, as kernel names.
parts_of() { lsblk -n -r -o KNAME "/dev/$1"; }
settle() { udevadm trigger --action=change --settle $(printf '/dev/%s ' $(parts_of "$1")); udevadm settle; }

check_host() {   # an internal-style disk: the PC's own
    local name=$1 dev=/dev/$1 props ro part fstype action st out mnt opts
    props=$(udevadm info --query=property "$dev")
    grep -E '^(FLINT_|UDISKS_)' <<< "$props"
    for want in FLINT_DISK_CLASS=host UDISKS_IGNORE=1 UDISKS_SYSTEM=1 UDISKS_AUTO=0; do
        grep -qx "$want" <<< "$props" || problems+=("$name lacks $want")
    done
    ro=$(cat "/sys/block/$name/ro")
    echo "read-only in the kernel: $ro"
    [ "$ro" = 1 ] || problems+=("$name is not read-only in the kernel")

    # Its partitions, listed before the write test below: closing a disk
    # opened for writing makes udev re-read its partition table, and for a
    # moment the partitions are gone (this used to skip them silently).
    local parts
    parts=$(lsblk -n -r -o NAME "$dev" | tail -n +2)
    [ -n "$parts" ] || problems+=("$name has no partitions (the test disks all have one)")

    # Root writing to the raw disk must fail (QEMU would discard it anyway).
    if dd if=/dev/zero of="$dev" bs=4096 count=1 oflag=direct status=none 2>/dev/null; then
        problems+=("root could write to $dev")
    fi
    udevadm settle

    # Every partition: not mountable by the desktop user, not even with a password.
    for part in $parts; do
        fstype=$(lsblk -n -d -o FSTYPE "/dev/$part")
        echo "--- $part ($fstype)"
        for action in filesystem-mount-system filesystem-mount modify-device-system encrypted-unlock-system; do
            st=$(pk "$action")
            echo "polkit $action for the desktop user: exit $st"
            case "$action:$st" in
                *-system:1) ;;
                *-system:*) problems+=("polkit doesn't flatly refuse $action (exit $st)") ;;
            esac
        done
        # And the real thing, as the desktop user through udisks.
        out=$(runuser -u "$FLINT_USER" -- udisksctl mount --no-user-interaction -b "/dev/$part" 2>&1); st=$?
        echo "udisksctl mount as $FLINT_USER: exit $st: $out"
        if [ "$st" = 0 ]; then
            problems+=("$FLINT_USER could mount /dev/$part")
            udisksctl unmount -b "/dev/$part" >/dev/null 2>&1
        fi
        # root asking for a read-write mount gets read-only or nothing.
        [ -n "$fstype" ] || continue
        mnt=$(mktemp -d)
        if mount -o rw "/dev/$part" "$mnt" 2>/dev/null; then
            opts=$(findmnt -no OPTIONS "$mnt")
            echo "root's rw mount came out as: $opts"
            case "$opts" in ro,*|ro) ;; *) problems+=("root mounted /dev/$part read-write") ;; esac
            umount "$mnt"
        else
            echo "root's rw mount was refused"
        fi
        rmdir "$mnt"
    done
}

check_usb() {   # a USB disk on an outside port: the user's own drive
    local name=$1 dev=/dev/$1 k props part fstype st out mp opts action
    for k in $(parts_of "$name"); do
        props=$(udevadm info --query=property "/dev/$k")
        echo "$k: $(grep -E '^(FLINT_|UDISKS_)' <<< "$props" | tr '\n' ' ')ro=$(cat "/sys/class/block/$k/ro") HintIgnore=$(bprop "/dev/$k" HintIgnore) HintSystem=$(bprop "/dev/$k" HintSystem)"
        grep -qx FLINT_DISK_CLASS=removable <<< "$props" || problems+=("USB disk $k isn't classed removable")
        grep -qx -e UDISKS_IGNORE=1 -e UDISKS_SYSTEM=1 <<< "$props" && problems+=("USB disk $k is hidden or marked system")
        [ "$(cat "/sys/class/block/$k/ro")" = 0 ] || problems+=("USB disk $k is read-only")
        [ "$(bprop "/dev/$k" HintIgnore)" = false ] || problems+=("udisks hides USB disk $k")
        [ "$(bprop "/dev/$k" HintSystem)" = false ] || problems+=("udisks treats USB disk $k as a system disk")
    done
    # The permissions udisks asks for on a non-system drive: given to the
    # desktop user without a password box. udisks tells polkit whether the
    # drive is removable (flint-hostguard's rule refuses drive actions on
    # drives that aren't), so pass what udisks itself would pass.
    local drive_removable
    drive_removable=$(udisksctl info -d "$(bprop "$dev" Drive | tr -d "'" | sed 's|.*/||')" 2>/dev/null \
                      | awk '$1 == "Removable:" {print $2; exit}')
    echo "udisks: drive Removable=$drive_removable"
    [ "$drive_removable" = true ] || problems+=("udisks doesn't call USB disk $name removable")
    for action in filesystem-mount modify-device encrypted-unlock power-off-drive; do
        st=$(pkcheck --action-id "org.freedesktop.udisks2.$action" --process "$shell" \
                 --detail drive.removable "${drive_removable:-false}" >/dev/null 2>&1; echo $?)
        echo "polkit $action for the desktop user: exit $st"
        [ "$st" = 0 ] || problems+=("the desktop user doesn't get $action without a password (exit $st)")
    done
    # Mount every file system on it as the user, read-write, then unmount.
    for part in $(lsblk -n -r -o NAME "$dev" | tail -n +2); do
        fstype=$(lsblk -n -d -o FSTYPE "/dev/$part")
        [ -n "$fstype" ] || continue
        [ -z "$(lsblk -n -d -o MOUNTPOINT "/dev/$part")" ] || in_session udisksctl unmount --no-user-interaction -b "/dev/$part"
        out=$(in_session udisksctl mount --no-user-interaction -b "/dev/$part" 2>&1); st=$?
        echo "--- $part ($fstype): udisksctl mount as $FLINT_USER: exit $st: $out"
        mp=$(lsblk -n -d -o MOUNTPOINT "/dev/$part")
        if [ "$st" != 0 ] || [ -z "$mp" ]; then
            problems+=("$FLINT_USER couldn't mount USB disk /dev/$part ($fstype)")
            continue
        fi
        opts=$(findmnt -n -o OPTIONS "$mp")
        echo "mounted at $mp: $opts"
        case ",$opts," in *,rw,*) ;; *) problems+=("USB disk /dev/$part mounted read-only") ;; esac
        # FAT, exFAT and NTFS belong to whoever mounted them. (A Linux file
        # system such as ext4 keeps its own owners, so its top folder may
        # belong to root: nothing Flint should change.)
        case $fstype in
            vfat|exfat|ntfs|ntfs3)
                in_session touch "$mp/.flint-check86" && in_session rm -f "$mp/.flint-check86" \
                    || problems+=("$FLINT_USER can't write to USB disk /dev/$part") ;;
        esac
        in_session udisksctl unmount --no-user-interaction -b "/dev/$part" >/dev/null \
            || problems+=("$FLINT_USER couldn't unmount USB disk /dev/$part")
    done

    # The same disk on a port the firmware calls built in ("fixed"): the
    # classifier reads the USB device's "removable" file, so lay a file
    # saying "fixed" over it for a moment.
    local usb fake
    usb=$(readlink -f "/sys/block/$name")
    while [ "$usb" != /sys/devices ] && [ "$usb" != / ]; do
        usb=$(dirname "$usb")
        [ "$(basename "$(readlink -f "$usb/subsystem" 2>/dev/null)")" = usb ] && [ -f "$usb/removable" ] && break
    done
    if [ ! -f "$usb/removable" ]; then
        problems+=("can't find the USB device of $name")
        return
    fi
    echo "--- as an internal USB disk: $usb/removable was '$(cat "$usb/removable")', now 'fixed'"
    fake=$(mktemp); echo fixed > "$fake"
    if ! mount --bind "$fake" "$usb/removable"; then
        problems+=("couldn't make $name look internal (bind mount refused)")
        rm -f "$fake"; return
    fi
    settle "$name"
    for k in $(parts_of "$name"); do
        props=$(udevadm info --query=property "/dev/$k")
        echo "$k: $(grep -E '^(FLINT_|UDISKS_)' <<< "$props" | tr '\n' ' ')ro=$(cat "/sys/class/block/$k/ro") HintIgnore=$(bprop "/dev/$k" HintIgnore)"
        for want in FLINT_DISK_CLASS=host UDISKS_IGNORE=1 UDISKS_SYSTEM=1; do
            grep -qx "$want" <<< "$props" || problems+=("internal USB disk $k lacks $want")
        done
        [ "$(cat "/sys/class/block/$k/ro")" = 1 ] || problems+=("internal USB disk $k isn't read-only")
        [ "$(bprop "/dev/$k" HintIgnore)" = true ] || problems+=("udisks still shows internal USB disk $k")
    done
    st=$(pk filesystem-mount-system)
    [ "$st" = 1 ] || problems+=("polkit doesn't flatly refuse filesystem-mount-system (exit $st)")
    # Undo: the real "removable" file again, and writable (hostguard never
    # makes a disk writable by itself, so the test does).
    umount "$usb/removable"; rm -f "$fake"
    for k in $(parts_of "$name"); do blockdev --setrw "/dev/$k"; done
    settle "$name"
    for k in $(parts_of "$name"); do
        props=$(udevadm info --query=property "/dev/$k")
        grep -qx FLINT_DISK_CLASS=removable <<< "$props" && ! grep -qx UDISKS_IGNORE=1 <<< "$props" \
            || problems+=("USB disk $k didn't go back to normal")
    done
    echo "back to: $(cat "$usb/removable"), $(udevadm info --query=property "$dev" | grep FLINT_DISK_CLASS)"
}

seen=0
while read -r name serial; do
    [[ "$serial" == flint-extra* ]] || continue
    n=${serial#flint-extra}
    type=${types[n-1]:-nvme}
    seen=$((seen + 1))
    echo "=== $name ($serial, attached as $type)"
    case $type in
        usb) check_usb "$name" ;;
        *)   check_host "$name" ;;
    esac
done < <(lsblk -d -n -r -o NAME,SERIAL)
[ "$seen" -eq "${#types[@]}" ] || problems+=("expected ${#types[@]} extra disk(s), the system sees $seen")

echo "=== /proc/mdstat"
if [ -e /proc/mdstat ]; then
    cat /proc/mdstat
    grep -q '^md' /proc/mdstat && problems+=("a RAID array was assembled")
else
    echo "(none: the RAID driver isn't even loaded)"
fi
echo "=== /dev/mapper"; ls /dev/mapper
extra=$(ls /dev/mapper | grep -v -e '^control$' -e '^luks-' || true)
[ -z "$extra" ] || problems+=("unexpected device-mapper devices: $extra")

[ ${#problems[@]} -eq 0 ] || { printf '%s\n' "${problems[@]}"; fail "$(IFS=';'; echo "${problems[*]}")"; }
pass "host disks hidden, read-only, refused without a prompt; USB disks usable by the user, hidden once on a built-in port; nothing assembled"
