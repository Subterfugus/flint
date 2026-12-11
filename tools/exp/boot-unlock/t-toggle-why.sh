#!/bin/bash
# Why does Alt+Shift still toggle with the fix (exp-R-mod)? Read the journal of
# that boot and compare the maps in the initramfs.
. "$(dirname "$0")/env.sh"; . "$EXP/lib.sh"
M=${1:-bios}
vm_start $M || exit 1
reboot_to $M exp-R-mod
wait_prompt $M why-$M-prompt
type_pw $M $KEYS_us
unlocked $M 90 || { kv "why: no unlock"; exit 1; }
grun $M 'journalctl -b -o short-monotonic --no-pager | grep -iE "flint-boot-keyboard|setupcon|console-setup|loadkeys|kbd_mode" | head -20
echo "== /etc/flint/boot-keyboard on root:"; cat /etc/flint/boot-keyboard
I=/boot/initrd-R-mod.img; T=$(mktemp -d); cd $T
lsinitrd $I | grep -E "console-setup|flint|kmap|keyboard" | head -30
lsinitrd -f etc/flint/boot-keyboard $I | head -5
for f in etc/console-setup/cached_UTF-8_del.kmap etc/flint/kmaps/us.kmap; do lsinitrd -f $f $I > $(basename $f); echo "$f: $(wc -l < $(basename $f)) lines, toggles: $(grep -ciE "lock|Shift_Lock|AltGr_Lock|Ctrl_Lock|Shift.*Alt" $(basename $f))"; done
grep -iE "lock" cached_UTF-8_del.kmap | head -8
lsinitrd $I | grep -iE "udev/rules.d/.*console|console-setup" 
for f in $(lsinitrd $I | grep -oE "(usr/)?lib/udev/rules.d/[^ ]*console[^ ]*|[^ ]*setupcon[^ ]*|[^ ]*console-setup[^ ]*\.sh"); do echo "== $f"; lsinitrd -f $f $I | head -30; done'
vmquit $M
