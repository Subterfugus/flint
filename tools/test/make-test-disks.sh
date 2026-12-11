#!/bin/bash
# =============================================================================
#  tools/test/make-test-disks.sh: make small disk files that look like a PC's
#  own drives, to prove Flint leaves them alone (SPEC.md "Host disks: hands off").
#
#  Usage:  tools/test/make-test-disks.sh [FOLDER]      (default: out/test-disks)
#  Then:   tools/test/smoke.py --disk out/test-disks/host-ext4.img:nvme ...
#
#  Makes (no root needed):
#    host-ext4.img   1 GiB, GPT, one "Microsoft basic data" partition with ext4
#    host-ntfs.img   1 GiB, GPT, one NTFS partition like a Windows drive
#                    (only if mkntfs is installed: sudo apt install ntfs-3g)
#  Also, only when run with sudo and the tools are installed
#  (sudo apt install --no-install-recommends lvm2 mdadm):
#    host-lvm.img            an LVM physical volume with a volume group
#                            "hosttestvg" and an ext4 logical volume
#    host-md-a.img, -b.img   the two halves of an md RAID1 with ext4 on it
#  Those tools only work on block devices, so this attaches the files as loop
#  devices for a moment, and switches off/stops what it made before detaching.
#
#  The smoke test never changes these files (QEMU's snapshot=on), so they can
#  be reused for every run.
# =============================================================================
set -euo pipefail

FLINT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
DIR=${1:-$FLINT_DIR/out/test-disks}
mkdir -p "$DIR"

# make_disk FILE TYPECODE: a 1 GiB disk file with a GPT and one partition
# starting at 1 MiB. Prints nothing.
make_disk() {
    rm -f "$1"
    truncate -s 1G "$1"
    sgdisk --clear -n 1:2048:0 -t "1:$2" -c 1:"HOST DATA" "$1" >/dev/null
}
# The partition's size in bytes (from 1 MiB to just before the backup GPT).
PART_BYTES=$(( (1024 - 1) * 1024 * 1024 - 33 * 512 ))
# put_fs DISK PARTFILE: copy a filesystem made in PARTFILE into the partition.
put_fs() {
    dd if="$2" of="$1" bs=1M seek=1 conv=notrunc,sparse status=none
    rm -f "$2"
}

# ext4 (0700 = "Microsoft basic data", what Windows and most USB disks use).
make_disk "$DIR/host-ext4.img" 0700
truncate -s "$PART_BYTES" "$DIR/part.tmp"
mkfs.ext4 -q -F -L HOSTDATA "$DIR/part.tmp"
put_fs "$DIR/host-ext4.img" "$DIR/part.tmp"
echo "made $DIR/host-ext4.img"

# NTFS, if the tool is there.
if command -v mkntfs >/dev/null; then
    make_disk "$DIR/host-ntfs.img" 0700
    truncate -s "$PART_BYTES" "$DIR/part.tmp"
    mkntfs -q -F -Q -L Windows "$DIR/part.tmp"
    put_fs "$DIR/host-ntfs.img" "$DIR/part.tmp"
    echo "made $DIR/host-ntfs.img"
else
    echo "skipped host-ntfs.img (mkntfs not installed: sudo apt install ntfs-3g)"
fi

# --- LVM and RAID: root only --------------------------------------------------------
if [ "$(id -u)" != 0 ] || ! command -v pvcreate >/dev/null || ! command -v mdadm >/dev/null; then
    echo "skipped host-lvm.img and host-md-*.img (need sudo, lvm2 and mdadm)"
    exit 0
fi
LOOPS=()
VG=hosttestvg
MD=/dev/md/flinthosttest
cleanup() {
    vgchange -an "$VG" >/dev/null 2>&1 || true
    [ ! -e "$MD" ] || mdadm --stop "$MD" >/dev/null 2>&1 || true
    for l in "${LOOPS[@]}"; do losetup -d "$l" 2>/dev/null || true; done
}
trap cleanup EXIT
# attach FILE: sets LOOP to the new loop device (and remembers it for cleanup).
attach() { LOOP=$(losetup --find --show --partscan "$1"); LOOPS+=("$LOOP"); }

# LVM on the disk's partition (type 8E00 = Linux LVM).
make_disk "$DIR/host-lvm.img" 8E00
attach "$DIR/host-lvm.img"; l=$LOOP; udevadm settle
pvcreate -q "${l}p1"
vgcreate -q "$VG" "${l}p1"
lvcreate -q -y -n data -l 100%FREE "$VG"
mkfs.ext4 -q -L HOSTLVM "/dev/$VG/data"
vgchange -an "$VG" >/dev/null
echo "made $DIR/host-lvm.img (volume group $VG)"

# md RAID1 across two disks (type FD00 = Linux RAID).
make_disk "$DIR/host-md-a.img" FD00
make_disk "$DIR/host-md-b.img" FD00
attach "$DIR/host-md-a.img"; a=$LOOP
attach "$DIR/host-md-b.img"; b=$LOOP
udevadm settle
mdadm --create "$MD" --run --quiet --level=1 --raid-devices=2 --metadata=1.2 \
      --homehost=any --name=flinthosttest "${a}p1" "${b}p1"
mkfs.ext4 -q -L HOSTRAID "$MD"
mdadm --stop "$MD" >/dev/null
echo "made $DIR/host-md-a.img and $DIR/host-md-b.img (RAID1)"
[ -z "${SUDO_UID:-}" ] || chown "$SUDO_UID:$SUDO_GID" "$DIR" "$DIR"/host-*.img
