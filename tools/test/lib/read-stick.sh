#!/bin/bash
# =============================================================================
#  tools/test/lib/read-stick.sh: opens a set-up Flint stick's disk file with its
#  password, read-only, and writes down what it remembers of its starts.
#  release-check.py runs it with sudo after the VM has ended; nothing on the disk
#  is run or changed.
#
#    sudo read-stick.sh DISK.qcow2 PASSWORDFILE OUTFOLDER
#
#  DISK may also be a raw copy of a real stick (made with dd or Windows' Win32
#  Disk Imager). PASSWORDFILE holds the start-up password without a line end.
#  Writes journal.txt (every start), facts.txt (name=value) and packages.txt.
# =============================================================================
set -euo pipefail
umask 022
[ "$(id -u)" -eq 0 ] && [ $# -eq 3 ] || { echo "usage: sudo read-stick.sh DISK PASSWORDFILE OUTFOLDER" >&2; exit 2; }
if [ "${FLINT_READ_NAMESPACE:-}" != 1 ]; then
    export FLINT_READ_NAMESPACE=1
    exec unshare --mount --propagation private -- /bin/bash "$(realpath "$0")" "$@"
fi
DISK=$(realpath -e -- "$1"); PASSWORD=$(realpath -e -- "$2"); OUT=$(realpath -e -- "$3")

# Never at the same time as a build: they share the PC's loop devices.
mkdir -p /run/lock
exec 9>>/run/lock/flint-build-run.lock
flock 9

TMP=$(mktemp -d /tmp/flint-stick.XXXXXX); mkdir "$TMP/root"
LOOP="" OPEN=0 RAW=""
MAPPER=flint-build-read-$$          # (a name "build.sh --cleanup" knows)
release() {
    local status=$?
    trap - EXIT
    cd /
    ! mountpoint -q "$TMP/root" || umount "$TMP/root" || status=1
    [ "$OPEN" = 0 ] || cryptsetup close "$MAPPER" || status=1
    [ -z "$LOOP" ] || losetup -d "$LOOP" || status=1
    [ -z "$RAW" ] || rm -f -- "$RAW"
    rmdir "$TMP/root" "$TMP" || true
    exit "$status"
}
trap release EXIT

if [ "$(qemu-img info --output=json "$DISK" | python3 -c 'import json, sys; print(json.load(sys.stdin)["format"])')" = raw ]; then
    FILE=$DISK
else
    # As a plain file beside it; empty places take no room.
    RAW=$(dirname "$DISK")/$(basename "$DISK" .qcow2).$$.raw
    qemu-img convert -O raw "$DISK" "$RAW"
    FILE=$RAW
fi
LOOP=$(losetup --find --show --partscan --read-only "$FILE")
udevadm settle
[ -b "${LOOP}p4" ] || { echo "no partition 4: not a Flint stick" >&2; exit 1; }
FACTORY=$(cd "$(dirname "$0")/../../.." && pwd -P)/config/factory.key
if cryptsetup open --test-passphrase --key-file "$FACTORY" "${LOOP}p4" 2>/dev/null; then
    echo "public_key_opens=yes" > "$OUT/facts.txt"
else
    echo "public_key_opens=no" > "$OUT/facts.txt"
fi
cryptsetup open --readonly --key-file "$PASSWORD" "${LOOP}p4" "$MAPPER" 9>&- \
    || { echo "the password doesn't open this stick" >&2; exit 1; }
OPEN=1
btrfs device scan --forget >/dev/null 2>&1 || true
# (After a cut the file system has unfinished business; leave it unfinished.)
mount -o ro,noexec,nosuid,nodev,subvol=@ "/dev/mapper/$MAPPER" "$TMP/root" 2>/dev/null \
    || mount -o ro,noexec,nosuid,nodev,rescue=nologreplay,subvol=@ "/dev/mapper/$MAPPER" "$TMP/root"
ROOT=$TMP/root
journalctl -D "$ROOT/var/log/journal" --no-pager -o short-precise > "$OUT/journal.txt" 2>/dev/null || true
first() { head -n 1 "$1" 2>/dev/null || true; }
{
    echo "disk_bytes=$(blockdev --getsize64 "$LOOP")"
    echo "filesystem_bytes=$(findmnt -n -b -o SIZE --target "$ROOT")"
    echo "free_bytes=$(findmnt -n -b -o AVAIL --target "$ROOT")"
    echo "tail_state=$(first "$ROOT/var/lib/flint/tail-state")"
    echo "setup_phase=$(sed -n 's/^phase=//p' "$ROOT/var/lib/flint/handover/state" 2>/dev/null | head -n 1)"
    echo "user=$(first "$ROOT/var/lib/flint/user")"
    echo "makers_apps=$([ -e "$ROOT/var/lib/flint/first-apps/done" ] && echo yes || echo no)"
    echo "starts=$(journalctl -D "$ROOT/var/log/journal" --list-boots -q --no-pager 2>/dev/null | wc -l)"
    echo "kept_basic_graphics=$(journalctl -D "$ROOT/var/log/journal" --no-pager -o cat 2>/dev/null | grep -c 'nomodeset' || true)"
} >> "$OUT/facts.txt"
chroot_free_packages() { awk '/^Package: /{p=$2} /^Version: /{print p "\t" $2}' "$ROOT/var/lib/dpkg/status"; }
chroot_free_packages > "$OUT/packages.txt"
[ -z "${SUDO_UID:-}" ] || chown "$SUDO_UID:$SUDO_GID" "$OUT"/{journal,facts,packages}.txt
cat "$OUT/facts.txt"
