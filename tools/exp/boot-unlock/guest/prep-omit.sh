#!/bin/bash
# EXPERIMENT ONLY (tools/exp/boot-unlock). W0.2 fix candidate 2: leave Debian's
# console-setup dracut module out, so 91flint-unlock is the only thing that
# loads a keymap. Built while /etc/default/keyboard = us,ru + Alt+Shift toggle
# (the Russian case where the cache-copy fix fails: setupcon --setup-dir then
# names the map tmpkbd.XXXXXX). Also repairs /etc/flint/boot-keyboard, which
# an earlier prep-ru.sh run overwrote with a bare "us".
set -e
ver=$(uname -r)
ls /usr/lib/dracut/modules.d | grep -i console
printf 'XKBMODEL="pc105"\nXKBLAYOUT="us"\nXKBVARIANT=""\nXKBOPTIONS=""\n' > /etc/flint/boot-keyboard
cp /etc/default/keyboard /root/keyboard.before-omit
printf 'XKBMODEL="pc105"\nXKBLAYOUT="us,ru"\nXKBVARIANT=","\nXKBOPTIONS="grp:alt_shift_toggle,grp_led:scroll"\nBACKSPACE="guess"\n' > /etc/default/keyboard
dracut -q --force --omit console-setup /boot/initrd-R-omit.img "$ver"
cp /root/keyboard.before-omit /etc/default/keyboard
echo "R-omit: console-setup files: $(lsinitrd /boot/initrd-R-omit.img | grep -c 'console-setup\|setupcon')  flint module: $(lsinitrd /boot/initrd-R-omit.img | grep -c flint-boot-keyboard)"
update-grub >/dev/null 2>&1
grep -o "exp-[RO]-[A-Za-z-]*" /boot/grub/grub.cfg | sort -u | tr '\n' ' '; echo
