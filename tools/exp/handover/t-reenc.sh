#!/bin/bash
# W0.3 items 1-2: the design's S2 command on the live, mounted root of the real
# image (stick as usb-storage), uninterrupted, at a given speed. Measures the
# time and what a desktop app feels (guest/latency.sh: a 4 KiB uncached read
# and a 4 KiB write+fdatasync every second), then verifies the data.
#
# Usage: ./t-reenc.sh NAME PROFILE|none RESILIENCE [KEEP-AS]
#   HOTZONE=64M ./t-reenc.sh a usb2 checksum     (adds --hotzone-size)
#   ./t-reenc.sh a none checksum reenc-done      (keeps the result as $EXP/reenc-done.qcow2)
#   EXTRA="--use-directio" ./t-reenc.sh ...       (more cryptsetup reencrypt options)
#   STOP_AT=25 ./t-reenc.sh ...                   (stop when the data pass reaches 25 %: a rate
#                                                  sample for slow sticks; no verify, disk deleted)
# Without KEEP-AS the test disk is deleted at the end (KEEP=1 keeps it).
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
N=$1 P=$2 R=$3 KEEPAS=${4:-}
space "reenc $N $P $R"
OV=$EXP/run-$N.qcow2
overlay "$EXP/base.img" "$OV"
# a boot can fail when the host is busy (QEMU's monitor stops answering, typed
# keys are lost): stop that VM and boot once more before giving up
if ! vm_up "$N" "$OV"; then
    log "first boot failed: retrying once"; vm_kill "$N"; overlay "$EXP/base.img" "$OV"
    vm_up "$N" "$OV" || { vm_kill "$N"; done_disk "$OV"; result "reenc $N $P $R: did not boot twice (harness)"; die "boot"; }
fi
gpush "$N" >/dev/null
TAG="reenc speed=$P resil=$R hotzone=${HOTZONE:-default}${EXTRA:+ extra=$EXTRA}${STOP_AT:+ stop-at=$STOP_AT%}"
# the profile, with its stalls (flash-* profiles) from a host loop for the whole run
STL=$EXP/vm/$N.stalls; : > "$STL"
[ "$P" != none ] && { "$HCTL" "$N" stalls "$P" >> "$STL" 2>&1 & SPID=$!; }
# NOPROBE=1: no latency probe (its fsync every second costs S2 time on a slow stick)
if [ "${NOPROBE:-0}" = 1 ]; then grun "$N" 'mkdir -p /run/hx; echo "0 0 0 -1 0" > /run/hx/lat.log'; TAG="$TAG noprobe"
else grun "$N" 'systemd-run -q --unit=hx-lat bash /usr/local/lib/hx/latency.sh'; fi
sleep 20
result "$TAG idle: $(grun "$N" 'bash /usr/local/lib/hx/latsum.sh; d=$(lsblk -ndo PKNAME $(blkid -t TYPE=crypto_LUKS -o device | head -n1)); echo "($d max_sectors_kb=$(cat /sys/block/$d/queue/max_sectors_kb) usb=$(cat /sys/block/$d/device/../../../../speed 2>/dev/null || echo ?))"' | tr '\n' ' ')"
up0=$(grun "$N" 'cut -d" " -f1 /proc/uptime')
grun "$N" 'systemd-run -q --unit=hx-reenc -p KeyringMode=shared bash /usr/local/lib/hx/reenc.sh start '"$R ${HOTZONE:+--hotzone-size $HOTZONE} ${EXTRA:-}"
t0=$(date +%s); n=0
while :; do
    sleep 15; n=$((n+1))
    out=$(grun "$N" 200 'tail -n1 /run/hx/reenc.log')
    case $out in *DONE*) break ;; esac
    if [ -n "${STOP_AT:-}" ]; then
        pc=$(progress "$N"); awk -v a="${pc:-0}" -v b="$STOP_AT" 'BEGIN{exit !(a+0 >= b+0)}' && { out="STOPPED at $pc %"; break; }
    fi
    [ $n = 4 ] || [ $((n % 40)) = 0 ] && "$HCTL" "$N" screenshot "$SHOTS/reenc-$N-$P-$R-${HOTZONE:-default}-during-$n.png" >/dev/null
    [ $n = 3 ] && hz=$(grun "$N" 60 'dmsetup table | grep -- "-overlay:" | awk "{print \$3}" | tr "\n" ","')
done
el=$(( $(date +%s) - t0 ))
result "$TAG finished: $out (host wall ${el}s) overlay segment lengths (512 B sectors) at t+45s: ${hz:-?}"
result "$TAG during: $(grun "$N" "bash /usr/local/lib/hx/latsum.sh $up0")"
grun "$N" 'systemctl stop hx-lat 2>/dev/null; true'
if [ -n "${STOP_AT:-}" ]; then
    [ -n "${SPID:-}" ] && kill "$SPID" 2>/dev/null
    result "$TAG progress: $(grun "$N" 'python3 /usr/local/lib/hx/progress-times.py 2>&1 | tail -n1')"
    grun "$N" 60 'cat /run/hx/reenc.log' > "$EXP/reenc-$N.log" 2>/dev/null
    vm_kill "$N"; done_disk "$OV"; exit 0
fi
[ -n "${SPID:-}" ] && kill "$SPID" 2>/dev/null
result "$TAG stalls: $(grep -c ' stall [0-9]' "$STL") applied, $(grep -c skipped "$STL") skipped"
result "$TAG progress: $(grun "$N" 'python3 /usr/local/lib/hx/progress-times.py 2>&1 | tail -n1')"
grun "$N" 60 'cat /run/hx/reenc.log' > "$EXP/reenc-$N.log" 2>/dev/null; grun "$N" 60 'cat /run/hx/lat.log' > "$EXP/lat-$N.log" 2>/dev/null
"$HCTL" "$N" throttle off
result "$TAG $(grun "$N" 900 'bash /usr/local/lib/hx/verify.sh')"
space "reenc $N done"
if [ -n "$KEEPAS" ]; then
    grun "$N" 'sync'; "$HCTL" "$N" powerdown >/dev/null; vm_gone "$N" 120 || vm_kill "$N"
    mv "$OV" "$EXP/$KEEPAS.qcow2"; log "kept as $EXP/$KEEPAS.qcow2"
else
    vm_kill "$N"; done_disk "$OV"
fi
