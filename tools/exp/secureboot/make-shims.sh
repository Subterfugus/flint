#!/bin/bash
# Make single-signed copies of the image's dual-signed shim, to stand in for
# (a) the 2011-only shims of older Debian releases / older Flint sticks, and
# (b) the 2023-only shim Debian will ship next (Debian wiki SecureBoot/CAChanges).
# Same binary, one of its two Microsoft signatures removed. Writes $WORK/shims/.
set -euo pipefail
. "$(dirname "$0")/env.sh"
S=$WORK/shims; rm -rf "$S"; mkdir -p "$S"; cd "$S"
cp "$WORK/inspect/esp/EFI/BOOT/BOOTX64.EFI" dual.efi
pe-listsigs -x dual.efi > listsigs.txt

pe-addsigs -i dual.efi -o shim-2011only.efi -s dual.efi.sig1 --replace
pe-addsigs -i dual.efi -o shim-2023only.efi -s dual.efi.sig2 --replace
for f in shim-2011only.efi shim-2023only.efi; do
    echo "== $f"; sbverify --list "$f" 2>/dev/null | grep -E 'signature [0-9]|issuers' -A1 | grep -E 'signature|/C='
done
# Stick copies: a qcow2 overlay on the (read-only) image with the removable
# shim swapped, written through qemu-nbd. The image itself is never opened rw.
mkdir -p "$WORK/disks"
sudo modprobe nbd max_part=8
for s in 2011only 2023only; do
    d=$WORK/disks/shim-$s.qcow2; rm -f "$d"
    qemu-img create -q -f qcow2 -b "$IMAGE" -F raw "$d"
    sudo qemu-nbd -c /dev/nbd0 "$d"; sudo partprobe /dev/nbd0 2>/dev/null || true; sleep 1
    mkdir -p "$WORK/mnt"; sudo mount /dev/nbd0p2 "$WORK/mnt"
    sudo cp "shim-$s.efi" "$WORK/mnt/EFI/BOOT/BOOTX64.EFI"
    echo "$d: BOOTX64.EFI sha256 $(sudo sha256sum "$WORK/mnt/EFI/BOOT/BOOTX64.EFI" | cut -c1-16)…"
    sudo umount "$WORK/mnt"; sudo qemu-nbd -d /dev/nbd0 >/dev/null
done
