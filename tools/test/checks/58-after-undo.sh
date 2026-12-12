#!/bin/bash
# After "Undo the last update", the undone update's kernel goes away: first a
# start-up menu without it, then its files (packages/flint-updates, after-undo;
# updates-and-recovery.md §7.6). Cut off at any point, or with a full start-up
# area, every entry in the menu must still have its files, and the next start
# finishes the job. The undone update is made up here: a newer "kernel" whose
# drivers are gone, as they are after an Undo. 56 does a real Undo.
# smoke-timeout: 900
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }
UPD=/var/lib/flint/updates
NEW=99.9.9-flint-test
MODULES=/lib/modules/$NEW
POINT=/usr/lib/flint/test-point
CFG=/boot/grub/grub.cfg
run=$(uname -r)
[ ! -e "$UPD/undone" ] || fail "an Undo is still unfinished on this stick"
[ ! -e "$POINT" ] || mv "$POINT" "$POINT.kept"
cleanup() {
    rm -f /etc/grub.d/99_flint_test "$POINT" /boot/flint-test-fill
    [ ! -e "$POINT.kept" ] || mv "$POINT.kept" "$POINT"
    rm -rf "$MODULES"
    rm -f "/boot/vmlinuz-$NEW" "/boot/initrd.img-$NEW" "/boot/config-$NEW"
    rm -f "$UPD/undone" "$UPD/undone-seen" "$UPD/dpkg-running" "$UPD/notices/U-9.json"
    update-grub > /dev/null 2>&1
    /usr/lib/flint/boot-files record "boot/vmlinuz-$NEW" "boot/initrd.img-$NEW"
}
trap cleanup EXIT

# As right after the swap: the menu's first choice is a kernel without drivers.
undone() {
    cp "/boot/vmlinuz-$run" "/boot/vmlinuz-$NEW" && cp "/boot/initrd.img-$run" "/boot/initrd.img-$NEW" \
        && head -c 300000 /dev/zero > "/boot/config-$NEW" || fail "no room in /boot for a made-up kernel"
    mkdir -p "$MODULES/kernel"
    update-grub > /dev/null 2>&1
    grep -q "/vmlinuz-$NEW " "$CFG" || fail "the made-up kernel isn't in the menu"
    rm -rf "$MODULES"
    rm -f "$UPD/undone-seen"
    echo update-20260101-000000 > "$UPD/undone"
}
after_undo() { /usr/lib/flint/after-undo > /tmp/flint-after-undo.log 2>&1; tail -n 6 /tmp/flint-after-undo.log; }
menu_starts() { /usr/lib/flint/check-grub-cfg "$CFG" || note "$1: the start-up menu has an entry that can't start"; }
finished() {
    menu_starts "$1"
    [ ! -e "$UPD/undone" ] || note "$1: still not finished"
    ! grep -q "/vmlinuz-$NEW " "$CFG" || note "$1: the undone kernel is still in the menu"
    [ -z "$(ls /boot/*"$NEW"* 2>/dev/null)" ] || note "$1: files of the undone kernel are left"
    grep -q "/vmlinuz-$run " "$CFG" || note "$1: the running kernel isn't in the menu"
    [ -s "/boot/vmlinuz-$run" ] && [ -s "/boot/initrd.img-$run" ] || note "$1: the running kernel's files are gone"
}

echo "--- a menu made while the undone kernel is still there leaves it out"
undone
FLINT_STRICT=1 update-grub || note "update-grub failed"
! grep -q "/vmlinuz-$NEW " "$CFG" || note "update-grub offers a kernel without drivers"
[ -s "/boot/vmlinuz-$NEW" ] || note "update-grub touched the kernel's file"
menu_starts "update-grub"

for point in after-undo-menu after-undo-removing; do
    echo "--- the power goes at $point"
    undone
    printf '#!/bin/sh\n[ "$1" != %s ] || kill -9 $PPID\n' "$point" > "$POINT"; chmod +x "$POINT"
    after_undo
    rm -f "$POINT"
    [ -e "$UPD/undone" ] || note "$point: nothing would finish it"
    menu_starts "cut at $point"
    after_undo
    finished "after a cut at $point"
done

echo "--- the menu can't be made"
undone
printf '#!/bin/sh\nexit 1\n' > /etc/grub.d/99_flint_test; chmod +x /etc/grub.d/99_flint_test
after_undo
[ -e "$UPD/undone" ] || note "a menu that failed counts as finished"
[ -s "/boot/vmlinuz-$NEW" ] && [ -s "/boot/initrd.img-$NEW" ] || note "files were deleted that the old menu starts"
menu_starts "no new menu"
# (What belongs to something newer must survive the second try.)
touch "$UPD/dpkg-running"
rm -f /etc/grub.d/99_flint_test
after_undo
[ -e "$UPD/dpkg-running" ] || note "the second try threw away a newer note"
rm -f "$UPD/dpkg-running"
finished "the second try"

echo "--- /boot is completely full"
undone
fallocate -l $(( $(stat -f -c '%f * %S' /boot) - 1048576 )) /boot/flint-test-fill
cat /dev/zero >> /boot/flint-test-fill 2>/dev/null
df -h /boot
after_undo
menu_starts "full /boot"
rm -f /boot/flint-test-fill
after_undo
finished "after a full /boot"

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "after an Undo the menu changes before anything is deleted: no cut, failed menu or full /boot leaves an entry without its files"
