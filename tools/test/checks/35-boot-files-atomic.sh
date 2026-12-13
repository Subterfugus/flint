#!/bin/bash
# The initramfs and GRUB's menu are replaced in one step, so a stick pulled out
# during an update still starts (packages/flint-boot; updates-and-recovery.md
# §4.3, tests UP-21 and part of UP-26).
# smoke-timeout: 900
. "$FLINT_REPO/tools/test/lib/common.sh"

kver=$(uname -r)
img=/boot/initrd.img-$kver
cfg=/boot/grub/grub.cfg
problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }
id_of() { stat -c '%i %s' "$1"; sha256sum < "$1"; }

# ---- Flint's wrappers are in front of Debian's programs --------------------------
for pair in /usr/bin/dracut:dracut-core /usr/sbin/update-grub:grub2-common; do
    prog=${pair%%:*} pkg=${pair#*:}
    [ "$(dpkg-divert --truename "$prog")" = "$prog.distrib" ] || note "$prog is not diverted"
    [ "$(dpkg-divert --listpackage "$prog")" = flint-boot ] || note "$prog is not diverted by flint-boot"
    [ -x "$prog.distrib" ] || note "$prog.distrib is missing"
    dpkg -L "$pkg" | grep -qx "$prog" || note "$pkg no longer ships $prog: the wrapper wraps nothing"
    cmp -s "$prog" "$prog.distrib" && note "$prog is Debian's own"
done
[ "$(readlink -f /usr/sbin/update-grub2)" = /usr/sbin/update-grub ] || note "update-grub2 bypasses the wrapper"

# ---- A build that fails changes nothing ---------------------------------------------
before=$(id_of "$img")
if dracut --force --tmpdir /no-such-folder-flint "$img" "$kver" > /tmp/flint-dracut.log 2>&1; then
    tail -n 5 /tmp/flint-dracut.log
    note "dracut reported success although the build must fail"
fi
[ "$(id_of "$img")" = "$before" ] || note "a failed build changed $img"

# ---- A build that is cut short changes nothing -----------------------------------------
timeout 4 dracut --force "$img" "$kver" > /dev/null 2>&1
status=$?
echo "cut short after 4 s: exit status $status"
[ "$status" = 124 ] || note "the build was over within 4 s, so nothing was cut short"
sleep 1
[ "$(id_of "$img")" = "$before" ] || note "a build that was cut short changed $img"

# ---- A build that works swaps the file in one step ----------------------------------------
# While it runs, the old file must stay complete until the new one is there.
( while sleep 0.2; do stat -c '%i %s' "$img" 2>/dev/null || echo missing; done ) > /tmp/flint-watch &
watcher=$!
dracut --quiet --force --kver "$kver" > /tmp/flint-dracut.log 2>&1   # (names no file on purpose)
status=$?
kill "$watcher" 2>/dev/null; wait "$watcher" 2>/dev/null
[ "$status" = 0 ] || { tail -n 20 /tmp/flint-dracut.log; note "dracut failed with exit status $status"; }
echo "inode and size while building:"; sort /tmp/flint-watch | uniq -c
[ "$(stat -c %i "$img")" != "$(head -n 1 <<< "$before" | cut -d' ' -f1)" ] || note "$img was overwritten in place"
states=$(sort -u /tmp/flint-watch | wc -l)
[ "$states" -le 2 ] || note "$img had $states different states during one build"
grep -q missing /tmp/flint-watch && note "$img was missing for a moment"
lsinitrd "$img" > /dev/null 2>&1 || note "the new initramfs can't be read"
left=$(find /boot -name '*.flint-new*')
[ -z "$left" ] || note "left behind: $left"
rm -f /tmp/flint-watch /tmp/flint-dracut.log

# ---- GRUB's menu: a kernel that isn't completely installed -------------------------------
/usr/lib/flint/check-grub-cfg "$cfg" || note "the current menu doesn't pass check-grub-cfg"
update-grub > /dev/null 2>&1 || note "update-grub failed"
before=$(id_of "$cfg")
update-grub > /dev/null 2>&1
[ "$(id_of "$cfg")" = "$before" ] || note "update-grub rewrote a menu that didn't change"
fake=/boot/vmlinuz-99.99-flint-test
cp "/boot/vmlinuz-$kver" "$fake"
# As dpkg leaves a kernel before its initramfs is made: its drivers are unpacked
# already. (Without them it counts as an undone kernel, which update-grub leaves
# out of the menu on purpose: 58-after-undo.)
mkdir -p /lib/modules/99.99-flint-test/kernel
update-grub || note "update-grub failed in the middle of a kernel update (dpkg would stop there)"
FLINT_STRICT=1 update-grub > /dev/null 2>&1
status=$?
[ "$status" = 4 ] || note "FLINT_STRICT=1 update-grub ended with $status, not 4"
rm -f "$fake"
[ "$(id_of "$cfg")" = "$before" ] || note "a kernel without an initramfs got into the menu"
rm -rf /lib/modules/99.99-flint-test

# ---- A kernel that its package keeps in /usr/lib/modules --------------------------------------
# (Debian's own script writes straight over the copy in /boot; Flint's, of the
# same name, must be the one that runs.)
hooks=$(run-parts --test /etc/kernel/postinst.d /usr/share/kernel/postinst.d)
grep -qx /etc/kernel/postinst.d/00-legacy-boot <<< "$hooks" \
    && ! grep -qx /usr/share/kernel/postinst.d/00-legacy-boot <<< "$hooks" \
    || { echo "$hooks"; note "Debian's script copies new kernels to /boot, not Flint's"; }
v=99.98-flint-test
mkdir -p /usr/lib/modules/$v
echo new > /usr/lib/modules/$v/vmlinuz; echo new > /usr/lib/modules/$v/config
echo old > /boot/vmlinuz-$v
inode=$(stat -c %i /boot/vmlinuz-$v)
DEB_MAINT_PARAMS="configure 1" /etc/kernel/postinst.d/00-legacy-boot $v /boot/vmlinuz-$v || note "copying a new kernel failed"
[ "$(cat /boot/vmlinuz-$v)$(cat /boot/config-$v)" = newnew ] || note "the new kernel isn't in /boot"
[ "$(stat -c %i /boot/vmlinuz-$v)" != "$inode" ] || note "the new kernel was written over the old one"
! find /boot -name '*.flint-new*' | grep . || note "copying a kernel left something behind"
/usr/lib/flint/boot-files names | grep -qx boot/vmlinuz-$v || note "Flint would take such a kernel for a stranger's file"
rm -rf /usr/lib/modules/$v /boot/vmlinuz-$v /boot/config-$v

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "initramfs, kernel and menu are swapped in one step; failed, cut-short and unfinished ones keep the old file"
