#!/bin/bash
# Re-install the experiment's dracut module and GRUB script from /run/exp-guest
# and rebuild the initramfs (atomically, as first-boot-handover.md §4.2 step 4).
set -euo pipefail
G=/run/exp-guest; ver=$(uname -r)
rm -rf /usr/lib/dracut/modules.d/91flint-unlock; cp -r $G/91flint-unlock /usr/lib/dracut/modules.d/
chmod 0644 /usr/lib/dracut/modules.d/91flint-unlock/*; chmod 0755 /usr/lib/dracut/modules.d/91flint-unlock/*.sh
install -m 0755 $G/05_flint_exp /etc/grub.d/05_flint_exp
cp $G/boot-hints /etc/flint/boot-hints
dracut -q --force /boot/initrd.img-$ver.new "$ver" 2>&1 | grep -v '^Creating' || true
sync -f /boot; mv -f /boot/initrd.img-$ver.new /boot/initrd.img-$ver; sync -f /boot
update-grub 2>&1 | tail -1
lsinitrd -f usr/lib/flint/flint-boot-keyboard /boot/initrd.img-$ver | grep -c cached_UTF-8
