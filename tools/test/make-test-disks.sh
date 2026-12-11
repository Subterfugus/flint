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
#  Not made yet: LVM and MD RAID disks. Their tools (lvm2, mdadm) only work on
#  real block devices, which needs root and loop devices. See tools/test/README.md.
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
