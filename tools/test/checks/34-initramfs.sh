#!/bin/bash
# The initramfs (the early-boot system that unlocks the stick) has no code
# that could assemble or resume the host PC's disks (flint-hostguard
# TESTS.md T8). It holds the public factory key exactly while the system still
# has that key (a dev image, or a stick that isn't set up yet).
# No graphics driver is in it, so the password prompt is drawn on the firmware's
# picture and never races a graphics card into Plymouth's text mode; Plymouth
# waits 3 s, not 8, for a card; the USB 3 driver for Renesas ports is in it
# (trial 1; overlay/etc/dracut.conf.d/10-flint.conf).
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

gpu=$(grep -E '/kernel/drivers/gpu/drm/.*/(amdgpu|radeon|nouveau|i915|xe|virtio-gpu|virtio_gpu|bochs|qxl|vmwgfx|cirrus-qemu|hyperv_drm|ast|mgag200)\.ko' <<< "$contents" || true)
[ -z "$gpu" ] || { echo "$gpu"; fail "the initramfs holds graphics drivers: the password prompt can fall back to plain text"; }
! grep -qE 'lib/firmware/(nvidia|amdgpu)/' <<< "$contents" || fail "the initramfs holds NVIDIA or AMD graphics firmware"
grep -qE 'xhci-pci-renesas\.ko' <<< "$contents" || fail "the initramfs lacks xhci-pci-renesas: sticks in Renesas USB 3 ports are not found"
conf=$(lsinitrd -f etc/plymouth/plymouthd.conf "$img" 2>/dev/null)
grep -qx 'DeviceTimeout=3' <<< "$conf" || { echo "$conf"; fail "the initramfs' plymouthd.conf does not shorten Plymouth's wait for a graphics card"; }
size=$(stat -c %s "$img")
echo "initramfs: $((size / 1048576)) MB"
[ "$size" -lt $((110 * 1048576)) ] || fail "the initramfs is $((size / 1048576)) MB; with graphics firmware it was 142 MB, without it should be well under 110 MB"

pass "no RAID/LVM/resume code; $key; no graphics drivers; Renesas USB 3 driver; Plymouth waits 3 s"
