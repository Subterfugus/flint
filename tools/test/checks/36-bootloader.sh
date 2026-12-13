#!/bin/bash
# The stick's start-up files (shim and GRUB on the EFI partition, GRUB's BIOS
# code) and the programs that write them (packages/flint-boot;
# updates-and-recovery.md §3.4 and §5, tests UP-6, UP-12, UP-14, UP-19).
# smoke-timeout: 600
. "$FLINT_REPO/tools/test/lib/common.sh"
start_partition_writable
trap start_partition_as_usual EXIT

problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }
LIB=/usr/lib/flint
EFI=/boot/efi/EFI/BOOT
SHIM=/usr/lib/shim/shimx64.efi.signed

# ---- Which disk? (UP-12) -------------------------------------------------------------
ls -l /dev/disk/by-diskseq/
disk=$($LIB/own-disk) || fail "own-disk: $($LIB/own-disk 2>&1)"
root_dev=$(findmnt -n -v -o SOURCE --mountpoint /)
want=$(lsblk -s -n -r -o NAME,TYPE "$root_dev" | awk '$2 == "disk" {print $1}')
echo "own-disk: $disk -> $(readlink -f "$disk"); the system runs from /dev/$want"
[ "$(readlink -f "$disk")" = "/dev/$want" ] || fail "own-disk says $disk, but the system runs from /dev/$want"
case "$disk" in /dev/disk/by-diskseq/*) ;; *) note "own-disk didn't print a by-diskseq path" ;; esac
for p in 1 2 3 4; do
    dev=$(readlink -f "$($LIB/own-disk --part $p)")
    [ "$(cat "/sys/class/block/$(basename "$dev")/partition")" = $p ] || note "own-disk --part $p leads to $dev"
done
$LIB/own-disk --part 5 > /dev/null 2>&1 && note "own-disk accepts partition 5"

# ---- What must not change: firmware variables (UP-19) and other disks (UP-6) ------------
firmware() { [ ! -d /sys/firmware/efi/efivars ] || (cd /sys/firmware/efi/efivars && sha256sum ./* 2>/dev/null | sort -k2); }
others() {
    local d
    for d in $(lsblk -d -n -r -o NAME,TYPE | awk '$2 == "disk" {print $1}'); do
        case "$d" in "$want"|zram*) continue ;; esac
        echo "$d $(head -c 64M "/dev/$d" | sha256sum)"
    done
}
firmware_before=$(firmware)
others_before=$(others)
echo "other disks:"; echo "${others_before:-    none (attach some with --disk)}"

# ---- The files on the stick are the packages' ones -----------------------------------------
version() { dpkg-query -W -f '${Version}' "$1"; }
uuid=$(blkid -p -s UUID -o value "$($LIB/own-disk --part 3)")
check_files() {   # $1: when, for the message
    local f
    cmp -s "$EFI/BOOTX64.EFI" $SHIM || note "$1: BOOTX64.EFI is not the package's shim"
    cmp -s "$EFI/mmx64.efi" /usr/lib/shim/mmx64.efi.signed || note "$1: mmx64.efi is not the package's"
    cmp -s "$EFI/grubx64.efi" /usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed || note "$1: grubx64.efi is not the package's"
    grep -q "search.fs_uuid $uuid root" "$EFI/grub.cfg" || note "$1: EFI/BOOT/grub.cfg doesn't look for /boot ($uuid)"
    grep -qx "shim=$(version shim-signed)" "$EFI/flint-bootloader.txt" || note "$1: the shim version isn't recorded"
    grep -qx "grub=$(version grub-efi-amd64-signed)" "$EFI/flint-bootloader.txt" || note "$1: the GRUB version isn't recorded"
    [ "$(cat /boot/grub/flint-bios.version)" = "$(version grub-pc-bin) $uuid" ] || note "$1: the BIOS code's version isn't recorded"
    cmp -s /boot/grub/x86_64-efi/normal.mod /usr/lib/grub/x86_64-efi/normal.mod || note "$1: GRUB's modules are not the package's"
    for f in "$EFI/fbx64.efi" "$EFI/BOOTX64.CSV" /boot/efi/EFI/flint /boot/grub/x86_64-efi/core.efi; do
        [ ! -e "$f" ] || note "$1: $f exists"
    done
    f=$(find /boot/efi /boot/grub -name '*.new')
    [ -z "$f" ] || note "$1: left behind: $f"
}
find /boot/efi -type f | sort; cat "$EFI/flint-bootloader.txt"
check_files "as built"

# Shim is signed for PCs with Microsoft's 2011 certificate and for those with
# the 2023 one (build.sh checks the signatures themselves).
signatures=$(sbverify --list "$EFI/BOOTX64.EFI" 2> /dev/null)
for ca in "CN=Microsoft Corporation UEFI CA 2011" "CN=Microsoft UEFI CA 2023"; do
    grep -qF "$ca" <<< "$signatures" || note "shim has no signature from '$ca'"
done

# ---- install-bootloader: nothing to do, then everything, then repairs -----------------------
run() { echo "\$ install-bootloader $*"; $LIB/install-bootloader "$@"; }
before=$(find /boot/efi /boot/grub -type f -printf '%p %i %s %T@\n' | sort)
out=$(run --self --quiet) || note "install-bootloader --self failed"
[ "$(wc -l <<< "$out")" = 1 ] || note "install-bootloader had something to do on a fresh image: $out"
[ "$(find /boot/efi /boot/grub -type f -printf '%p %i %s %T@\n' | sort)" = "$before" ] \
    || note "install-bootloader wrote files although nothing was outdated"

run --self --force || note "install-bootloader --self --force failed"
check_files "after --force"

# A file went missing: the ordinary run puts it back. One changed: --check does.
rm "$EFI/grubx64.efi"; run --self || note "--self failed with a missing file"
check_files "after a missing file"
printf 'x' | dd of="$EFI/mmx64.efi" bs=1 seek=4096 conv=notrunc status=none
echo "search.fs_uuid 00000000-0000-0000-0000-000000000000 root" > "$EFI/grub.cfg"
cp $SHIM "$EFI/fbx64.efi"; sync
run --self --check || note "--check failed"
check_files "after changed files"

# Never back to an older version (as after "Undo the last update").
sed -i 's/^shim=.*/shim=99:1/' "$EFI/flint-bootloader.txt"
inode=$(stat -c '%i %Y' "$EFI/BOOTX64.EFI")
run --self --force || note "--self --force failed with a newer shim on the stick"
grep -qx 'shim=99:1' "$EFI/flint-bootloader.txt" && [ "$(stat -c '%i %Y' "$EFI/BOOTX64.EFI")" = "$inode" ] \
    || note "a newer shim was replaced by an older one"
sed -i "s/^shim=.*/shim=$(version shim-signed)/" "$EFI/flint-bootloader.txt"
run --self || note "--self failed at the end"
check_files "at the end"

# A disk that isn't laid out like Flint's is refused.
for d in /dev/vd? /dev/nvme?n1 /dev/sd?; do
    [ -b "$d" ] && [ "$(readlink -f "$disk")" != "$d" ] || continue
    run --disk "$d" --boot /boot --esp /boot/efi --force && note "install-bootloader accepted $d"
done

[ "$(firmware)" = "$firmware_before" ] || note "firmware variables changed"
[ "$(others)" = "$others_before" ] || note "another disk was written to"
debconf-show grub-efi-amd64 | grep 'update_nvram\|force_efi_extra'
[ "$(debconf-show grub-efi-amd64 | grep -c 'grub2/\(update_nvram\|force_efi_extra_removable\): false')" = 2 ] \
    || note "Debian's GRUB scripts may write to the EFI partition or the firmware"

# The EFI partition closes by itself again when nothing uses it. (Read from the
# list of mounts: findmnt --mountpoint looks at the folder itself, and that
# counts as use, so it would stay open for as long as anybody asks.)
timeout 180 bash -c 'while grep -q " /boot/efi .* - vfat " /proc/self/mountinfo; do sleep 5; done' \
    || note "/boot/efi is still mounted after 3 minutes without use"

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "start-up files match shim $(version shim-signed), GRUB $(version grub-efi-amd64-signed); repaired when damaged; no other disk or firmware variable touched"
