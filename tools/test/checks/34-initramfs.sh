#!/bin/bash
# The initramfs (the early-boot system that unlocks the stick) has no code
# that could assemble or resume the host PC's disks (flint-hostguard
# TESTS.md T8), and it carries the keyboard layout so the disk-password
# prompt types what the user expects.
# smoke-timeout: 240
. "$FLINT_REPO/tools/test/lib/common.sh"

img=/boot/initrd.img-$(uname -r)
[ -f "$img" ] || fail "no $img"
contents=$(lsinitrd "$img" 2>/dev/null) || fail "lsinitrd could not read $img"
echo "$(wc -l <<< "$contents") entries in $img"

bad=$(grep -E 'sbin/mdadm|sbin/mdmon|sbin/lvm|/lvm\.conf|hibernate-resume' <<< "$contents" || true)
[ -z "$bad" ] || { echo "$bad"; fail "the initramfs contains RAID/LVM/resume code"; }

grep -q 'etc/default/keyboard' <<< "$contents" || fail "the initramfs lacks /etc/default/keyboard"
echo "keyboard layout in the initramfs: $(lsinitrd -f etc/default/keyboard "$img" 2>/dev/null | grep XKBLAYOUT)"
pass "no RAID/LVM/resume code; keyboard layout included"
