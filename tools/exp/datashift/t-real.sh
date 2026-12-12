#!/bin/bash
# W0.8 items 1, 2 and 4 on the REAL image (plain.img from mkplain.sh), the stick
# as usb-storage: first start (the prototype initramfs step runs --init-only, the
# password is typed at the prompt), then the online resume on the mounted root.
#
# Usage: ./t-real.sh NAME whole PROFILE            whole run with the latency probe, verify
#        ./t-real.sh NAME cut POINT                power cut (QMP quit), restart, resume, verify
#          POINT  init     during --init-only in the initramfs (first write to the copy area)
#                 idle     after the first start, before any resume (files were written meanwhile)
#                 pN       when the data pass reaches N %
#                 end#K    the K-th header write after the data pass reached 100 %
#                 wipe     the first write over the saved copy, after the last hotzone (window B);
#                          then also: ds-finish.py on the host, one more start
#                 reboot@N not a cut: a normal restart at N %
# NOPROBE=1, STOP_AT=N (whole runs: stop at N %), BOOTSLOW=1 (profile from power-on).
# BASE=file: another base than plain.img.
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
N=$1 WHAT=$2 P=$3; BASE=${BASE:-$EXP/plain.img}
space "real $N $WHAT $P"
OV=$EXP/real-$N.qcow2; overlay "$BASE" "$OV"
P4=$(( $(sgdisk -i 4 "$EXP/plain.img" | awk '/First sector/{print $3}') * 512 ))
P4E=$(( ( $(sgdisk -i 4 "$EXP/plain.img" | awk '/Last sector/{print $3}') + 1 ) * 512 ))
TAG="real $WHAT $P"
state() { grun "$N" 60 'bash /usr/local/lib/hx/ds-state.sh'; }
resume_start() { grun "$N" 'systemd-run -q --unit=hx-reenc bash /usr/local/lib/hx/ds-resume.sh'; }
wait_done() { while ! grun "$N" 60 'tail -n1 /run/hx/reenc.log' 2>/dev/null | grep -q DONE; do sleep "${1:-4}"; done; }
if [ "$WHAT" = whole ]; then
    vm_up "$N" "$OV" ${BOOTSLOW:+--speed "$P"} >/dev/null || { "$HCTL" "$N" screenshot "$SHOTS/real-$N-noboot.png"; vm_kill "$N"; die boot; }
    gpush "$N" >/dev/null
    result "$TAG first start: $(state)"
    STL=$EXP/vm/$N.stalls; : > "$STL"
    "$HCTL" "$N" stalls "$P" >> "$STL" 2>&1 & SPID=$!
    if [ "${NOPROBE:-0}" = 1 ]; then grun "$N" 'mkdir -p /run/hx; echo "0 0 0 -1 0" > /run/hx/lat.log'; TAG="$TAG noprobe"
    else grun "$N" 'systemd-run -q --unit=hx-lat bash /usr/local/lib/hx/latency.sh'; fi
    sleep 20
    result "$TAG idle: $(grun "$N" 'bash /usr/local/lib/hx/latsum.sh')"
    up0=$(grun "$N" 'cut -d" " -f1 /proc/uptime')
    resume_start; shot=0
    while :; do
        sleep 10; out=$(grun "$N" 200 'tail -n1 /run/hx/reenc.log')
        case $out in *DONE*) break ;; esac
        [ $shot = 0 ] && { shot=1; "$HCTL" "$N" screenshot "$SHOTS/real-$N-$P-during.png" >/dev/null; }
        [ -n "${STOP_AT:-}" ] && { pc=$(progress "$N"); awk -v a="${pc:-0}" -v b="$STOP_AT" 'BEGIN{exit !(a+0 >= b+0)}' && { out="STOPPED at $pc %"; break; }; }
    done
    result "$TAG finished: $(echo "$out" | cut -c1-200); $(grun "$N" 'python3 /usr/local/lib/hx/progress-times.py 2>&1 | tail -n1')"
    result "$TAG during: $(grun "$N" "bash /usr/local/lib/hx/latsum.sh $up0")"
    grun "$N" 'systemctl stop hx-lat 2>/dev/null; true'
    kill "$SPID" 2>/dev/null; "$HCTL" "$N" throttle off
    result "$TAG stalls: $(grep -c ' stall [0-9]' "$STL") applied"
    [ -z "${STOP_AT:-}" ] && result "$TAG $(grun "$N" 900 'bash /usr/local/lib/hx/verify.sh')"
    vm_kill "$N"; done_disk "$OV"; exit 0
fi
if [ "$P" = init ]; then
    "$HX/hvm.sh" "$N" --stick "$OV" --trace --speed flash-cheap >/dev/null 2>&1
    what=$(timeout 180 "$HCTL" "$N" killwhen "$((P4E - 16777216))-$P4E")
else
    vm_up "$N" "$OV" --trace >/dev/null || { vm_kill "$N"; die boot; }
    gpush "$N" >/dev/null
    result "$TAG first start: $(state)"
    "$HCTL" "$N" throttle good-usb3
    # files written to the half-converted stick must survive too
    grun "$N" 'head -c 60M /dev/urandom > /srv/hx-new.bin; sha256sum /srv/hx-new.bin > /srv/hx-new.sha256; sync'
    case $P in
    idle) what="idle"; "$HCTL" "$N" quit >/dev/null 2>&1 ;;
    *)  resume_start; pct=${P#p}; pct=${pct#reboot@}; case $P in end*) pct=100 ;; wipe) pct=90 ;; esac
        while p=$(progress "$N"); awk -v a="${p:-0}" -v b="$pct" 'BEGIN{exit !(a < b)}'; do sleep 0.3; done
        case $P in
        end*) what="after 100 %: $(timeout 100 "$HCTL" "$N" killwhen "$P4-$((P4 + 32768))#${P#*#}")" ;;
        wipe) "$HCTL" "$N" throttle flash-cheap
            what="over the saved copy: $(timeout 300 "$HCTL" "$N" killwhen "$((P4E - 16777216))-$P4E")" ;;
        reboot*) what="restart at $p %"; grun "$N" 5 'systemctl reboot' >/dev/null 2>&1
            b0=$(grep -c "BdsDxe: starting" "$EXP/vm/$N-serial.log"); t0=$SECONDS
            while [ "$(grep -c "BdsDxe: starting" "$EXP/vm/$N-serial.log")" -le "$b0" ] && [ $((SECONDS - t0)) -lt 200 ]; do sleep 1; done
            what="$what, firmware restarted after $((SECONDS - t0)) s"; "$HCTL" "$N" quit >/dev/null 2>&1 ;;
        *) what="at $p %"; "$HCTL" "$N" quit >/dev/null 2>&1 ;;
        esac ;;
    esac
fi
vm_gone "$N" 30 || vm_kill "$N"
nb=$(nbd_attach "$OV" ro); hs=$(sudo cryptsetup luksDump --dump-json-metadata "${nb}p4" 2>/dev/null | python3 "$HX/guest/luks-st.py"); nbd_detach "$nb"
result "$TAG cut: $what; on the stick: $hs"
if ! vm_up "$N" "$OV" >/dev/null; then
    "$HCTL" "$N" screenshot "$SHOTS/real-$N-$P-noboot.png" >/dev/null; vm_kill "$N"
    result "$TAG RESTART FAILED (screenshot real-$N-$P-noboot.png)"; done_disk "$EXP/vm/$N.trace"; exit 1
fi
gpush "$N" >/dev/null
result "$TAG next start: $(state)"
if grun "$N" 'cryptsetup luksDump $(blkid -t TYPE=crypto_LUKS -o device | head -n1) | grep -q online-reencrypt'; then
    resume_start; wait_done
    result "$TAG resumed: $(grun "$N" 'grep -v "^{" /run/hx/reenc.log | tail -n3 | tr "\n" " "')"
    if [ "$P" = wipe ]; then
        vm_kill "$N"; nb=$(nbd_attach "$OV")
        result "$TAG finisher: $(sudo python3 "$HX/guest/ds-finish.py" finish "${nb}p4"); now $(sudo cryptsetup luksDump --dump-json-metadata "${nb}p4" | python3 "$HX/guest/luks-st.py")"
        sudo blockdev --flushbufs "${nb}p4"; nbd_detach "$nb"
        vm_up "$N" "$OV" >/dev/null || { vm_kill "$N"; result "$TAG NO START AFTER THE FINISHER"; exit 1; }
        gpush "$N" >/dev/null; result "$TAG start after the finisher: $(state)"
    fi
fi
result "$TAG $(grun "$N" 900 'bash /usr/local/lib/hx/verify.sh; [ -f /srv/hx-new.sha256 ] && sha256sum -c /srv/hx-new.sha256' | tr '\n' ' ')"
vm_kill "$N"; done_disk "$OV" "$EXP/vm/$N.trace"
