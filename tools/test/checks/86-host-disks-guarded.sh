#!/bin/bash
# The PC's own disks are classed as "host", hidden from Files, read-only in
# the kernel, and the desktop user can't mount them: udisks' answer is a
# flat no, with no password prompt (packages/flint-hostguard/TESTS.md T1,
# T3, T4, T7, T11). Only runs with extra disks (smoke.py --disk); they're
# attached as internal disks (nvme, sata, virtio), never as USB.
. "$FLINT_REPO/tools/test/lib/common.sh"

[ -n "${FLINT_EXTRA_DISKS:-}" ] || skip "no extra disks attached (smoke.py --disk)"

problems=()
# The desktop session's main process: polkit judges requests from it the
# way it judges a click in Files.
shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"

while read -r name serial; do
    [[ "$serial" == flint-extra* ]] || continue
    dev=/dev/$name
    echo "=== $name ($serial)"
    props=$(udevadm info --query=property "$dev")
    grep -E '^(FLINT_|UDISKS_)' <<< "$props"
    for want in FLINT_DISK_CLASS=host UDISKS_IGNORE=1 UDISKS_SYSTEM=1 UDISKS_AUTO=0; do
        grep -qx "$want" <<< "$props" || problems+=("$name lacks $want")
    done
    ro=$(cat "/sys/block/$name/ro")
    echo "read-only in the kernel: $ro"
    [ "$ro" = 1 ] || problems+=("$name is not read-only in the kernel")

    # Root writing to the raw disk must fail (QEMU would discard it anyway).
    if dd if=/dev/zero of="$dev" bs=4096 count=1 oflag=direct status=none 2>/dev/null; then
        problems+=("root could write to $dev")
    fi

    # Every partition: not mountable by the desktop user, not even with a password.
    for part in $(lsblk -n -r -o NAME "$dev" | tail -n +2); do
        fstype=$(lsblk -n -d -o FSTYPE "/dev/$part")
        echo "--- $part ($fstype)"
        # pkcheck exit status: 0 allowed, 1 refused outright, 2 or 3 would ask
        # for a password (an authentication prompt).
        for action in org.freedesktop.udisks2.filesystem-mount-system \
                      org.freedesktop.udisks2.filesystem-mount \
                      org.freedesktop.udisks2.modify-device-system \
                      org.freedesktop.udisks2.encrypted-unlock-system; do
            pkcheck --action-id "$action" --process "$shell" >/dev/null 2>&1; st=$?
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
done < <(lsblk -d -n -r -o NAME,SERIAL)

echo "=== /proc/mdstat"; cat /proc/mdstat
grep -q '^md' /proc/mdstat && problems+=("a RAID array was assembled")
echo "=== /dev/mapper"; ls /dev/mapper
extra=$(ls /dev/mapper | grep -v -e '^control$' -e '^luks-' || true)
[ -z "$extra" ] || problems+=("unexpected device-mapper devices: $extra")

[ ${#problems[@]} -eq 0 ] || { printf '%s\n' "${problems[@]}"; fail "$(IFS=';'; echo "${problems[*]}")"; }
pass "host disks: class host, hidden, read-only; desktop user refused without a prompt; nothing assembled"
