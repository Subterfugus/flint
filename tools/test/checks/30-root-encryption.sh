#!/bin/bash
# The system lives on an encrypted (LUKS2) partition formatted as btrfs, with
# the subvolumes and mount options that build.sh sets up (SPEC.md "Disk layout").
# The stick's other partitions are as build.sh makes them too: /boot is 2 GiB,
# the EFI partition is mounted only while something uses it, and fstab finds
# both by their partition IDs.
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
grep -Eq '^ *flags: .*discards' <<< "$status" || problems+=("TRIM doesn't pass through the encryption")

# ---- The partitions --------------------------------------------------------------
part=$(basename "$(awk '$1 == "device:" {print $2}' <<< "$status")")
disk=$(basename "$(dirname "$(readlink -f "/sys/class/block/$part")")")
lsblk -o NAME,SIZE,PARTLABEL,PARTUUID,FSTYPE,MOUNTPOINTS "/dev/$disk"
pdev() {   # the disk's partition number $1, as /dev/...
    local p
    for p in "/sys/class/block/$disk/$disk"*; do
        [ "$(cat "$p/partition" 2>/dev/null)" = "$1" ] && { echo "/dev/$(basename "$p")"; return; }
    done
}
# The password prompt at start-up shows this name.
label=$(lsblk -dno PARTLABEL "/dev/$part")
[ "$label" = Flint ] || problems+=("the encrypted partition is named '$label', not 'Flint'")
size=$(lsblk -bdno SIZE "$(pdev 3)" | tr -d ' ')
[ "$size" = $((2 * 1024 * 1024 * 1024)) ] || problems+=("/boot's partition is ${size:-?} bytes, not 2 GiB")

# ---- /boot and the EFI partition ---------------------------------------------------
grep -vE '^ *(#|$)' /etc/fstab
check_fstab() {   # mount point, partition number, options it must have
    local spec opts want uuid
    read -r spec opts < <(awk -v m="$1" '$1 !~ /^#/ && $2 == m {print $1, $4}' /etc/fstab)
    uuid=$(lsblk -dno PARTUUID "$(pdev "$2")")
    [ "${spec,,}" = "partuuid=${uuid,,}" ] || problems+=("fstab: $1 is '$spec', not PARTUUID=$uuid")
    for want in $3; do
        [[ ",$opts," == *",$want,"* ]] || problems+=("fstab: $1 lacks $want")
    done
}
check_fstab /boot 3 "noatime nofail"
check_fstab /boot/efi 2 "umask=0077 noatime flush noauto nofail x-systemd.automount"
bootdev=$(findmnt -n -v -o SOURCE --mountpoint /boot)
[ "$bootdev" = "$(pdev 3)" ] || problems+=("/boot is '$bootdev', not $(pdev 3)")
state=$(systemctl is-active boot-efi.automount)
[ "$state" = active ] || problems+=("boot-efi.automount is $state")
ls /boot/efi/EFI/BOOT > /dev/null || problems+=("the EFI partition doesn't mount by itself")
espdev=$(findmnt -n -v -t vfat -o SOURCE --mountpoint /boot/efi)
[ "$espdev" = "$(pdev 2)" ] || problems+=("/boot/efi is '$espdev', not $(pdev 2)")

# Downloaded packages have their own subvolume (inode 256 = the top of one), so
# update snapshots don't keep them.
[ "$(stat -c %i /var/cache/apt/archives)" = 256 ] \
    || problems+=("/var/cache/apt/archives is not its own subvolume")

# A dev image counts as already set up; only root may read where setup stands.
setup=/var/lib/flint/handover
echo "setup: $(stat -c '%a %U' $setup) $(tr '\n' ' ' < $setup/state)"
grep -qx 'phase=done' $setup/state || problems+=("setup state is not phase=done")
[ ! -e $setup/active ] || problems+=("$setup/active exists: the next start would run setup")
[ "$(stat -c '%a %U' $setup $setup/state | xargs)" = "700 root 600 root" ] \
    || problems+=("$setup is readable by other users")

if [ ${#problems[@]} -gt 0 ]; then
    printf '%s\n' "${problems[@]}"
    fail "$(IFS=';'; echo "${problems[*]}")"
fi
pass "/, /home, /.snapshots: btrfs on LUKS2 ($root_dev), options $opts; /boot 2 GiB; EFI partition mounts on demand"
