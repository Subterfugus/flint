#!/bin/bash
# W0.3 item 1 (HO-2/HO-3): interrupt the design's online re-encryption of the
# mounted root at a chosen point, restart, unlock by typing, apply the S3
# decision table (guest/s3.sh), finish, verify.
#
# Usage: ./t-interrupt.sh NAME POINT METHOD [RESILIENCE] [SPEED]
#   POINT   tN        N seconds after the command starts (t1 = keyslot creation)
#           pN        when progress reaches N % (p99.5 = last seconds)
#           hdrA@N    first write to the primary LUKS2 header (P4+0..4K) after N %
#           hdrB@N    first write to the secondary header copy (P4+16K..20K) after N %
#           kslot@N   first write to the keyslot/checksum area (P4+32K..16M) after N %
#           end       first header write after the data is done (finalisation)
#   METHOD  pull (QMP device_del; flint-unplugd powers off) or kill (QMP quit)
#           hdr*/kslot*/end points always use kill (needs the exact moment).
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
N=$1 PT=$2 METHOD=$3 R=${4:-checksum} SP=${5:-good-usb3}
OV=$EXP/int-$N.qcow2
TAG="int $PT/$METHOD $R $SP"
P4=$(( $(sgdisk -i 4 "$EXP/base.img" | awk '/First sector/{print $3}') * 512 ))
overlay "$EXP/base.img" "$OV"
TRACE=; case $PT in hdr*|kslot*|end) TRACE=--trace; METHOD=kill ;; esac
vm_up "$N" "$OV" $TRACE || die "first boot"
gpush "$N" >/dev/null
"$HCTL" "$N" throttle "$SP"
pct=0; at=$PT
case $PT in
    p*) pct=${PT#p} ;;
    *@*) pct=${PT#*@} ;;
    end) pct=99.9 ;;
esac
grun "$N" 'systemd-run -q --unit=hx-reenc -p KeyringMode=shared bash /usr/local/lib/hx/reenc.sh start '"$R"
t0=$(date +%s.%N)
case $PT in
    t*) sleep "${PT#t}" ;;
    *) while :; do
           p=$(progress "$N"); p=${p:-0}
           awk -v a="$p" -v b="$pct" 'BEGIN{exit !(a+0 >= b+0)}' && break
           grun "$N" 10 'tail -n1 /run/hx/reenc.log' | grep -q DONE && { log "finished before the point"; break; }
           sleep 0.3
       done ;;
esac
case $PT in
    hdrA*) RANGE=$P4-$((P4 + 4096)) ;;
    hdrB*) RANGE=$((P4 + 16384))-$((P4 + 20480)) ;;
    kslot*) RANGE=$((P4 + 32768))-$((P4 + 16777216)) ;;
    end)   RANGE=$P4-$((P4 + 16777216)) ;;
esac
if [ -n "$TRACE" ]; then
    if [ "$PT" = end ]; then   # wait until the data pass is done, then catch the next header write
        while p=$(progress "$N"); awk -v a="${p:-0}" 'BEGIN{exit !(a < 100)}'; do sleep 0.2; done
    fi
    hit=$(timeout 300 "$HCTL" "$N" killwhen "$RANGE")
    what="$hit"
else
    p=$(progress "$N")
    if [ "$METHOD" = pull ]; then "$HCTL" "$N" pull; else "$HCTL" "$N" quit; fi
    what="at ${p:-?}% $(awk "BEGIN{printf \"%.1f\", $(date +%s.%N) - $t0}")s"
fi
vm_gone "$N" 30 && gone=yes || { gone=NO; vm_kill "$N"; }
result "$TAG interrupted $what (VM stopped by itself: $gone)"
# Restart, as the user would: same stick, password typed at the prompt.
t1=$(date +%s)
if ! vm_up "$N" "$OV"; then
    "$HCTL" "$N" screenshot "$SHOTS/int-$N-$PT-noboot.png" >/dev/null
    keep=$EXP/failed-$N-$PT-$(date +%H%M%S).qcow2; vm_kill "$N"; mv "$OV" "$keep"
    result "$TAG RESTART NOT REACHED (no agent; see screenshot int-$N-$PT-noboot.png: prompt or desktop?), disk kept as $keep; finish with t-resume.sh"; exit 1
fi
gpush "$N" >/dev/null
result "$TAG restart: unlocked in $(( $(date +%s) - t1 ))s; $(grun "$N" 'sleep 4; cat /run/hx/keyring.log; python3 /usr/local/lib/hx/luks-summary.py $(blkid -t TYPE=crypto_LUKS -o device); journalctl -b -o short-monotonic --no-pager | grep -E "systemd-cryptsetup\[" | grep -viE "set cipher" | tail -n3 | cut -c1-160' | tr '\n' ' ')"
out=$(grun "$N" 1800 'systemd-run -q --wait --pipe -p KeyringMode=shared bash /usr/local/lib/hx/s3.sh '"$R")
result "$TAG resume: $(echo "$out" | tr '\n' ' ') $(grun "$N" 'grep -o "pw-from=[a-z]*" /run/hx/reenc.log | tail -1')"
result "$TAG $(grun "$N" 900 'bash /usr/local/lib/hx/verify.sh')"
vm_kill "$N"
[ "${KEEP_OV:-0}" = 1 ] || rm -f "$OV"
