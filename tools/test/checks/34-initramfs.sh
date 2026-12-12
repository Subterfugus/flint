#!/bin/bash
# The initramfs (the early-boot system that unlocks the stick) has no code
# that could assemble or resume the host PC's disks (flint-hostguard
# TESTS.md T8). It holds the public factory key exactly while the system still
# has that key (a dev image, or a stick that isn't set up yet).
# smoke-timeout: 240
. "$FLINT_REPO/tools/test/lib/common.sh"

img=/boot/initrd.img-$(uname -r)
[ -f "$img" ] || fail "no $img"
contents=$(lsinitrd "$img" 2>/dev/null) || fail "lsinitrd could not read $img"
echo "$(wc -l <<< "$contents") entries in $img"

bad=$(grep -E 'sbin/mdadm|sbin/mdmon|sbin/lvm|/lvm\.conf|hibernate-resume' <<< "$contents" || true)
[ -z "$bad" ] || { echo "$bad"; fail "the initramfs contains RAID/LVM/resume code"; }

if [ -e /etc/flint/factory.key ]; then
    grep -q 'etc/flint/factory.key' <<< "$contents" || fail "the initramfs lacks the factory key, so this image can't unlock"
    key="factory key inside, as in /etc/flint"
else
    ! grep -q 'etc/flint/factory.key' <<< "$contents" || fail "the initramfs still holds the factory key"
    key="no factory key"
fi
pass "no RAID/LVM/resume code; $key"
