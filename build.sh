#!/bin/bash
# =============================================================================
#  build.sh: builds the Flint disk image.
#
#  Usage:   sudo ./build.sh
#  Output:  out/flint-<date>.img      raw disk image (write it to a USB stick,
#                                     or test it with tools/run-vm.sh)
#           out/flint-<date>.img.zst  the same image, compressed
#
#  What it does (see SPEC.md "Build system" for the why):
#    1. mmdebstrap builds a Debian 13 "trixie" system in out/work/rootfs.
#    2. Our files from overlay/ are copied in, Flint's own packages
#       (packages/flint-*) are built and installed, then hooks/*.sh run inside it.
#    3. A sparse image file is partitioned (BIOS boot, EFI, /boot, LUKS root),
#       the root is encrypted with the factory key and formatted as btrfs,
#       and the system is copied in.
#    4. GRUB is installed for legacy BIOS and for UEFI (with Secure Boot).
#    5. The image is compressed with zstd.
#
#  Only files under out/ are ever written. The only block devices touched are
#  the loop device this script attaches to the image file, and the encrypted
#  mapping on top of it. Everything is cleaned up on exit, even on failure.
#
#  Developer options (environment variables):
#    REUSE_ROOTFS=1   skip step 1 and reuse out/work/rootfs from the last build
#    KEEP_ROOTFS=1    don't delete out/work/rootfs at the end
#    IMAGE_SIZE=11G   size of the image file (default 11G)
#    SKIP_COMPRESS=1  skip step 5 (no .img.zst): saves several minutes and
#                     ~3.5 GB of disk when you only want to test in a VM
# =============================================================================
set -euo pipefail

# --- Paths and settings -------------------------------------------------------
FLINT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
CONFIG=$FLINT_DIR/config
OUT=$FLINT_DIR/out
WORK=$OUT/work                 # scratch space, recreated by every build
ROOTFS=$WORK/rootfs            # the Debian system before it goes into the image
MNT=$WORK/mnt                  # where the image's filesystems get mounted
APT_CACHE=$OUT/cache/apt       # downloaded .deb files, kept between builds

SUITE=trixie
IMAGE_SIZE=${IMAGE_SIZE:-11G}
DATE=$(date +%Y%m%d)
IMG=$OUT/flint-$DATE.img
FACTORY_KEY=$CONFIG/factory.key
MAPPER=flint-build-root        # name of the temporary unlocked-root device

LOOP=""                        # set once the image is attached

log() { echo -e "\n\033[1;33m==> $*\033[0m"; }
die() { echo -e "\033[1;31mERROR: $*\033[0m" >&2; exit 1; }

# --- Safety checks ------------------------------------------------------------
[ "$(id -u)" -eq 0 ] || die "run me as root: sudo ./build.sh"

for tool in mmdebstrap sgdisk losetup cryptsetup mkfs.btrfs mkfs.ext4 \
            mkfs.vfat rsync zstd uuidgen findmnt udevadm; do
    command -v "$tool" >/dev/null || die "missing tool: $tool (see README)"
done
[ -f /usr/share/keyrings/debian-archive-keyring.gpg ] \
    || die "missing Debian keyring: apt install debian-archive-keyring"
[ -s "$FACTORY_KEY" ] || die "missing $FACTORY_KEY"
[ ! -e "/dev/mapper/$MAPPER" ] \
    || die "/dev/mapper/$MAPPER already exists (left over from a crashed build?)"

mkdir -p "$OUT" "$APT_CACHE"
LOGFILE=$OUT/build-$DATE.log
exec > >(tee "$LOGFILE") 2>&1
START=$(date +%s)

# --- Cleanup: always runs on exit, success or failure -------------------------
cleanup() {
    set +e
    # Unmount everything under out/work/, deepest first.
    findmnt -rn -o TARGET | grep "^$WORK/" | sort -r | while read -r m; do
        umount "$m" || umount -l "$m"
    done
    [ -e "/dev/mapper/$MAPPER" ] && cryptsetup close "$MAPPER"
    [ -n "$LOOP" ] && losetup -d "$LOOP"
}
trap cleanup EXIT

# Mount the pseudo-filesystems a program running inside a chroot expects.
# A fresh sysfs (not the host's) means the host's EFI variables are not
# reachable, so nothing in the chroot can change the host's boot entries.
chroot_prepare() {
    local root=$1
    mount -t proc proc "$root/proc"
    mount -t sysfs sysfs "$root/sys"
    mount --bind /dev "$root/dev"
    mount --bind /dev/pts "$root/dev/pts"
    mount -t tmpfs tmpfs "$root/run"
}
chroot_release() {
    local root=$1
    umount "$root/run" "$root/dev/pts" "$root/dev" "$root/sys" "$root/proc"
}
# Run a command inside a chroot with a clean environment.
in_chroot() {
    local root=$1; shift
    chroot "$root" /usr/bin/env -i \
        PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
        HOME=/root LANG=C.UTF-8 DEBIAN_FRONTEND=noninteractive "$@"
}

# Start from a clean work directory (nothing may still be mounted in it).
if findmnt -rn -o TARGET | grep -q "^$WORK/"; then
    die "something is still mounted under $WORK; unmount it first"
fi
rm -rf "$MNT"
if [ "${REUSE_ROOTFS:-0}" != 1 ]; then rm -rf "$ROOTFS"; fi
mkdir -p "$WORK"

# Unique IDs for this image's filesystems. The kernel command line and fstab
# find the disks by these IDs, so they're chosen up front.
LUKS_UUID=$(uuidgen)
ROOT_UUID=$(uuidgen)       # btrfs inside LUKS
BOOT_UUID=$(uuidgen)       # ext4 /boot
ESP_ID=$(uuidgen | tr -d - | head -c 8 | tr a-f A-F)   # FAT volume ID
ESP_UUID="${ESP_ID:0:4}-${ESP_ID:4:4}"                 # how fstab writes it

# =============================================================================
log "1/5  Building the Debian $SUITE system with mmdebstrap"
# =============================================================================
if [ "${REUSE_ROOTFS:-0}" = 1 ] && [ -d "$ROOTFS/etc" ]; then
    echo "REUSE_ROOTFS=1: reusing $ROOTFS"
else
    # All package lists, minus comments and blank lines, comma-separated.
    PACKAGES=$(sed 's/#.*//' "$CONFIG"/packages/*.list | xargs | tr ' ' ',')

    # force-unsafe-io: skip dpkg's per-file disk syncs while building (much
    # faster; a crash mid-build just means building again). It's removed from
    # the finished system by hooks/99-cleanup.sh.
    # The apt cache trick: copy previously downloaded .debs in before apt
    # runs (sync-in), and copy the new ones back out afterwards (sync-out).
    # In between, hooks/bootstrap/vendor-apps.sh adds the apps that come from
    # their makers' own repos (Brave, Signal, Element, Proton), so their
    # downloads are cached too.
    mmdebstrap \
        --mode=root \
        --variant=important \
        --architectures=amd64 \
        --keyring=/usr/share/keyrings/debian-archive-keyring.gpg \
        --aptopt='APT::Install-Recommends "true"' \
        --dpkgopt=force-unsafe-io \
        --include="$PACKAGES" \
        --skip=download/empty --skip=essential/unlink \
        --setup-hook="mkdir -p \"\$1\"/etc/apt/preferences.d \"\$1\"/var/cache/apt/archives" \
        --setup-hook="copy-in $CONFIG/apt/flint.pref /etc/apt/preferences.d/" \
        --setup-hook="sync-in $APT_CACHE /var/cache/apt/archives/" \
        --essential-hook="chroot \"\$1\" debconf-set-selections < $CONFIG/debconf.preseed" \
        --customize-hook="bash \"$FLINT_DIR/hooks/bootstrap/vendor-apps.sh\" \"\$1\"" \
        --customize-hook="sync-out /var/cache/apt/archives $APT_CACHE" \
        "$SUITE" "$ROOTFS" "$CONFIG/apt/debian.sources"
fi

# =============================================================================
log "2/5  Adding Flint's files and running the hooks"
# =============================================================================
# overlay/ is copied verbatim, owned by root and never group/world-writable
# (whatever the permissions in your git checkout are).
rsync -a --chown=root:root --chmod=go-w "$FLINT_DIR/overlay/" "$ROOTFS/"

# The factory LUKS key. It's public by design (identical on every fresh stick)
# and gets replaced by the user's password in the setup wizard (milestone 4).
install -D -m 0400 "$FACTORY_KEY" "$ROOTFS/etc/flint/factory.key"

# Re-apply our debconf answers (in case a package reset them on install).
in_chroot "$ROOTFS" debconf-set-selections < "$CONFIG/debconf.preseed"

# Where the root, /home and /boot filesystems are.
# btrfs options: noatime + zstd compression spare the stick; commit=10 means at
# most ~10 s of writes are lost if the stick is pulled out.
BTRFS_OPTS=noatime,compress=zstd:1,commit=10
cat > "$ROOTFS/etc/fstab" <<EOF
# /etc/fstab, written by Flint's build.sh.
# <file system>      <mount point>  <type> <options>                        <dump> <pass>
UUID=$ROOT_UUID  /            btrfs  subvol=@,$BTRFS_OPTS           0 0
UUID=$ROOT_UUID  /home        btrfs  subvol=@home,$BTRFS_OPTS       0 0
UUID=$ROOT_UUID  /.snapshots  btrfs  subvol=@snapshots,$BTRFS_OPTS  0 0
UUID=$BOOT_UUID  /boot        ext4   noatime                          0 2
UUID=$ESP_UUID   /boot/efi    vfat   umask=0077,noatime               0 1
EOF
mkdir -p "$ROOTFS/.snapshots" "$ROOTFS/boot/efi"

# Kernel command line (SPEC.md "Booting on any PC"):
#   rd.luks.uuid      unlock this LUKS partition in the initramfs
#   rd.luks.key       ...using the factory key embedded in the initramfs
#   rd.luks.options   allow TRIM through the encryption (kinder to flash)
#   systemd.gpt_auto=0, rd.lvm=0, rd.md=0, rd.dm=0
#                     never auto-mount or assemble anything on the host's disks
cat > "$ROOTFS/etc/default/grub.d/20-flint-root.cfg" <<EOF
# Written by Flint's build.sh: this stick's encrypted root partition.
GRUB_CMDLINE_LINUX="rd.luks.uuid=$LUKS_UUID rd.luks.key=$LUKS_UUID=/etc/flint/factory.key rd.luks.options=$LUKS_UUID=discard systemd.gpt_auto=0 rd.lvm=0 rd.md=0 rd.dm=0"
GRUB_CMDLINE_LINUX_DEFAULT="quiet splash"
EOF

# Flint's own packages (packages/flint-*: the look, the desktop layout...).
# They're built as normal .deb files and installed with apt like any other
# package, so a newer version can later arrive as a normal update (see
# packages/README.md). Their dependencies are already installed by step 1
# (config/packages/45-flint.list), so this needs no download. A copy of the
# .debs stays in out/debs/.
log "     installing Flint's own packages"
bash "$FLINT_DIR/packages/build-debs.sh" "$OUT/debs"
rm -rf "$ROOTFS/tmp/flint-debs"
mkdir -p "$ROOTFS/tmp/flint-debs"
cp "$OUT"/debs/flint-*.deb "$ROOTFS/tmp/flint-debs/"
chroot_prepare "$ROOTFS"
in_chroot "$ROOTFS" sh -c 'apt-get install -y --no-install-recommends /tmp/flint-debs/*.deb'
chroot_release "$ROOTFS"
rm -rf "$ROOTFS/tmp/flint-debs"

# Run hooks/*.sh in order, inside the new system.
mkdir -p "$ROOTFS/tmp/flint-hooks"
cp "$FLINT_DIR"/hooks/*.sh "$ROOTFS/tmp/flint-hooks/"
chroot_prepare "$ROOTFS"
for hook in "$ROOTFS"/tmp/flint-hooks/*.sh; do
    name=$(basename "$hook")
    log "     hook: $name"
    in_chroot "$ROOTFS" /bin/bash "/tmp/flint-hooks/$name"
done
chroot_release "$ROOTFS"
rm -rf "$ROOTFS/tmp/flint-hooks"

# =============================================================================
log "3/5  Creating and partitioning the image ($IMAGE_SIZE, sparse)"
# =============================================================================
rm -f "$IMG" "$IMG.zst" "$IMG.zst.sha256"
truncate -s "$IMAGE_SIZE" "$IMG"     # sparse: takes no space until written

# GPT layout (SPEC.md "Disk layout"). sgdisk works on the image *file*.
#   1  BIOS boot   1 MiB    GRUB core for legacy BIOS
#   2  EFI system  512 MiB  FAT32: shim + GRUB at EFI/BOOT/BOOTX64.EFI
#   3  /boot       1 GiB    ext4: kernels and initramfs (not encrypted)
#   4  root        rest     LUKS2 -> btrfs
# --align-end keeps every partition a whole number of 4 KiB blocks (LUKS below
# uses 4 KiB sectors, which is faster on flash).
sgdisk --clear --align-end \
    --new=1:1MiB:+1MiB    --typecode=1:EF02 --change-name=1:"BIOS boot" \
    --new=2:0:+512MiB     --typecode=2:EF00 --change-name=2:"EFI system" \
    --new=3:0:+1GiB       --typecode=3:8300 --change-name=3:"Flint boot" \
    --new=4:0:0           --typecode=4:8309 --change-name=4:"Flint root" \
    "$IMG"

# Attach the image as a loop device, with one device per partition.
LOOP=$(losetup --find --show --partscan "$IMG")
# Paranoia: make sure the loop device really is our image file.
[ "$(losetup -n -O BACK-FILE "$LOOP" | xargs)" = "$IMG" ] \
    || die "$LOOP is not backed by $IMG"
udevadm settle
for n in 1 2 3 4; do
    [ -b "${LOOP}p$n" ] || die "partition ${LOOP}p$n did not appear"
done
echo "Image attached as $LOOP"

log "     formatting EFI and /boot"
mkfs.vfat -F 32 -n FLINT-EFI -i "$ESP_ID" "${LOOP}p2"
mkfs.ext4 -q -F -L flint-boot -U "$BOOT_UUID" "${LOOP}p3"

log "     encrypting the root partition with the factory key"
# The factory key is public, so a slow key-stretching function would only slow
# down boot without adding security: use the cheapest PBKDF. The user's own
# password slot (milestone 4) gets cryptsetup's strong default (argon2id).
cryptsetup luksFormat --batch-mode --type luks2 \
    --uuid "$LUKS_UUID" --label flint-root \
    --pbkdf pbkdf2 --pbkdf-force-iterations 1000 \
    --sector-size 4096 \
    --key-file "$FACTORY_KEY" "${LOOP}p4"
cryptsetup open --allow-discards --key-file "$FACTORY_KEY" "${LOOP}p4" "$MAPPER"

log "     creating btrfs with subvolumes @, @home, @snapshots"
mkfs.btrfs -q -f -L flint -U "$ROOT_UUID" "/dev/mapper/$MAPPER"
mkdir -p "$MNT"
mount "/dev/mapper/$MAPPER" "$MNT"
for sv in @ @home @snapshots; do btrfs subvolume create "$MNT/$sv"; done
umount "$MNT"

# Mount everything the way the finished system will see it.
mount -o "subvol=@,$BTRFS_OPTS" "/dev/mapper/$MAPPER" "$MNT"
mkdir -p "$MNT/home" "$MNT/.snapshots" "$MNT/boot"
mount -o "subvol=@home,$BTRFS_OPTS" "/dev/mapper/$MAPPER" "$MNT/home"
mount -o "subvol=@snapshots,$BTRFS_OPTS" "/dev/mapper/$MAPPER" "$MNT/.snapshots"
mount "${LOOP}p3" "$MNT/boot"
mkdir -p "$MNT/boot/efi"
mount "${LOOP}p2" "$MNT/boot/efi"

log "     copying the system into the image"
# -aHAX keeps permissions, hard links, ACLs and extended attributes.
# /boot/efi is skipped (it's empty and FAT32 can't store Linux permissions).
rsync -aHAX --numeric-ids --info=stats1 --exclude=/boot/efi "$ROOTFS/" "$MNT/"

# =============================================================================
log "4/5  Installing GRUB (legacy BIOS + UEFI with Secure Boot)"
# =============================================================================
chroot_prepare "$MNT"

# Legacy BIOS: GRUB core into the BIOS boot partition of OUR loop device.
in_chroot "$MNT" grub-install --target=i386-pc --boot-directory=/boot "$LOOP"

# UEFI: Microsoft-signed shim at the removable-media path EFI/BOOT/BOOTX64.EFI,
# then Debian-signed GRUB. --no-nvram: never write the PC's boot entries.
in_chroot "$MNT" grub-install --target=x86_64-efi --efi-directory=/boot/efi \
    --boot-directory=/boot --removable --no-nvram --uefi-secure-boot

# Generate /boot/grub/grub.cfg (kernel entries + our command line).
in_chroot "$MNT" update-grub
chroot_release "$MNT"

# Check the results before calling it done.
CFG=$MNT/boot/grub/grub.cfg
grep -q "root=UUID=$ROOT_UUID" "$CFG" || die "grub.cfg doesn't boot root=UUID=$ROOT_UUID"
grep -q "rd.luks.uuid=$LUKS_UUID" "$CFG" || die "grub.cfg is missing rd.luks.uuid"
for f in BOOTX64.EFI grubx64.efi; do
    [ -f "$MNT/boot/efi/EFI/BOOT/$f" ] || die "EFI/BOOT/$f is missing"
done
# shim's fallback loader (fbx64.efi) would create boot entries in the PC's
# firmware. It must never sit next to the removable-path shim.
[ ! -e "$MNT/boot/efi/EFI/BOOT/fbx64.efi" ] || rm -f "$MNT/boot/efi/EFI/BOOT/fbx64.efi"
echo "EFI partition contents:"; (cd "$MNT/boot/efi" && find . -type f | sort)

log "     unmounting and closing the image"
sync
cleanup            # unmount, close LUKS, detach the loop device
LOOP=""

# =============================================================================
log "5/5  Compressing"
# =============================================================================
if [ "${SKIP_COMPRESS:-0}" = 1 ]; then
    echo "SKIP_COMPRESS=1: not compressing"
else
    zstd -T0 -9 --force "$IMG" -o "$IMG.zst"
    (cd "$OUT" && sha256sum "$(basename "$IMG.zst")" > "$(basename "$IMG.zst").sha256")
fi

if [ "${KEEP_ROOTFS:-0}" != 1 ]; then rm -rf "$ROOTFS"; fi
rm -rf "$MNT"

# Hand the results back to the user who ran sudo, so tools/run-vm.sh works
# without root. (The apt cache and work dir stay root-owned.)
if [ -n "${SUDO_UID:-}" ]; then
    for f in "$OUT" "$IMG" "$IMG.zst" "$IMG.zst.sha256" "$LOGFILE"; do
        [ ! -e "$f" ] || chown "$SUDO_UID:$SUDO_GID" "$f"
    done
fi

ELAPSED=$(( $(date +%s) - START ))
log "Done in $((ELAPSED / 60)) min $((ELAPSED % 60)) s"
echo "Image:       $IMG ($(du -h "$IMG" | cut -f1) used of $IMAGE_SIZE)"
[ ! -e "$IMG.zst" ] || echo "Compressed:  $IMG.zst ($(du -h "$IMG.zst" | cut -f1))"
echo "Test it:     tools/run-vm.sh uefi-sb   (or: uefi, bios)"
echo "Build log:   $LOGFILE"
