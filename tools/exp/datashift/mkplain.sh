#!/bin/bash
# W0.8: make the "shipped unencrypted" test stick from the W0.3 dev image
# (host side, a few minutes). The image is only read.
#
# Produces $EXP/plain.img: the dev image with
#   - partition 4 holding the root as a PLAIN btrfs of the W0.3 shipped size
#     (7,784,628,224 bytes = 7.25 GiB, with W0.3's 1 GiB known file set and
#     the /usr manifest), and the partition 32 MiB longer than the filesystem
#     (HO §13: the last 32 MiB must hold no data);
#   - a prototype initramfs step (dracut module 90flint-ds, below) that, when
#     partition 4 is a plain btrfs, runs the proposal's
#     `cryptsetup reencrypt --encrypt --init-only --reduce-device-size 32M`
#     with a fixed LUKS UUID, before anything opens or mounts the root;
#   - the kernel command line: root=/dev/mapper/luks-$U (no factory key),
#     rd.luks.uuid=$U, tries=0, rd.shell=0 rd.emergency=reboot as W0.3's base.
# The password for the new keyslot comes from /etc/flint-ds.pw in the
# initramfs: TEST ONLY (item 5 says where the real one must come from).
set -euo pipefail
[ "$EUID" = 0 ] || exec sudo HOME="$HOME" bash "$0" "$@"
[ -n "${HX_NS:-}" ] || exec env HX_NS=1 unshare -m --propagation private bash "$0" "$@"
. "$(dirname "$0")/env.sh"
SRC=${1:-$DEVIMG}
TARGET=7784628224            # W0.3's shipped root (btrfs size), a 16 MiB multiple
U=${LUKS_UUID:-5f1e7c2a-0d8b-4c39-9a51-3b2f6e4d8c10}
W=$EXP/mk; mkdir -p "$W/mnt"
IMG=$EXP/plain.img
cleanup() {
    set +e
    for m in "$W/mnt/@/boot" "$W/mnt/@/dev" "$W/mnt/@/proc" "$W/mnt/@/sys" "$W/mnt/@/run" "$W/mnt"; do umount "$m" 2>/dev/null; done
    dmsetup remove --retry hx-src 2>/dev/null
    [ -n "${LOOP:-}" ] && losetup -d "$LOOP"
}
trap cleanup EXIT
space mkplain
log "copying $SRC (sparse)"
cp --sparse=always "$SRC" "$IMG.tmp"
LOOP=$(losetup -f --show -P "$IMG.tmp")
cryptsetup open --allow-discards --key-file "$FACTORY_KEY" "${LOOP}p4" hx-src
mount -o compress=zstd:1 /dev/mapper/hx-src "$W/mnt"
R=$W/mnt/@

log "known file set (as W0.3: 1 GiB random, seed 1234) + manifests"
python3 - "$R/srv/hx-fileset" <<'PY'
import os, sys, random
d = sys.argv[1]; os.makedirs(d, exist_ok=True)
rnd = random.Random(1234); total = 0; i = 0
while total < (1 << 30):
    size = rnd.choice([4096, 65536, 300000, 1 << 20, 3 << 20, 8 << 20])
    open(f"{d}/f{i:04d}.bin", "wb").write(os.urandom(size)); total += size; i += 1
print(i, "files", total, "bytes")
PY
install -d "$R/usr/local/lib/hx"
( cd "$R" && find srv/hx-fileset -type f -print0 | sort -z | xargs -0 sha256sum ) > "$R/usr/local/lib/hx/fileset.sha256"
( cd "$R" && find usr -path usr/local/lib/hx -prune -o -type f -print0 | sort -z | xargs -0 sha256sum ) > "$R/usr/local/lib/hx/usr.sha256"
cp "$HX"/guest/* "$R/usr/local/lib/hx/"; chmod 0755 "$R"/usr/local/lib/hx/*.sh
printf '%s' "$PW" > "$R/usr/local/lib/hx/pw"; chmod 0600 "$R/usr/local/lib/hx/pw"   # test only

log "prototype initramfs step (dracut module 90flint-ds)"
P4_GUID=$(sgdisk -i 4 "$LOOP" | awk '/Partition unique GUID/{print tolower($4)}')
MD=$R/usr/lib/dracut/modules.d/90flint-ds; install -d "$MD"
cat > "$MD/module-setup.sh" <<'EOM'
#!/bin/bash
check() { return 0; }
depends() { echo systemd crypt; }
install() {
    inst_multiple cryptsetup blkid udevadm
    inst_simple "$moddir/flint-ds-init.sh" /usr/lib/flint/flint-ds-init.sh
    inst_simple "$moddir/flint-ds-init.service" "$systemdsystemunitdir/flint-ds-init.service"
    inst_simple /etc/flint-ds.conf
    inst_simple /etc/flint-ds.pw
    mkdir -p "$initdir$systemdsystemunitdir/initrd.target.wants"
    ln -sf ../flint-ds-init.service "$initdir$systemdsystemunitdir/initrd.target.wants/flint-ds-init.service"
}
EOM
cat > "$MD/flint-ds-init.sh" <<'EOM'
#!/bin/sh
# W0.8 prototype: if the root partition is still a plain btrfs, start encrypting
# it (HO §13). Runs before anything opens or mounts the root.
. /etc/flint-ds.conf
DEV=/dev/disk/by-partuuid/$PARTUUID
k() { echo "flint-ds: $*" > /dev/kmsg; }
T=$(blkid -p -o value -s TYPE "$DEV" 2>/dev/null)
k "$DEV is ${T:-unrecognised}"
[ "$T" = btrfs ] || exit 0
cd /run || exit 1
t0=$(date +%s)
cryptsetup reencrypt --encrypt --init-only --reduce-device-size 32M --sector-size 4096 \
    --label flint-root --uuid "$LUKSUUID" --batch-mode \
    --pbkdf argon2id --pbkdf-memory 524288 --pbkdf-parallel 4 --pbkdf-force-iterations 4 \
    --key-file /etc/flint-ds.pw "$DEV" > /run/flint-ds.log 2>&1
rc=$?
k "init-only rc=$rc in $(( $(date +%s) - t0 )) s: $(tr '\n' ' ' < /run/flint-ds.log)"
udevadm trigger --action=change "$DEV"; udevadm settle
exit $rc
EOM
DEVU=$(systemd-escape --path --suffix=device "/dev/disk/by-partuuid/$P4_GUID")
CSU=systemd-cryptsetup@$(systemd-escape "luks-$U").service
cat > "$MD/flint-ds-init.service" <<EOM
[Unit]
Description=Flint: start encrypting the plain root (W0.8 prototype)
DefaultDependencies=no
Requires=$DEVU
After=$DEVU
Before=cryptsetup-pre.target $CSU sysroot.mount
Wants=cryptsetup-pre.target
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/lib/flint/flint-ds-init.sh
EOM
chmod 0755 "$MD"/*.sh
printf 'PARTUUID=%s\nLUKSUUID=%s\n' "$P4_GUID" "$U" > "$R/etc/flint-ds.conf"
printf '%s' "$PW" > "$R/etc/flint-ds.pw"; chmod 0600 "$R/etc/flint-ds.pw"
echo 'add_dracutmodules+=" flint-ds "' > "$R/etc/dracut.conf.d/95-flint-ds.conf"
rm -f "$R/etc/dracut.conf.d/90-flint-factory-key.conf"

log "rebuild the initramfs in a chroot"
mount "${LOOP}p3" "$R/boot"
for m in dev proc sys run; do mount --bind "/$m" "$R/$m"; done
KV=$(ls "$R/lib/modules" | head -n1)
chroot "$R" dracut -q -f "/boot/initrd.img-$KV" "$KV"
chroot "$R" lsinitrd "/boot/initrd.img-$KV" | grep -E 'cryptsetup$|flint-ds|factory' | awk '{print $NF}' | tr '\n' ' '; echo
log "kernel command line"
cp "$R/boot/grub/grub.cfg" "$EXP/grub.cfg.orig"
OLDU=$(grep -o -m1 'rd.luks.uuid=[^ ]*' "$R/boot/grub/grub.cfg" | cut -d= -f2)
sed -i -E "s#root=UUID=[^ ]+#root=/dev/mapper/luks-$U#g; s# rd\.luks\.key=[^ ]+##g; s#$OLDU#$U#g; s#(rd\.luks\.options=[^ ]*discard)#\1,tries=0#g; s#(rd\.dm=0)#\1 rd.shell=0 rd.emergency=reboot#g" "$R/boot/grub/grub.cfg"
grep -m1 -E '^\s*linux' "$R/boot/grub/grub.cfg" | sed 's/^/cmdline: /'
for m in boot dev proc sys run; do umount "$R/$m"; done
sync

log "shrink to the W0.3 shipped size"
btrfs filesystem sync "$W/mnt"
btrfs filesystem resize "$TARGET" "$W/mnt" >/dev/null
btrfs filesystem usage -b "$W/mnt" | grep -E "Device size|allocated:"
umount "$W/mnt"; udevadm settle

log "write the plain root over the partition head (forward copy, 16 MiB behind the read)"
dd if=/dev/mapper/hx-src of="${LOOP}p4" bs=16M count=$((TARGET / 16777216)) iflag=direct oflag=direct status=none
dmsetup remove --retry hx-src
P4_START=$(sgdisk -i 4 "$LOOP" | awk '/First sector/{print $3}')
P4_END=$(( P4_START + (TARGET + 32 * 1048576) / 512 - 1 ))
losetup -d "$LOOP"; LOOP=
sgdisk --delete=4 --new=4:"$P4_START":"$P4_END" --typecode=4:8300 \
       --change-name=4:"Flint root" --partition-guid=4:"$P4_GUID" "$IMG.tmp" >/dev/null
truncate -s $(( (P4_END + 1) * 512 + 1024 * 1024 )) "$IMG.tmp"
sgdisk --move-second-header "$IMG.tmp" >/dev/null
LOOP=$(losetup -f --show -r -P "$IMG.tmp")
log "P4: $(blkid -p -o export "${LOOP}p4" | grep -E '^(TYPE|UUID|LABEL)=' | tr '\n' ' ') $(( $(blockdev --getsize64 "${LOOP}p4") / 1048576 )) MiB"
btrfs check --readonly "${LOOP}p4" 2>&1 | tail -n2
losetup -d "$LOOP"; LOOP=
mv "$IMG.tmp" "$IMG"
chown -R "$(stat -c %u:%g "$FLINT")" "$EXP"
result "mkplain: $(basename "$SRC") -> plain.img $(du -h --apparent-size "$IMG" | cut -f1) ($(du -h "$IMG" | cut -f1) used), P4 = plain btrfs $TARGET + 32 MiB, LUKS UUID to be $U"
