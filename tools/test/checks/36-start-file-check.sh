#!/bin/bash
# Are changes to the start-up files noticed (packages/flint-boot,
# flint-boot-verify; updates-and-recovery.md §16.3, test UP-24)? One byte is
# changed in the initramfs and in GRUB: the notice comes and both are put right
# again. The same for files that are gone, which must not just drop off the list.
# Flint's own changes must not raise it, and neither must a kernel that was really
# removed. Files that Flint didn't put there (a menu file of someone else, a
# start-up image under an odd name, another loader on the EFI partition) count as
# changes too and are moved away, and no such menu file would be read anyway
# (security review, finding 3).
# smoke-timeout: 2400
. "$FLINT_REPO/tools/test/lib/common.sh"
start_partition_writable

problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }
LIST=/var/lib/flint/boot-files.sha256
NOTICE=/var/lib/flint/updates/notices/U-17.json
kver=$(uname -r)
img=/boot/initrd.img-$kver
grub=/boot/efi/EFI/BOOT/grubx64.efi
LOG=$(mktemp)           # everything the last run said (building an initramfs says a lot)
verify() {
    local cursor
    echo "--- flint-boot-verify: $1"
    cursor=$(journalctl -n 0 --show-cursor | sed -n 's/^-- cursor: //p')
    systemctl start flint-boot-verify.service || note "flint-boot-verify failed ($1)"
    journalctl --sync
    journalctl -u flint-boot-verify.service --after-cursor="$cursor" -o cat --no-pager > "$LOG"
    grep -v '^Creating \(user\|group\) ' "$LOG" | tail -n 30
}
damaged=no
cleanup() {
    rm -f "$LOG"
    rm -f /var/lib/flint/updates/notices/U-17.json /etc/grub.d/42_check_36
    [ "$damaged" = no ] && return
    # The check stopped half-way: the next ones still need a VM that starts.
    /usr/lib/flint/install-bootloader --self --check --force --quiet
    dracut --force --quiet --kver "$kver" "$img" < /dev/null
}
trap "cleanup; start_partition_as_usual" EXIT

systemctl -q is-enabled flint-boot-verify.timer || note "the check isn't switched on"
[ ! -e $NOTICE ] || note "a notice about changed start-up files on a fresh image"

# ---- The list ---------------------------------------------------------------------------
verify "first run"
[ -s $LIST ] || fail "flint-boot-verify made no list of the start-up files"
echo "$(wc -l < $LIST) files on the list"
for name in "boot/vmlinuz-$kver" "boot/initrd.img-$kver" boot/grub/grub.cfg esp/EFI/BOOT/BOOTX64.EFI \
            esp/EFI/BOOT/grubx64.efi esp/EFI/BOOT/grub.cfg boot/grub/i386-pc/core.img disk/mbr disk/bios-boot; do
    grep -q "^[0-9a-f]\{64\}  $name\$" $LIST || note "$name is not on the list"
done
grep -q grubenv $LIST && note "grubenv is on the list, but GRUB changes it at every start"

# Every kernel's own files are known to Flint, wherever its package keeps them.
# (An unknown one would be moved out of /boot.)
for file in /boot/vmlinuz-* /boot/config-*; do
    /usr/lib/flint/boot-files names | grep -qx "boot/${file#/boot/}" || note "Flint doesn't know its own $file"
done
[ "$(find /boot -maxdepth 1 -name 'vmlinuz-*' | wc -l)" -ge 2 ] || note "there is only one kernel in /boot"

# ---- Flint's own changes are fine ----------------------------------------------------------
dracut --force --quiet --kver "$kver" "$img" < /dev/null || note "dracut failed"
mine=/etc/grub.d/42_check_36
printf '#!/bin/sh\necho "# check 36"\n' > $mine; chmod +x $mine
update-grub > /dev/null 2>&1 || note "update-grub failed"
grep -q '^# check 36$' /boot/grub/grub.cfg || note "the check is blind: the menu wasn't made anew"
/usr/lib/flint/install-bootloader --self --force --quiet || note "install-bootloader failed"
verify "after Flint's own changes"
rm -f $mine; update-grub > /dev/null 2>&1
[ ! -e $NOTICE ] || note "Flint's own changes raised the notice"
[ "$(cut -c67- $LIST | sort | uniq -d | wc -l)" = 0 ] || note "a file is on the list twice after a finished change"

# A change by install-bootloader that was cut off: finished, not reported.
: > /var/lib/flint/boot-files.busy
rm /boot/grub/i386-pc/core.img
verify "after a cut-off installation"
[ -s /boot/grub/i386-pc/core.img ] || note "the cut-off installation was not finished"
[ ! -e /var/lib/flint/boot-files.busy ] || note "the note about it is still there"
[ ! -e $NOTICE ] || note "the cut-off installation raised the notice"

# ---- Someone else's are not ------------------------------------------------------------------
flip() {        # change one byte in the middle of file $1
    local at old
    at=$(( $(stat -c %s "$1") / 2 ))
    old=$(od -An -tu1 -j "$at" -N 1 "$1" | tr -d ' ')
    printf "\\x$(printf %02x $(( old ^ 1 )))" | dd of="$1" bs=1 seek="$at" conv=notrunc status=none
    sync -f "$1"
}
damaged=yes
bad=$(flip "$img"; sha256sum < "$img")
flip "$grub"
verify "after two changes from outside"
[ -s $NOTICE ] || note "no notice after the start-up files were changed"
python3 -c "import json; assert json.load(open('$NOTICE'))['id'] == 'U-17'" || note "the notice can't be read"
for name in "boot/initrd.img-$kver" esp/EFI/BOOT/grubx64.efi; do
    grep -qx "$name" "$LOG" || note "the change of $name was not noticed"
done
cmp -s $grub /usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed || note "GRUB was not put right"
[ "$(sha256sum < "$img")" != "$bad" ] && lsinitrd "$img" > /dev/null 2>&1 || note "the initramfs was not put right"

verify "once more"
if /usr/lib/flint/boot-files compare; then damaged=no; else note "still different afterwards"; fi
[ -e $NOTICE ] || note "the notice was gone at once"
touch -d '8 days ago' $NOTICE
verify "a week later"
[ ! -e $NOTICE ] || note "the notice never goes away"

# ---- Files that nobody explains ------------------------------------------------------------------
for name in 40_custom 41_custom; do
    [ ! -e /etc/grub.d/$name ] || note "Debian's $name is still used for the menu"
done
! grep -q -E '^[[:space:]]*(source|configfile)[[:space:]]|custom[.]cfg' /boot/grub/grub.cfg || note "the menu reads another menu file"
# shellcheck disable=SC2016
printf '#!/bin/sh\necho '\''if [ -f $prefix/more.cfg ]; then source $prefix/more.cfg; fi'\''\n' > $mine; chmod +x $mine
before=$(sha256sum < /boot/grub/grub.cfg)
if FLINT_STRICT=1 update-grub > /dev/null 2>&1; then note "update-grub made a menu that reads another menu file"; fi
rm -f $mine
[ "$(sha256sum < /boot/grub/grub.cfg)" = "$before" ] || note "the refused menu was put in place"
[ -z "$(/usr/lib/flint/boot-files strangers --esp /boot/efi)" ] \
    || note "files on a fresh stick that nobody explains: $(/usr/lib/flint/boot-files strangers --esp /boot/efi | head -n 5 | tr '\n' ' ')"
for name in "boot/config-$kver" boot/grub/themes/flint/theme.txt; do
    grep -q "  $name\$" $LIST || note "$name is not on the list"
done
found=/var/lib/flint/boot-files.found
plant() {
    echo 'menuentry x {}' > /boot/grub/custom.cfg
    cp "/boot/vmlinuz-$kver" /boot/memtest.bin
    ln -s /etc/passwd /boot/grub/fonts/link.pf2
    mkdir -p /boot/efi/EFI/Microsoft/Boot; echo loader > /boot/efi/EFI/Microsoft/Boot/bootmgfw.efi
    # What others leave behind is fine.
    mkdir -p "/boot/efi/System Volume Information"; echo x > "/boot/efi/System Volume Information/WPSettings.dat"
    sync -f /boot; sync -f /boot/efi
}
plant
! /usr/lib/flint/boot-files compare --esp /boot/efi > /dev/null || note "files put there by someone else don't count as a change"
verify "after files were added from outside"
[ -s $NOTICE ] || note "no notice after files were added"
for name in boot/grub/custom.cfg boot/memtest.bin boot/grub/fonts/link.pf2 esp/EFI/Microsoft/Boot/bootmgfw.efi; do
    grep -qx "$name" "$LOG" || note "the added $name was not noticed"
    ! grep -q "  $name\$" $LIST || note "the added $name was put on the list of right files"
done
for path in /boot/grub/custom.cfg /boot/memtest.bin /boot/grub/fonts/link.pf2 /boot/efi/EFI/Microsoft/Boot/bootmgfw.efi; do
    [ ! -e "$path" ] && [ ! -L "$path" ] || note "$path is still where the PC starts from"
done
cmp -s "/boot/vmlinuz-$kver" $found/boot/memtest.bin && [ -s $found/esp/EFI/Microsoft/Boot/bootmgfw.efi ] \
    || note "the files that were moved away weren't kept"
[ "$(stat -c %a $found)" = 700 ] || note "anyone can read the files that were moved away"
[ -s /etc/passwd ] || fail "a link in /boot was followed"
[ -s "/boot/efi/System Volume Information/WPSettings.dat" ] || note "Windows' own file was moved away"
rm -r "/boot/efi/System Volume Information" $found; rmdir /boot/efi/EFI/Microsoft/Boot /boot/efi/EFI/Microsoft
rm -f $NOTICE
verify "after they were moved away"
[ ! -e $NOTICE ] || note "the notice came again without a reason"
# GRUB's notes can't tell it where to find its own files.
grep -q '^[[:space:]]*load_env saved_entry ' /boot/grub/grub.cfg && ! grep -q -E '^[[:space:]]*load_env[[:space:]]*$' /boot/grub/grub.cfg \
    || note "the menu takes any setting from grubenv"

# ---- Files that are gone ------------------------------------------------------------------------
damaged=yes
core=/boot/grub/i386-pc/core.img
rm "$img" $core /boot/grub/grub.cfg
verify "after three files were deleted"
[ -s $NOTICE ] || note "no notice after start-up files were deleted"
for file in "$img" $core /boot/grub/grub.cfg; do
    grep -qx "boot/${file#/boot/}" "$LOG" || note "the missing $file was not noticed"
    [ -s "$file" ] || note "$file was not put back"
    grep -q "  boot/${file#/boot/}\$" $LIST || note "$file fell off the list"
done
lsinitrd "$img" > /dev/null 2>&1 || note "the new initramfs can't be read"
grep -q "/initrd.img-$kver" /boot/grub/grub.cfg || note "the new menu doesn't start this kernel"
rm -f $NOTICE

# A second kernel that only looks like one: the menu needs a kernel and an
# initramfs, the check its modules and its package.
old=0.0.1-flint-test
pretend=$(mktemp -d)
cleanup_old() {
    rm -rf /boot/vmlinuz-$old /boot/initrd.img-$old /lib/modules/$old "$pretend"
    ! dpkg-query -W linux-image-$old > /dev/null 2>&1 || dpkg --purge linux-image-$old > /dev/null
    /usr/lib/flint/boot-files record boot/vmlinuz-$old boot/initrd.img-$old
    update-grub > /dev/null 2>&1
}
trap 'cleanup_old; cleanup; start_partition_as_usual' EXIT
mkdir -p "$pretend/DEBIAN" /lib/modules/$old/kernel
printf 'Package: linux-image-%s\nVersion: 1\nArchitecture: all\nMaintainer: Flint\nDescription: check 36\n' $old > "$pretend/DEBIAN/control"
dpkg-deb --build "$pretend" "$pretend.deb" > /dev/null && dpkg -i "$pretend.deb" > /dev/null || note "the pretend kernel can't be installed"
rm -f "$pretend.deb"
cp "/boot/vmlinuz-$kver" /boot/vmlinuz-$old; cp "$img" /boot/initrd.img-$old
/usr/lib/flint/boot-files record boot/vmlinuz-$old boot/initrd.img-$old
update-grub > /dev/null 2>&1
grep -q vmlinuz-$old /boot/grub/grub.cfg || note "the check is blind: the pretend kernel isn't in the menu"
rm /boot/vmlinuz-$old
verify "after a kernel was deleted from outside"
[ -s $NOTICE ] || note "no notice after a kernel was deleted"
grep -q "  boot/vmlinuz-$old\$" $LIST || note "the deleted kernel fell off the list"
! grep -q vmlinuz-$old /boot/grub/grub.cfg || note "the menu still offers the deleted kernel"
grep -q "vmlinuz-$kver" /boot/grub/grub.cfg || note "the menu lost the good kernel"
rm -f $NOTICE
# The same kernel, really removed: nothing to report.
dpkg --purge linux-image-$old > /dev/null
rm -rf /lib/modules/$old /boot/initrd.img-$old
verify "after a kernel was removed"
[ ! -e $NOTICE ] || note "removing a kernel raised the notice"
! grep -q -- "-$old\$" $LIST || note "the removed kernel is still on the list"
if /usr/lib/flint/boot-files compare; then damaged=no; else note "different after all that"; fi

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "changed and missing start-up files are noticed and put right; Flint's own changes and a cut-off one raise no notice"
