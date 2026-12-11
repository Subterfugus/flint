#!/bin/bash
# W0.3 item 6: build a fake-capacity "stick" from the re-encrypted test stick.
# Usage: ./mkfake.sh CASE [SOURCE.qcow2]   prints the device path to attach
#   wrap16x4   16 GiB of real flash shown 4 times = claims 64 GiB (HO-13 as written)
#   oddwrap    12 GiB + 100 MiB real, wrapping, claims 64 GiB (modulus not a 256 MiB multiple)
#   limbo      16 GiB real, the rest reads zeros and drops writes, claims 64 GiB
#   genuine64  a real 64 GiB stick (sparse file), control for false positives
#   remove     tear all fakes down
set -euo pipefail
[ "$EUID" = 0 ] || exec sudo HOME="$HOME" bash "$0" "$@"
. "$(dirname "$0")/env.sh"
C=$1; SRC=${2:-$EXP/reenc-done.qcow2}
F=$EXP/fake; mkdir -p "$F"
GiB=$((1 << 30)); S=$((GiB / 512))
teardown() {
    for m in $(dmsetup ls | awk '/^hx-fake-/{print $1}'); do dmsetup remove "$m"; done
    for l in $(losetup -nO NAME,BACK-FILE | awk -v f="$F" '$2 ~ f {print $1}'); do losetup -d "$l"; done
}
[ "$C" = remove ] && { teardown; rm -f "$F"/*.raw; exit 0; }
dmsetup remove "hx-fake-$C" 2>/dev/null || true
case $C in
    wrap16x4|limbo) REAL=$((16 * GiB)) ;;
    oddwrap) REAL=$((12 * GiB + 100 * 1024 * 1024)) ;;
    genuine64) REAL=$((64 * GiB)) ;;
    *) die "unknown case" ;;
esac
log "making $C ($REAL bytes of real flash)"
qemu-img convert -O raw "$SRC" "$F/$C.raw"
truncate -s "$REAL" "$F/$C.raw"
if [ "$C" = genuine64 ]; then chown "$(stat -c %u:%g "$FLINT")" "$F/$C.raw"; echo "$F/$C.raw"; exit 0; fi
L=$(losetup -f --show "$F/$C.raw")
R=$((REAL / 512)); CLAIM=$((64 * S))
{
    case $C in
        wrap16x4|oddwrap)
            o=0; while [ $o -lt $CLAIM ]; do n=$R; [ $((o + n)) -gt $CLAIM ] && n=$((CLAIM - o)); echo "$o $n linear $L 0"; o=$((o + n)); done ;;
        limbo)
            echo "0 $R linear $L 0"; echo "$R $((CLAIM - R)) zero" ;;
    esac
} > "$F/$C.table"
dmsetup create "hx-fake-$C" < "$F/$C.table"
chown "$(stat -c %u:%g "$FLINT")" "$(readlink -f /dev/mapper/hx-fake-$C)"
log "table: $(tr '\n' ';' < "$F/$C.table")"
echo "/dev/mapper/hx-fake-$C"
