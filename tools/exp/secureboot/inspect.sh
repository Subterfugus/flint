#!/bin/bash
# Record what the image's boot chain is signed with: sbverify --list of the
# removable shim, GRUB and the kernel, their .sbat sections, and the package
# versions. Reads the image through a read-only loop device; writes only $WORK.
set -euo pipefail
. "$(dirname "$0")/env.sh"
OUT=$WORK/inspect; rm -rf "$OUT"; mkdir -p "$OUT/esp" "$OUT/boot"
echo "image: $IMAGE"
LOOP=$(sudo losetup -r -P -f --show "$IMAGE")
trap 'sudo umount -q "$OUT/mnt" 2>/dev/null || true; sudo losetup -d "$LOOP"' EXIT
mkdir -p "$OUT/mnt"
sudo mount -o ro "${LOOP}p2" "$OUT/mnt"; sudo find "$OUT/mnt" -type f -printf "%P\n" | sort > "$OUT/esp-files.txt"; sudo cp -r "$OUT/mnt/." "$OUT/esp/"; sudo umount "$OUT/mnt"
sudo mount -o ro "${LOOP}p3" "$OUT/mnt"; sudo find "$OUT/mnt" -maxdepth 1 -type f -printf "%P\n" | sort > "$OUT/boot-files.txt"
sudo cp "$OUT/mnt"/vmlinuz-* "$OUT/boot/"; sudo umount "$OUT/mnt"
sudo chown -R "$(id -u):$(id -g)" "$OUT"
echo "== ESP files"; cat "$OUT/esp-files.txt"
sbat() { objcopy -O binary --only-section=.sbat "$1" /dev/stdout 2>/dev/null | tr -d '\0'; }
for f in "$OUT"/esp/EFI/BOOT/*.EFI "$OUT"/esp/EFI/BOOT/*.efi "$OUT"/boot/vmlinuz-*; do
    [ -f "$f" ] || continue
    echo; echo "== ${f#$OUT/}  sha256 $(sha256sum < "$f" | cut -c1-16)…"
    sbverify --list "$f" 2>&1 | sed 's/^/   /'
    echo "   -- .sbat:"; sbat "$f" | sed 's/^/   /'
done
# Which Microsoft CA each signature chains to (sbverify --cert per CA).
echo; echo "== chain check (sbverify --cert)"
for f in "$OUT"/esp/EFI/BOOT/BOOTX64.EFI; do
    for ca in MicrosoftCorporationUEFICA2011 MicrosoftUEFICA2023; do
        openssl x509 -in "$CERTS/$ca.pem" -out "$OUT/$ca.pem" 2>/dev/null
        if sbverify --cert "$OUT/$ca.pem" "$f" >/dev/null 2>&1; then r=VERIFIES; else r=no; fi
        echo "   ${f#$OUT/} against $ca: $r"
    done
done
