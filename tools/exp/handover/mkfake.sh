#!/bin/bash
# W0.3 item 6: build a fake-capacity "stick" from the re-encrypted test stick
# WITHOUT copying it: the "real flash" is a qcow2 overlay of SOURCE sized to the
# real capacity, exported by qemu-nbd (cache=none), and a device-mapper table on
# top shows it as a 64 GiB disk. Only what the test writes takes space.
# Usage: ./mkfake.sh CASE [SOURCE]   prints the device path to attach
#   wrap16x4   16 GiB of real flash shown 4 times = claims 64 GiB (HO-13 as written)
#   oddwrap    12 GiB + 100 MiB real, wrapping, claims 64 GiB (modulus not a 256 MiB multiple)
#   limbo      16 GiB real, the rest reads zeros and drops writes, claims 64 GiB
#   genuine64  a real 64 GiB stick (sparse qcow2 overlay), control for false positives
#   remove     tear all fakes down and delete their overlays
set -euo pipefail
[ "$EUID" = 0 ] || exec sudo HOME="$HOME" bash "$0" "$@"
. "$(dirname "$0")/env.sh"
C=$1; SRC=${2:-$EXP/reenc-done.qcow2}
F=$EXP/fake; mkdir -p "$F"
GiB=$((1 << 30)); S=$((GiB / 512))
fmt() { qemu-img info -U --output=json "$1" | python3 -c 'import json,sys; print(json.load(sys.stdin)["format"])'; }
teardown() {
    local m p
    for m in $(dmsetup ls | awk '/^hx-fake-/{print $1}'); do dmsetup remove "$m"; done
    for p in "$F"/*.nbd; do [ -e "$p" ] || continue; qemu-nbd -d "$(cat "$p")" >/dev/null; rm -f "$p"; done
}
[ "$C" = remove ] && { teardown; rm -f "$F"/*.qcow2 "$F"/*.table; exit 0; }
case $C in
    wrap16x4|limbo) REAL=$((16 * GiB)) ;;
    oddwrap) REAL=$((12 * GiB + 100 * 1024 * 1024)) ;;
    genuine64) REAL=$((64 * GiB)) ;;
    *) die "unknown case" ;;
esac
OWN=$(stat -c %u:%g "$FLINT")
rm -f "$F/$C.qcow2"
qemu-img create -q -f qcow2 -b "$SRC" -F "$(fmt "$SRC")" "$F/$C.qcow2" "$REAL"
chown "$OWN" "$F/$C.qcow2"
if [ "$C" = genuine64 ]; then echo "$F/$C.qcow2"; exit 0; fi
dmsetup remove "hx-fake-$C" 2>/dev/null || true
[ -e "$F/$C.nbd" ] && { qemu-nbd -d "$(cat "$F/$C.nbd")" >/dev/null || true; rm -f "$F/$C.nbd"; }
modprobe nbd max_part=8 2>/dev/null || true
NB=
for d in /sys/block/nbd*; do
    { [ -e "$d/pid" ] || [ "$(cat "$d/size")" != 0 ]; } && continue
    if qemu-nbd --cache=none --discard=unmap -f qcow2 -c "/dev/$(basename "$d")" "$F/$C.qcow2" >&2; then NB=/dev/$(basename "$d"); break; fi
done
[ -n "$NB" ] || die "no free nbd device"
echo "$NB" > "$F/$C.nbd"; udevadm settle
R=$((REAL / 512)); CLAIM=$((64 * S))
{
    case $C in
        wrap16x4|oddwrap)
            o=0; while [ $o -lt $CLAIM ]; do n=$R; [ $((o + n)) -gt $CLAIM ] && n=$((CLAIM - o)); echo "$o $n linear $NB 0"; o=$((o + n)); done ;;
        limbo)
            echo "0 $R linear $NB 0"; echo "$R $((CLAIM - R)) zero" ;;
    esac
} > "$F/$C.table"
dmsetup create "hx-fake-$C" < "$F/$C.table"
chown "$OWN" "$(readlink -f "/dev/mapper/hx-fake-$C")"
log "table: $(tr '\n' ';' < "$F/$C.table")"
echo "/dev/mapper/hx-fake-$C"
