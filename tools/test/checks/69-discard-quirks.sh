#!/bin/bash
# The discard quirk list works: a stick model on it gets no discard (TRIM).
# The list is empty in v1, so this adds the VM's own stick to a test rule in
# /run (the same line packages/flint-system/prepare.sh writes), checks the
# kernel stopped offering discard for it, then puts everything back.
. "$FLINT_REPO/tools/test/lib/common.sh"

rules=/usr/lib/udev/rules.d/60-flint-discard-quirks.rules
[ -f "$rules" ] || fail "no $rules"
[ -f /usr/share/flint/discard-quirks.txt ] || fail "no /usr/share/flint/discard-quirks.txt"
cat "$rules"
udevadm verify "$rules" 2>&1 || fail "udev doesn't accept $rules"

# / -> its dm device -> the partition under it -> the partition's disk (sysfs).
src=$(findmnt -no SOURCE / | sed 's/\[.*//')
node=$(readlink -f "/sys/dev/block/$(stat -Lc '%Hr:%Lr' "$src")")
for _ in 1 2 3 4; do
    slave=$(ls -d "$node"/slaves/* 2>/dev/null | head -n1)
    if [ -n "$slave" ]; then node=$(readlink -f "$slave")
    elif [ -e "$node/partition" ]; then node=$(dirname "$node")
    else break; fi
done
disk=$(basename "$node")
echo "/ is on $src, disk $disk"
[ -e "/sys/block/$disk" ] || fail "couldn't find the stick's disk"
sd=$(ls -d /sys/block/$disk/device/scsi_disk/* 2>/dev/null | head -n1)
[ -n "$sd" ] || skip "the stick is not a SCSI/USB disk here"
usb=$(udevadm info -a "/sys/block/$disk" |sed -n 's/.*ATTRS{idVendor}=="\(.*\)"/\1/p' | head -n1)
prod=$(udevadm info -a "/sys/block/$disk" | sed -n 's/.*ATTRS{idProduct}=="\(.*\)"/\1/p' | head -n1)
[ -n "$usb" ] && [ -n "$prod" ] || fail "no USB vendor/product for $disk"
orig=$(cat "$sd/provisioning_mode")
echo "stick $disk = $usb:$prod, provisioning_mode $orig"
test_rule=/run/udev/rules.d/60-flint-discard-quirks-test.rules
mkdir -p /run/udev/rules.d
trap 'rm -f "$test_rule"; udevadm control --reload; echo "$orig" > "$sd/provisioning_mode"' EXIT
echo "ACTION==\"add|change\", SUBSYSTEM==\"scsi_disk\", ATTRS{idVendor}==\"$usb\", ATTRS{idProduct}==\"$prod\", ATTR{provisioning_mode}=\"disabled\"" > "$test_rule"
udevadm control --reload
udevadm trigger --action=change --settle "$sd"
now=$(cat "$sd/provisioning_mode"); dmax=$(cat /sys/block/$disk/queue/discard_max_bytes)
echo "after the quirk rule: provisioning_mode $now, discard_max_bytes $dmax"
[ "$now" = disabled ] || fail "the quirk rule didn't turn discard off ($now)"
[ "$dmax" = 0 ] || fail "the kernel still offers discard ($dmax bytes)"
pass "quirk list installed; a listed stick gets provisioning_mode=disabled, no discard"
