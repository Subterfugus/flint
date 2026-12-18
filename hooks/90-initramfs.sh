#!/bin/bash
# Rebuild the initramfs for every installed kernel with Flint's dracut settings
# (generic drivers + embedded factory key, see overlay/etc/dracut.conf.d/).
set -euo pipefail

for moddir in /lib/modules/*; do
    kver=$(basename "$moddir")
    [ -e "/boot/vmlinuz-$kver" ] || continue
    echo "Building initramfs for kernel $kver..."
    dracut --force --kver "$kver" "/boot/initrd.img-$kver"
done

# Make sure the factory key really made it into every initramfs.
# Dev builds unlock with it at every start; other builds need it for the
# start-up entry of first setup.
# (List the contents into a variable first: piping into "grep -q" can fail
# spuriously, because grep stops reading early.)
for img in /boot/initrd.img-*; do
    contents=$(lsinitrd "$img")
    if ! grep -q 'etc/flint/factory.key' <<<"$contents"; then
        echo "ERROR: $img does not contain the factory key" >&2
        exit 1
    fi
    # No graphics card may appear while the password is asked for, and a stick
    # in a Renesas USB 3 port must be found (overlay/etc/dracut.conf.d/10-flint.conf).
    if grep -E 'drivers/gpu/drm/.*/(amdgpu|radeon|nouveau|i915|xe)\.ko|lib/firmware/(nvidia|amdgpu)/' <<<"$contents" >&2; then
        echo "ERROR: $img contains graphics drivers or their firmware" >&2
        exit 1
    fi
    if ! grep -q 'xhci-pci-renesas\.ko' <<<"$contents"; then
        echo "ERROR: $img lacks the USB driver xhci-pci-renesas" >&2
        exit 1
    fi
    # Without Flint's start-up picture every start asks for the password in one
    # line of plain text (flint-theme's update-boot-splash).
    for part in 'plymouth/themes/flint/flint\.plymouth' 'plymouth/themes/flint/entry\.png' 'plymouth/two-step\.so' \
                'flint/startup/obsidian\.png' 'noto/NotoSans-Regular\.ttf' 'noto/NotoSans-Bold\.ttf' 'noto/NotoSansMono-Regular\.ttf'; do
        if ! grep -q "$part" <<<"$contents"; then
            echo "ERROR: $img lacks the start-up picture ($part)" >&2
            exit 1
        fi
    done
    # (The "x" as well: without it there is no password box.)
    if ! grep -qE '^-rwxr-xr-x .*usr/lib/flint/flint-boot-ask$' <<<"$contents"; then
        echo "ERROR: $img lacks the password box's program, or it can't be started" >&2
        exit 1
    fi
    echo "$img: $(($(stat -c %s "$img") / 1048576)) MB"
done
