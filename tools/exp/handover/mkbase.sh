#!/bin/bash
# Make the W0.3 test stick from the integrated dev image (host side, ~5 min).
#
# Usage: ./mkbase.sh [DEV-IMAGE]
#
# Produces in $EXP:
#   base.img       the "shipped" stick in state factory-slot-removed (HO §4.3 P4):
#                  partition 4 shrunk to system + 1 GiB with the build-plan
#                  recipe (HO §8.1 step 1), keyslot 1 = $PW (argon2id, prefer),
#                  factory slot killed, release-style kernel command line
#                  (no rd.luks.key, tries=0, rd.shell=0 rd.emergency=reboot).
#   base-factory.qcow2  same but BEFORE P4 (slots 0 + 1): an overlay of base.img with
#                  the saved header written back, for item 7
#   vk0.bin, hdr0.img, table0   the old (public) volume key, header and dm table
#   usr.sha256, fileset.sha256  checksums of /usr and of a 1 GiB known file set
#   marker                      the marker string written under the old key
# Guest additions (test only): /usr/local/lib/hx/*, hx-keyring.service.
set -euo pipefail
[ "$EUID" = 0 ] || exec sudo HOME="$HOME" bash "$0" "$@"
# mounts in a private mount namespace: a WSL session started meanwhile would
# otherwise copy them and keep the mapping busy after umount (seen 12:31)
[ -n "${HX_NS:-}" ] || exec env HX_NS=1 unshare -m --propagation private bash "$0" "$@"
. "$(dirname "$0")/env.sh"
SRC=${1:-$DEVIMG}
[ -r "$SRC" ] || die "no dev image"
[ ! -e /run/lock/flint-build.lock ] || ! flock -n /run/lock/flint-build.lock true || die "a build holds the lock"

W=$EXP/mk; mkdir -p "$W/mnt" "$W/boot"
IMG=$EXP/base.img
cleanup() {
    set +e
    umount "$W/mnt" "$W/boot" 2>/dev/null
    dmsetup remove --retry hx-base 2>/dev/null
    [ -n "${LOOP:-}" ] && losetup -d "$LOOP"
}
trap cleanup EXIT

rm -f "$EXP"/vk0.bin "$EXP"/hdr0.img "$EXP"/hdr-factory.img "$EXP"/table0 "$IMG.tmp"
log "copying $SRC (sparse)"
cp --sparse=always "$SRC" "$IMG.tmp"
LOOP=$(losetup -f --show -P "$IMG.tmp")
cryptsetup open --allow-discards --key-file "$FACTORY_KEY" "${LOOP}p4" hx-base
mount -o compress=zstd:1 /dev/mapper/hx-base "$W/mnt"       # top level: @, @home, @snapshots
R=$W/mnt/@

log "known file set (1 GiB random, 640 files) + manifests"
python3 - "$R/srv/hx-fileset" <<'PY'
import os, sys, random
d = sys.argv[1]; os.makedirs(d, exist_ok=True)
rnd = random.Random(1234)
total = 0; i = 0
while total < (1 << 30):
    size = rnd.choice([4096, 65536, 300000, 1 << 20, 3 << 20, 8 << 20])
    with open(f"{d}/f{i:04d}.bin", "wb") as f:
        f.write(os.urandom(size))
    total += size; i += 1
print(i, "files", total, "bytes")
PY
( cd "$R" && find srv/hx-fileset -type f -print0 | sort -z | xargs -0 sha256sum ) > "$EXP/fileset.sha256"
( cd "$R" && find usr -type f -print0 | sort -z | xargs -0 sha256sum ) > "$EXP/usr.sha256"
wc -l "$EXP/fileset.sha256" "$EXP/usr.sha256"
install -D -m 0644 "$EXP/fileset.sha256" "$R/usr/local/lib/hx/fileset.sha256"
install -D -m 0644 "$EXP/usr.sha256" "$R/usr/local/lib/hx/usr.sha256"

log "marker under the old key"
MARK="HXMARKER-OLDKEY-$(head -c6 /dev/urandom | od -An -tx1 | tr -d ' \n')"
echo "$MARK" > "$EXP/marker"
python3 -c 'import os,sys; m=(sys.argv[1]+"\n").encode(); sys.stdout.buffer.write(b"".join(m+os.urandom(4096-len(m)) for _ in range(512)))' "$MARK" > "$R/root/hx-marker.bin"

log "guest helpers"
install -d "$R/usr/local/lib/hx"
cp "$HX"/guest/* "$R/usr/local/lib/hx/"
chmod 0755 "$R"/usr/local/lib/hx/*.sh
install -m 0644 "$HX/guest/hx-keyring.service" "$R/etc/systemd/system/hx-keyring.service"
ln -sf /etc/systemd/system/hx-keyring.service "$R/etc/systemd/system/multi-user.target.wants/hx-keyring.service"
printf '%s' "$PW" > "$R/usr/local/lib/hx/pw"; chmod 0600 "$R/usr/local/lib/hx/pw"   # test only
grep -o 'subvol=@[^,]*,[^ ]*' "$R/etc/fstab" | head -1 | sed 's/^/fstab opts: /'

log "kernel config: $(grep -h BLK_DEV_WRITE_MOUNTED "$R"/boot/config-* 2>/dev/null || true)"
sync

log "shrink (HO §8.1 step 1, as written)"
ROOT_FREE=1G
btrfs filesystem sync "$W/mnt"
ALLOC=$(btrfs filesystem usage -b "$W/mnt" | awk '/Device allocated:/{print $3}')
TARGET=$(( (ALLOC + $(numfmt --from=iec "$ROOT_FREE") + 268435455) / 268435456 * 268435456 ))
log "allocated $ALLOC, target $TARGET"
btrfs filesystem resize "$TARGET" "$W/mnt"
btrfs filesystem usage -b "$W/mnt" | grep -E "Device size|allocated|Free"
umount "$W/mnt"

log "release-style kernel command line in grub.cfg"
mount "${LOOP}p3" "$W/boot"
cp "$W/boot/grub/grub.cfg" "$EXP/grub.cfg.orig"
sed -i -E 's# rd\.luks\.key=[^ ]+##g; s#(rd\.luks\.options=[^ ]*discard)#\1,tries=0#g; s#(rd\.dm=0)#\1 rd.shell=0 rd.emergency=reboot#g' "$W/boot/grub/grub.cfg"
grep -m1 -E '^\s*linux' "$W/boot/grub/grub.cfg" | sed 's/^/cmdline: /'
umount "$W/boot"

# Old state for item 4
cryptsetup luksDump --dump-volume-key --volume-key-file "$EXP/vk0.bin" --batch-mode --key-file "$FACTORY_KEY" "${LOOP}p4" >/dev/null
dmsetup table hx-base | awk -v k="$(od -An -tx1 -v "$EXP/vk0.bin" | tr -d ' \n')" '{$5=k; $7="DEV"; print}' > "$EXP/table0"
udevadm settle; sync
# a just-unmounted btrfs can hold the mapping for a moment ("Device or resource busy")
dmsetup remove --retry hx-base || { sleep 5; dmsetup remove --retry hx-base; }

P4_START=$(sgdisk -i 4 "$LOOP" | awk '/First sector/{print $3}')
P4_GUID=$(sgdisk -i 4 "$LOOP" | awk '/Partition unique GUID/{print $4}')
P4_END=$(( P4_START + (TARGET + 16*1024*1024) / 512 - 1 ))
log "P4 $P4_START..$P4_END ((P4_END+1) % 8 = $(( (P4_END + 1) % 8 )))"
losetup -d "$LOOP"; LOOP=
sgdisk --delete=4 --new=4:"$P4_START":"$P4_END" --typecode=4:8309 \
       --change-name=4:"Flint root" --partition-guid=4:"$P4_GUID" "$IMG.tmp" >/dev/null
truncate -s $(( (P4_END + 1) * 512 + 1024*1024 )) "$IMG.tmp"
sgdisk --move-second-header "$IMG.tmp" >/dev/null && sgdisk --verify "$IMG.tmp" | tail -2
ls -ls "$IMG.tmp"

log "keyslots: password slot 1 (argon2id, prefer), then kill factory slot 0"
LOOP=$(losetup -f --show -P "$IMG.tmp")
printf '%s' "$PW" | cryptsetup luksAddKey --key-file "$FACTORY_KEY" --new-keyfile - --new-key-slot 1 $FLINT_PBKDF_ARGS "${LOOP}p4"
cryptsetup config --priority prefer --key-slot 1 "${LOOP}p4"
cryptsetup luksHeaderBackup --header-backup-file "$EXP/hdr-factory.img" "${LOOP}p4"
printf '%s' "$PW" | cryptsetup luksKillSlot --key-file - "${LOOP}p4" 0
cryptsetup luksDump "${LOOP}p4" | sed -n '/Keyslots:/,/Tokens:/p' | grep -E "^\s+[0-9]+: |PBKDF|Memory|Time|Threads|Priority"
cryptsetup luksHeaderBackup --header-backup-file "$EXP/hdr0.img" "${LOOP}p4"
losetup -d "$LOOP"; LOOP=
mv "$IMG.tmp" "$IMG"
# base-factory differs from base only in the LUKS header (slots 0 and 1): a
# qcow2 overlay with the saved 16 MiB header written back (not a 6 GB copy).
rm -f "$EXP/base-factory.img" "$EXP/base-factory.qcow2"
qemu-img create -q -f qcow2 -b "$IMG" -F raw "$EXP/base-factory.qcow2"
qemu-io -f qcow2 -c "write -s $EXP/hdr-factory.img $(( P4_START * 512 )) 16M" "$EXP/base-factory.qcow2" >/dev/null
LOOP=$(losetup -f --show -P "$IMG")
cryptsetup luksDump "${LOOP}p4" | grep -cE "^\s+[0-9]+: luks2" | sed 's/^/base.img keyslots: /'
losetup -d "$LOOP"; LOOP=
chown -R "$(stat -c %u:%g "$FLINT")" "$FLINT/out"
result "mkbase: $(basename "$SRC") -> base.img $(du -h --apparent-size "$IMG" | cut -f1) (P4 $(( (P4_END - P4_START + 1) / 2048 )) MiB, btrfs $TARGET), marker $MARK"
