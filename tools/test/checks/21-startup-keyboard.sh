#!/bin/bash
# The start-up keyboard and the hints are in the initramfs, and nothing else
# there can load another keymap (package flint-unlock; password-and-unlock.md
# §4.3; tests LA-2, PW-K1's "no setupcon"). The real prompt with many
# keyboards: 28-startup-keyboards.last.host.py.
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }

img=/boot/initrd.img-$(uname -r)
contents=$(lsinitrd "$img" 2>/dev/null) || fail "lsinitrd could not read $img"
has() { grep -qE "[[:space:]]$1( -> .*)?\$" <<< "$contents"; }

IFS=: read -r layout variant < <(/usr/lib/flint/boot-keyboard current)
kmap=etc/flint/kmaps/$layout${variant:+-$variant}.kmap
for f in etc/flint/boot-keyboard etc/flint/boot-hints "$kmap" \
         usr/lib/flint/flint-boot-keyboard usr/lib/flint/flint-boot-hints \
         usr/lib/systemd/system/systemd-cryptsetup@.service.d/flint-failure.conf; do
    has "$f" || note "the initramfs lacks $f"
done
for unit in flint-boot-keyboard flint-boot-hints; do
    has "(etc|usr/lib)/systemd/system/sysinit.target.wants/$unit.service" || note "$unit.service is not started in the initramfs"
done
for tool in loadkeys kbd_mode plymouth; do
    has "usr/s?bin/$tool" || note "the initramfs lacks $tool"
done
# Debian's console-setup module would load its own keymap after Flint's.
! grep -qE 'setupcon|cached_UTF-8' <<< "$contents" || note "console-setup is in the initramfs"
drop=$(lsinitrd -f usr/lib/systemd/system/systemd-cryptsetup@.service.d/flint-failure.conf "$img" 2>/dev/null)
grep -qx 'FailureAction=reboot' <<< "$drop" || note "a failed check start wouldn't restart the PC"

# The kernel command line names the keyboard, for ordinary starts too.
grep -qE "flint\.kbd=$layout${variant:+:$variant}( |\$)" /boot/grub/grub.cfg || note "the start-up menu has no flint.kbd=$layout"

# What ran at this start.
used=$(journalctl -b -o cat --no-pager -t flint-boot-keyboard | tail -n 1)
echo "at this start: $used"
grep -q 'keymap loaded: yes' <<< "$used" || note "the keymap wasn't loaded at this start"

# The hints: every text the prompt script may use, and safe to read by sh.
for h in HINT_CHANGED HINT_WRONG HINT_FOREIGN HINT_PROOF; do
    [ -n "$(sh -c ". /etc/flint/boot-hints; printf %s \"\$$h\"")" ] || note "/etc/flint/boot-hints has no $h"
done

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "start-up keyboard $layout${variant:+:$variant} and the hints are in the initramfs; no console-setup; failed check starts restart the PC"
