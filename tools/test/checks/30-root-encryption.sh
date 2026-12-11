#!/bin/bash
# The system lives on an encrypted (LUKS2) partition formatted as btrfs, with
# the subvolumes and mount options that build.sh sets up (SPEC.md "Disk layout").
. "$FLINT_REPO/tools/test/lib/common.sh"

# The mount options build.sh writes into /etc/fstab (its BTRFS_OPTS line).
opts=$(sed -n 's/^BTRFS_OPTS=//p' "$FLINT_REPO/build.sh" | head -n1)
[ -n "$opts" ] || fail "couldn't find BTRFS_OPTS in build.sh (did it move?)"
echo "expected btrfs options (from build.sh): $opts"

problems=()
root_dev=""
# mount point -> the btrfs subvolume it should be
for pair in /:/@ /home:/@home /.snapshots:/@snapshots; do
    mnt=${pair%%:*} subvol=${pair#*:}
    line=$(findmnt -n -o SOURCE,FSTYPE,OPTIONS --mountpoint "$mnt")
    echo "$mnt: $line"
    [ -n "$line" ] || { problems+=("$mnt is not mounted"); continue; }
    read -r source fstype options <<< "$line"
    dev=${source%%\[*}                  # "/dev/mapper/luks-…[/@]" -> the device
    [ -z "$root_dev" ] && root_dev=$dev
    [ "$fstype" = btrfs ] || problems+=("$mnt is $fstype, not btrfs")
    [ "$dev" = "$root_dev" ] || problems+=("$mnt is on $dev, not on the same device as /")
    for want in ${opts//,/ } "subvol=$subvol"; do
        [[ ",$options," == *",$want,"* ]] || problems+=("$mnt lacks the option $want")
    done
done

# The device under / must be an unlocked LUKS2 container.
[ "$(lsblk -dno TYPE "$root_dev")" = crypt ] || problems+=("$root_dev is not an encrypted (crypt) device")
status=$(cryptsetup status "$root_dev")
echo "$status"
grep -Eq '^ *type: +LUKS2$' <<< "$status" || problems+=("the encryption is not LUKS2")
# SPEC/info.md: LUKS uses 4 KiB sectors (faster on flash).
grep -Eq '^ *sector size: +4096$' <<< "$status" || problems+=("LUKS sector size is not 4096")

if [ ${#problems[@]} -gt 0 ]; then
    printf '%s\n' "${problems[@]}"
    fail "$(IFS=';'; echo "${problems[*]}")"
fi
pass "/, /home, /.snapshots: btrfs on LUKS2 ($root_dev), options $opts"
