#!/bin/bash
# The start-up menu when something goes wrong (packages/flint-boot;
# updates-and-recovery.md §7.3 and §7.4, decisions D5 and M3): GRUB's counter,
# "previous version of Linux", "basic graphics", and what a good start and a new
# kernel do. Nothing is started here; 39-failed-starts does that. The Undo entry:
# 58-undo-copies.
# smoke-timeout: 300
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }
cfg=/boot/grub/grub.cfg
env=/boot/grub/grubenv
kver=$(uname -r)
old=0.0.1-flint-test
tmp=$(mktemp -d)
cleanup() {
    rm -rf "${tmp:?}"
    rm -f /boot/vmlinuz-0.0.1-flint-test /boot/initrd.img-0.0.1-flint-test
}
trap cleanup EXIT
value() { grub-editenv $env list | sed -n "s/^$1=//p"; }
menu() { FLINT_VAR=$tmp/var FLINT_ETC=$tmp/etc grub-mkconfig 2> /dev/null; }
entry() { awk -v p="$2" '/^menuentry / {on = index($0, p) > 0} on {print} /^}/ {on = 0}' <<< "$1"; }
options_of() { sed -n 's/^\tlinux\t[^ ]* //p' <<< "$1" | tr ' ' '\n' | grep -v '^$' | sort; }

# ---- The menu of a finished stick ------------------------------------------------------
grep -q 'smbios --type 1 --get-string 5 --set flint_model' $cfg || note "GRUB doesn't look which model of PC this is"
grep -q 'get-uuid' $cfg && note "GRUB still reads the PC's own ID"
grep -q 'save_env flint_tries' $cfg || note "GRUB doesn't count the starts"
[ "$(grep -n 'save_env flint_tries' $cfg | cut -d: -f1)" -gt "$(grep -n 'set default="${saved_entry}"' $cfg | cut -d: -f1)" ] \
    || note "the counter comes before GRUB's default is set"
[ "$(grep -c -- '--id flint-safe-graphics {' $cfg)" = 1 ] || note "no entry for basic graphics"
# A kernel that can't be loaded leads on by itself (audit D7): GRUB's fallback
# takes the entries' numbers, counted at the top of the menu from 0.
top=$(awk '/^(menuentry|submenu) / {print n++, $0}' $cfg)
fb=$(sed -n 's/^set fallback="\([0-9 ]*\)"$/\1/p' $cfg)
safe_n=$(grep -- '--id flint-safe-graphics ' <<< "$top" | cut -d' ' -f1)
prev_n=$(grep -- '--id flint-previous ' <<< "$top" | cut -d' ' -f1)
[ "$fb" = "$(echo $prev_n $safe_n)" ] || note "GRUB's fallback is '$fb', not the previous kernel and basic graphics ($prev_n $safe_n)"
[ "$(grep -n 'uefi-firmware' $cfg | head -n 1 | cut -d: -f1)" -gt "$(grep -n -- '--id flint-safe-graphics ' $cfg | cut -d: -f1)" ] 2> /dev/null \
    || ! grep -q uefi-firmware $cfg || note "the firmware-settings entry, which only some PCs have, comes before Flint's own"
normal=$(entry "$(cat $cfg)" "'gnulinux-simple-")
options_of "$normal" | grep -qxF '$flint_gfx' || note "the normal entry ignores what is known about the PC's graphics"
diff <(options_of "$(entry "$(cat $cfg)" '--id flint-safe-graphics ')") \
     <( { options_of "$normal" | grep -vxF '$flint_gfx'; printf 'nomodeset\nflint.safegfx=1\n'; } | sort) \
    || note "basic graphics differs from the normal entry in other ways than it should"

# ---- With a previous kernel ---------------------------------------------------------------
mkdir -p "$tmp/var/handover" "$tmp/etc"
cp "/boot/vmlinuz-$kver" /boot/vmlinuz-0.0.1-flint-test
echo test > /boot/initrd.img-0.0.1-flint-test
echo "$old" > "$tmp/var/kernel-ok"
menu > "$tmp/previous"
grub-script-check "$tmp/previous" || note "GRUB can't read the menu with a previous kernel"
e=$(entry "$(cat "$tmp/previous")" '--id flint-previous ')
echo "$e"
grep -q "/vmlinuz-$old " <<< "$e" && options_of "$e" | grep -qx flint.fallback=1 || note "flint-previous doesn't start the previous kernel"
grep -q 'set default=flint-previous' "$tmp/previous" || note "failed starts don't lead to the previous kernel"
[[ $(grep -m 1 '^menuentry ' "$tmp/previous") == *gnulinux-simple-* ]] || note "the normal entry is no longer the first"
echo "$kver" > "$tmp/var/kernel-ok"
menu > "$tmp/same"
# The newest one has worked: the one to go back to is the next newest (on a new
# stick, Debian 13's own kernel beside the one from backports).
next=$(for k in /boot/vmlinuz-*; do echo "${k#/boot/vmlinuz-}"; done | sort -V | grep -vxF "$(cd /boot && printf '%s\n' vmlinuz-* | sed 's/^vmlinuz-//' | sort -V | tail -n 1)" | tail -n 1)
grep -q "/vmlinuz-$next " <<< "$(entry "$(cat "$tmp/same")" '--id flint-previous ')" || note "the way back isn't the next newest kernel ($next)"
grep -q 'set default=flint-previous' "$tmp/same" || note "failed starts don't lead to the next newest kernel"
rm -f "$tmp/var/kernel-ok"
[ "$(menu)" = "$(cat "$tmp/same")" ] || note "a stick without a good start yet has no way back"
# Only one kernel (the others are hidden, as update-grub does it).
FLINT_VAR=$tmp/var FLINT_ETC=$tmp/etc unshare --mount --propagation private bash -c '
    for k in /boot/vmlinuz-*; do [ "$k" = "/boot/vmlinuz-'"$kver"'" ] || mount --bind /dev/null "$k"; done
    grub-mkconfig 2> /dev/null' > "$tmp/one"
! grep -q -- '--id flint-previous ' "$tmp/one" || note "a single kernel is offered as its own previous one"
grep -q 'set default=flint-safe-graphics' "$tmp/one" || note "without a previous kernel, failed starts don't lead to basic graphics"
echo 'phase=factory' > "$tmp/var/handover/state"
echo "$old" > "$tmp/var/kernel-ok"
menu > "$tmp/setup"
grub-script-check "$tmp/setup" || note "GRUB can't read the menu during setup"
grep -qE -- '--id flint-(previous|undo|safe-graphics) ' "$tmp/setup" && note "entries that can't unlock the stick during setup"
grep -q 'set default=flint-' "$tmp/setup" && note "failed starts lead away from setup"

# ---- A new kernel gets a fresh try ------------------------------------------------------------
# (The real hook, called as the kernel's package does.)
grub-editenv $env set saved_entry=flint-previous flint_tries=2
/etc/kernel/postinst.d/zz-flint-default "$old" /boot/vmlinuz-$old
[ "$(value saved_entry)" = flint-previous ] || note "an older kernel reset the choice"
/etc/kernel/postinst.d/zz-flint-default "$kver" "/boot/vmlinuz-$kver"
[ -z "$(value saved_entry)$(value flint_tries)" ] || note "a new kernel doesn't get a fresh try"
grub-editenv $env set saved_entry=flint-setup
/etc/kernel/postinst.d/zz-flint-default "$kver" "/boot/vmlinuz-$kver"
[ "$(value saved_entry)" = flint-setup ] || note "a new kernel during setup made the stick unable to start"
grub-editenv $env unset saved_entry
rm -f /boot/vmlinuz-0.0.1-flint-test /boot/initrd.img-0.0.1-flint-test

# ---- A good start ---------------------------------------------------------------------------------
for unit in flint-boot-ok.service flint-graphics-watchdog.service flint-graphics-ready.service; do
    for target in graphical flint-setup; do
        [ -L /etc/systemd/system/$target.target.wants/$unit ] || note "$unit isn't switched on for $target.target"
    done
done
systemctl stop flint-boot-ok.service
grub-editenv $env set flint_tries=1
rm -f /var/lib/flint/kernel-ok
FLINT_BOOT_OK_AFTER=10 /usr/lib/flint/boot-ok
[ "$(cat /var/lib/flint/kernel-ok)" = "$kver" ] || note "a good start doesn't note its kernel"
[ -z "$(value flint_tries)" ] || note "a good start doesn't end the count"

# ---- Remembering this PC ------------------------------------------------------------------------------
gfx=/usr/lib/flint/pc-graphics
echo "this PC: $(cat /sys/class/dmi/id/sys_vendor 2>&1) / $(cat /sys/class/dmi/id/product_name 2>&1), would try $($gfx suggest) first"
$gfx remember hybrid picture; status=$?
case $status in
    0)  [ "$($gfx show)" = hybrid ] || note "pc-graphics doesn't remember"
        id=$(cat /sys/class/dmi/id/product_uuid 2>/dev/null | tr A-F a-f)
        [ -z "$id" ] || ! find /boot/grub/flint-graphics | tr A-F a-f | grep -qF "${id:0:8}" \
            || note "the PC's own ID is written in /boot"
        ! $gfx remember basic starts 2> /dev/null || note "a PC can be remembered because of its count of starts alone"
        $gfx remember basic chosen; $gfx new-kernel
        [ "$($gfx show):$($gfx reason)" = basic:chosen ] || note "a new kernel made Flint forget what the person chose for this PC"
        $gfx remember basic picture; $gfx new-kernel
        [ -z "$($gfx show)" ] || note "a new kernel doesn't get a fresh try with this PC's graphics"
        $gfx remember basic picture; $gfx forget
        [ -z "$($gfx show)" ] || note "pc-graphics doesn't forget" ;;
    3)  echo "(the VM doesn't say which model it is)" ;;
    *)  note "pc-graphics remember ended with $status" ;;
esac
for action in org.flint.graphics org.flint.graphics.keep org.flint.graphics.kernel; do
    pkaction --action-id $action --verbose | grep -q 'implicit active: *yes' || note "no permission rule $action: a button in the graphics notice asks for a password"
done

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "counter, previous kernel and basic graphics are in the menu when they should be; a good start and a new kernel reset them"
