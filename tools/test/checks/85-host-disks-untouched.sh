#!/bin/bash
# The PC's own disks are left alone (SPEC.md "Host disks: hands off").
# Only runs when the smoke test was started with extra disks, e.g.
#   tools/test/smoke.py --disk out/test-disks/ntfs.img:nvme
# Those disks have the serial numbers flint-extra1, flint-extra2, ...
# For each one: nothing on it is mounted, and nothing was assembled or
# unlocked from it (no LVM volume, RAID array or encrypted device on top).
. "$FLINT_REPO/tools/test/lib/common.sh"

[ -n "${FLINT_EXTRA_DISKS:-}" ] || skip "no extra disks attached (smoke.py --disk)"
want=$(wc -w <<< "$FLINT_EXTRA_DISKS")

problems=() seen=0
while read -r name serial; do
    [[ "$serial" == flint-extra* ]] || continue
    seen=$((seen + 1))
    echo "=== $name ($serial)"
    lsblk -o NAME,TYPE,FSTYPE,SIZE,MOUNTPOINTS "/dev/$name"
    # Everything stacked on this disk: its partitions and whatever sits on them.
    while read -r child type mnt; do
        case "$type" in
            disk|part) ;;
            *) problems+=("$child ($type) was set up on $serial") ;;
        esac
        [ -z "$mnt" ] || problems+=("$child on $serial is mounted at $mnt")
    done < <(lsblk -n -r -o NAME,TYPE,MOUNTPOINT "/dev/$name")
    # Hidden from the file manager? (Reported, not required yet.)
    udevadm info --query=property "/dev/$name" | grep -E '^UDISKS_(IGNORE|SYSTEM|AUTO)=' || true
done < <(lsblk -d -n -r -o NAME,SERIAL)

[ "$seen" -eq "$want" ] || problems+=("expected $want extra disk(s), the system sees $seen")
if [ ${#problems[@]} -gt 0 ]; then
    printf '%s\n' "${problems[@]}"
    fail "$(IFS=';'; echo "${problems[*]}")"
fi
pass "$seen extra disk(s) seen, nothing on them mounted or assembled"
