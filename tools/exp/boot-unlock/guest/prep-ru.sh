#!/bin/bash
# EXPERIMENT ONLY (tools/exp/boot-unlock). PW-K1's "us chosen with Russian as
# language": Debian's installer writes XKBLAYOUT="us,ru" with a group toggle
# for Russian. Build two initramfs images while /etc/default/keyboard says so:
#   initrd-R-mod.img  with 91flint-unlock (start-up keyboard us, the design + fix)
#   initrd-R-A.img    without it (only install_items /etc/default/keyboard)
# then restore /etc/default/keyboard and regenerate grub.cfg (05_flint_exp
# adds exp-R-* entries when the images exist).
set -e
ver=$(uname -r)
cp /etc/default/keyboard /root/keyboard.before-ru
cat > /etc/default/keyboard <<'K'
XKBMODEL="pc105"
XKBLAYOUT="us,ru"
XKBVARIANT=","
XKBOPTIONS="grp:alt_shift_toggle,grp_led:scroll"
BACKSPACE="guess"
K
cp /etc/flint/boot-keyboard /root/boot-keyboard.before-ru
printf 'XKBMODEL="pc105"\nXKBLAYOUT="us"\nXKBVARIANT=""\nXKBOPTIONS=""\n' > /etc/flint/boot-keyboard
dracut -q --force /boot/initrd-R-mod.img "$ver"
dracut -q --force --omit flint-unlock /boot/initrd-R-A.img "$ver"
for i in R-mod R-A; do
    echo "$i: default/keyboard: $(lsinitrd -f etc/default/keyboard /boot/initrd-$i.img | grep XKBLAYOUT)"
    echo "$i: cached kmap lines with Cyrillic: $(lsinitrd -f etc/console-setup/cached_UTF-8_del.kmap /boot/initrd-$i.img | grep -ciE 'cyrillic|U\+04[0-9a-f]{2}')"
    echo "$i: flint module present: $(lsinitrd /boot/initrd-$i.img | grep -c flint-boot-keyboard)"
done
cp /root/keyboard.before-ru /etc/default/keyboard
cp /root/boot-keyboard.before-ru /etc/flint/boot-keyboard
update-grub 2>&1 | grep -c 'exp: exp-R' || true
grep -o "exp-R-[A-Za-z-]*" /boot/grub/grub.cfg | sort -u
