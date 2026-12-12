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
done
