#!/bin/bash
# Tries what flint-unplugd does after a pull on made-up data: forgetting the
# key of an encrypted disk (a file), emptying in-memory disks, and steps with
# a time limit. Takes seconds. Needs root, gcc and cryptsetup; no VM. It ends no
# program and touches nothing but its own folder. (The whole thing, with a real
# pull, is check 99 of the smoke test.)
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(mktemp -d /var/tmp/flint-selftest.XXXXXX)
NAME=flint-selftest-$$
cleanup() {
    umount -l "$WORK/mnt" 2>/dev/null || true
    for dev in "$NAME-top" "$NAME"; do dmsetup remove --force "$dev" 2>/dev/null || true; done
    [ -z "${LOOP:-}" ] || losetup -d "$LOOP" 2>/dev/null || true
    rm -rf --one-file-system "$WORK"
}
trap cleanup EXIT

gcc -std=gnu11 -O1 -g -Wall -Wno-unused-function -pthread -static -o "$WORK/selftest" "$HERE/selftest.c"
"$WORK/selftest" steps -

echo "--- an encrypted disk in use, with writes still waiting, and a device on top of it"
truncate -s 64M "$WORK/disk.img"
head -c 64 /dev/urandom > "$WORK/key"
LOOP=$(losetup --find --show "$WORK/disk.img")
cryptsetup luksFormat -q --pbkdf pbkdf2 --pbkdf-force-iterations 1000 "$LOOP" "$WORK/key"
cryptsetup open --key-file "$WORK/key" "$LOOP" "$NAME"
dmsetup create "$NAME-top" --table "0 $(blockdev --getsz "/dev/mapper/$NAME") linear /dev/mapper/$NAME 0"
mkfs.ext4 -q "/dev/mapper/$NAME-top"
mkdir "$WORK/mnt"
mount "/dev/mapper/$NAME-top" "$WORK/mnt"
dd if=/dev/zero of="$WORK/mnt/file" bs=1M count=8 status=none
"$WORK/selftest" cut "$(readlink -f "/dev/mapper/$NAME-top")"
dmsetup table "$NAME-top"; dmsetup table "$NAME"
for dev in "$NAME-top" "$NAME"; do
    [ "$(dmsetup table "$dev" | awk '{print $3}')" = error ] || { echo "FAILED: $dev still has its key"; exit 1; }
    [ "$(dmsetup info -c --noheadings -o suspended "$dev")" = Active ] || { echo "FAILED: $dev is suspended"; exit 1; }
done
# Nothing may wait for ever for the disk now; errors are right.
timeout 20 sync || { echo "FAILED: sync hangs"; exit 1; }
! timeout 10 dd if="/dev/mapper/$NAME-top" of=/dev/null bs=4096 count=1 iflag=direct 2>/dev/null \
    || { echo "FAILED: the disk can still be read"; exit 1; }

echo "--- in-memory disks"
export WORK
unshare --mount --ipc --propagation private bash -euo pipefail <<'INSIDE'
# In this private view, take away everybody else's in-memory disks first (this
# doesn't touch them outside). selftest refuses to run if one is left.
awk '$(NF-2) ~ /^(tmpfs|ramfs|fuse)/ {print $5}' /proc/self/mountinfo | tac \
    | while read -r path; do umount -l "$(printf '%b' "$path")" 2>/dev/null || true; done
mkdir "$WORK/a b" "$WORK/keep"; echo keep > "$WORK/keep/file"
mount -t tmpfs none "$WORK/a b"
mkdir -p "$WORK/a b/deep/er/est" "$WORK/a b/on-top" "$WORK/a b/real"
for i in {1..300}; do echo x > "$WORK/a b/deep/er/f$i"; done
ln -s "$WORK/keep" "$WORK/a b/link"; ln -s "$WORK/keep/file" "$WORK/a b/deep/link"
mount -t tmpfs none "$WORK/a b/on-top"; echo x > "$WORK/a b/on-top/x"
mount --bind "$WORK/keep" "$WORK/a b/real"         # a real disk inside: must survive
exec 9< "$WORK/a b/deep/er/f1"                      # an open file keeps its disk alive
cd "$WORK/a b/deep"
"$WORK/selftest" empty "$WORK/"
left=$(find . | wc -l)
[ "$left" -le 1 ] || { echo "FAILED: $left files left"; exit 1; }
[ "$(cat "$WORK/keep/file")" = keep ] || { echo "FAILED: deleted files on a real disk"; exit 1; }
! grep -F "$WORK" /proc/self/mountinfo | grep -F ' - tmpfs ' || { echo "FAILED: still mounted"; exit 1; }
INSIDE
echo "all of it passed"
