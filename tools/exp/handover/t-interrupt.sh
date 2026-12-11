#!/bin/bash
# W0.3 item 1 (HO-2/HO-3): interrupt the design's online re-encryption of the
# mounted root at a chosen point, restart, unlock by typing, let the stick
# resume, verify.
#
# Usage: ./t-interrupt.sh NAME POINT METHOD [RESILIENCE] [SPEED]
#   POINT   tN        N seconds after the command starts (t1 = keyslot creation)
#           pN        when progress reaches N % (p99.5 = last seconds)
#           hdrA@N    first write to the primary LUKS2 header (P4+0..4K) after N %
#           hdrB@N    first write to the secondary header copy (P4+16K..20K) after N %
#           kslot@N   first write to the keyslot/checksum area (P4+32K..16M) after N %
#           first#K   the K-th write to the header area (P4+0..16M) after the start
#           end, end#K  the first (K-th) header-area write after the data pass reached 100 %
#           kold, kold#K  the first (K-th) write into the OLD password slot's area
#                     (slot 1's area in hdr0.img): only cryptsetup's final wipe writes there,
#                     and it comes BEFORE --progress-json says 100 %, so it is armed from the start
#   METHOD  pull    QMP device_del (flint-unplugd powers off)
#           kill    QMP quit (power cut)
#           reboot  `systemctl reboot` in the guest (SIGTERM to cryptsetup; a normal restart)
#           hdr*/kslot*/first*/end* points always use kill (needs the exact moment).
# BASE=base-fix.qcow2 (default): the stick with item 1's fixes (mkfix.sh); the
# resume then runs by itself at start-up (hx-s3.service) and the harness only
# types the password and waits. BASE=base.img: the design as written; the
# harness runs the fixed S3 (guest/s3.sh) by hand after the unlock.
# The test disk is deleted at the end (KEEP=1 keeps it).
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
N=$1 PT=$2 METHOD=$3 R=${4:-checksum} SP=${5:-good-usb3}
BASE=${BASE:-base-fix.qcow2}
AUTO=0; [ "$BASE" = base-fix.qcow2 ] && AUTO=1
space "int $N $PT"
OV=$EXP/int-$N.qcow2
TAG="int $PT/$METHOD $R $SP base=$BASE"
VKD=$EXP/vk_digest   # the shipped volume-key digest salt, for luks-state.py on the host
[ -s "$VKD" ] || cryptsetup luksDump --dump-json-metadata "$EXP/hdr0.img" | python3 -c 'import json,sys; print([d["salt"] for d in json.load(sys.stdin)["digests"].values() if "0" in d["segments"]][0])' > "$VKD"
P4=$(( $(sgdisk -i 4 "$EXP/base.img" | awk '/First sector/{print $3}') * 512 ))
overlay "$EXP/$BASE" "$OV"
TRACE=; case $PT in hdr*|kslot*|end*|first*|kold*) TRACE=--trace; METHOD=kill ;; esac
if ! vm_up "$N" "$OV" $TRACE >/dev/null; then   # one retry: the host is shared and sometimes stalls QEMU
    "$HCTL" "$N" screenshot "$SHOTS/int-$N-$PT-firstboot.png" >/dev/null 2>&1; vm_kill "$N"; overlay "$EXP/$BASE" "$OV"
    vm_up "$N" "$OV" $TRACE >/dev/null || { vm_kill "$N"; done_disk "$OV" "$EXP/vm/$N.trace"; die "first boot (twice)"; }
fi
gpush "$N" >/dev/null
"$HCTL" "$N" throttle "$SP"
pct=0
case $PT in
    p*) pct=${PT#p} ;;
    *@*) pct=${PT#*@} ;;
esac
case $PT in
    hdrA*) RANGE=$P4-$((P4 + 4096)) ;;
    hdrB*) RANGE=$((P4 + 16384))-$((P4 + 20480)) ;;
    kslot*) RANGE=$((P4 + 32768))-$((P4 + 16777216)) ;;
    end|first) RANGE=$P4-$((P4 + 16777216)) ;;
    end*|first*) RANGE=$P4-$((P4 + 16777216))"#${PT#*#}" ;;
    kold*) read -r ko ks < <(cryptsetup luksDump --dump-json-metadata "$EXP/hdr0.img" | python3 -c 'import json,sys; a=json.load(sys.stdin)["keyslots"]["1"]["area"]; print(a["offset"], a["size"])')
           RANGE=$((P4 + ko))-$((P4 + ko + ks)); [ "$PT" = kold ] || RANGE+="#${PT#*#}" ;;
esac
KW=
if [ "${PT%%#*}" = first ] || [ "${PT:0:4}" = kold ]; then   # armed from the very start
    ( timeout 1500 "$HCTL" "$N" killwhen "$RANGE" > "$EXP/vm/$N.kw" ) & KW=$!; sleep 1
fi
grun "$N" 'systemd-run -q --unit=hx-reenc -p KeyringMode=shared bash /usr/local/lib/hx/reenc.sh start '"$R"
t0=$(date +%s.%N)
case $PT in
    t*|first*|end*|kold*) [ "${PT:0:1}" = t ] && sleep "${PT#t}" ;;
    *) while :; do
           p=$(progress "$N"); p=${p:-0}
           awk -v a="$p" -v b="$pct" 'BEGIN{exit !(a+0 >= b+0)}' && break
           grun "$N" 10 'tail -n1 /run/hx/reenc.log' | grep -q DONE && { log "finished before the point"; break; }
           sleep 0.3
       done ;;
esac
if [ -n "$TRACE" ]; then
    case $PT in end*)   # wait until the data pass is done, then catch the K-th header write
        while p=$(progress "$N"); awk -v a="${p:-0}" 'BEGIN{exit !(a < 100)}'; do sleep 0.2; done ;;
    esac
    if [ -n "$KW" ]; then wait "$KW"; what=$(cat "$EXP/vm/$N.kw"); rm -f "$EXP/vm/$N.kw"
    else what=$(timeout 600 "$HCTL" "$N" killwhen "$RANGE"); fi
elif [ "$METHOD" = reboot ]; then
    p=$(progress "$N")
    grun "$N" 5 'systemctl reboot' >/dev/null 2>&1
    what="reboot at ${p:-?}% $(awk "BEGIN{printf \"%.1f\", $(date +%s.%N) - $t0}")s"
else
    p=$(progress "$N")
    if [ "$METHOD" = pull ]; then "$HCTL" "$N" pull; else "$HCTL" "$N" quit; fi
    what="at ${p:-?}% $(awk "BEGIN{printf \"%.1f\", $(date +%s.%N) - $t0}")s"
fi
if [ "$METHOD" = reboot ]; then
    # the guest shuts down by itself (cryptsetup gets SIGTERM); measure how long
    # Once the firmware starts again the shutdown is over (that is what this
    # method tests). Then stop this QEMU and boot a fresh one: after a guest
    # reboot this QEMU's monitor stopped accepting connections (EAGAIN) in two
    # runs, so the password could not be typed into it.
    SER=$EXP/vm/$N-serial.log; b0=$(grep -c "BdsDxe: starting" "$SER" 2>/dev/null)
    ts=$(date +%s); while "$HCTL" "$N" agent 1 >/dev/null 2>&1; do sleep 1; done
    ag=$(( $(date +%s) - ts ))
    shot=0
    while [ "$(grep -c "BdsDxe: starting" "$SER" 2>/dev/null)" -le "$b0" ] && [ $(( $(date +%s) - ts )) -lt "${REBOOT_WAIT:-300}" ]; do
        if [ $shot = 0 ] && [ $(( $(date +%s) - ts )) -ge 90 ]; then   # still shutting down: show the console
            shot=1; "$HCTL" "$N" screenshot "$SHOTS/int-$N-shutdown-90s.png" >/dev/null 2>&1
            "$HCTL" "$N" qmp human-monitor-command '{"command-line":"sendkey esc"}' >/dev/null 2>&1; sleep 3
            "$HCTL" "$N" screenshot "$SHOTS/int-$N-shutdown-90s-text.png" >/dev/null 2>&1
        fi
        sleep 1
    done
    gone="rebooting, agent gone after ${ag}s, firmware restarted after $(( $(date +%s) - ts ))s; stopped there"
    vm_kill "$N"; METHOD=reboot-done
else
    vm_gone "$N" 30 && gone=yes || { gone=NO; vm_kill "$N"; }
fi
# the header as the cut left it (host, read-only, from the overlay)
if [ "$METHOD" != reboot ]; then
    nb=$(nbd_attach "$OV" ro)
    hs=$(sudo python3 "$HX/guest/luks-state.py" "${nb}p4" "$VKD"; sudo python3 "$HX/guest/luks-summary.py" "${nb}p4" | cut -c1-260)
    sudo cryptsetup luksDump --dump-json-metadata "${nb}p4" > "$EXP/vm/$N-$PT-cut.json" 2>/dev/null
    nbd_detach "$nb"
else hs="(not read: the VM kept running)"; fi
result "$TAG interrupted $what (VM stopped: $gone); header: $(echo "$hs" | tr '\n' ' ')"
# Restart, as the user would: same stick, password typed at the prompt.
t1=$(date +%s)
ok=$(vm_up "$N" "$OV" >/dev/null && echo y)
[ "$ok" = y ] || { "$HCTL" "$N" agent 180 && ok=y && log "$N: agent answered late"; }
if [ "$ok" != y ]; then
    "$HCTL" "$N" screenshot "$SHOTS/int-$N-$PT-noboot.png" >/dev/null
    result "$TAG RESTART NOT REACHED (screenshot int-$N-$PT-noboot.png)"
    if [ "$KEEP" = 1 ]; then vm_kill "$N"; mv "$OV" "$EXP/failed-$N-$PT.qcow2"; exit 1; fi
    # keep only the header and the facts, then delete the disk. Is it the stick
    # or the harness? A real activation on the host (password, with cryptsetup's
    # hotzone recovery, read-write: the disk is deleted afterwards).
    vm_kill "$N"; nb=$(nbd_attach "$OV")
    sudo cryptsetup luksHeaderBackup --header-backup-file "$EXP/vm/hdr-$N-$PT.img" "${nb}p4"
    sudo chown "$(id -u):$(id -g)" "$EXP/vm/hdr-$N-$PT.img"
    st=$(sudo python3 "$HX/guest/luks-state.py" "${nb}p4" "$VKD")
    if ho=$(printf '%s' "$PW" | sudo cryptsetup open --key-file - "${nb}p4" "hxchk-$N" 2>&1); then
        ho="host: the password OPENS it (recovery ran) => the harness missed the unlock"; sudo cryptsetup close "hxchk-$N"
    else ho="host: password does NOT open it: $(echo "$ho" | tail -n1) => LOCKED OUT"; fi
    result "$TAG restart failure state: $st; $ho"
    nbd_detach "$nb"; done_disk "$OV" "$EXP/vm/$N.trace"; exit 1
fi
unl=$(( $(date +%s) - t1 ))
gpush "$N" >/dev/null
result "$TAG restart: unlocked in ${unl}s; $(grun "$N" 'sleep 4; cat /run/hx/keyring.log; journalctl -b -o cat -u hx-luks-finish.service 2>/dev/null | grep -E "finished|refused|stranded" | tail -n1; journalctl -b -o short-monotonic --no-pager | grep -E "systemd-cryptsetup\[" | grep -viE "set cipher" | tail -n2 | cut -c1-160' | tr '\n' ' ')"
if [ "$AUTO" = 1 ]; then
    # nothing to do: hx-s3.service resumes by itself; wait for its end line
    w=0; while ! grun "$N" 30 'grep -q "S3-AUTO END" /run/hx/s3.log 2>/dev/null'; do
        sleep 10; w=$((w+10)); [ $w -gt 2400 ] && break
    done
    result "$TAG resume (automatic): $(grun "$N" 'grep -vE "^\{" /run/hx/s3.log | grep -vE "^Progress|^Finished" | tail -n6' | tr '\n' ' ')"
else
    out=$(grun "$N" 1800 'systemd-run -q --wait --pipe -p KeyringMode=shared bash /usr/local/lib/hx/s3.sh '"$R")
    result "$TAG resume: $(echo "$out" | tr '\n' ' ') $(grun "$N" 'grep -o "pw-from=[a-z]*" /run/hx/reenc.log | tail -1')"
fi
result "$TAG $(grun "$N" 900 'bash /usr/local/lib/hx/verify.sh; python3 /usr/local/lib/hx/luks-state.py $(blkid -t TYPE=crypto_LUKS -o device | head -n1)')"
vm_kill "$N"
done_disk "$OV" "$EXP/vm/$N.trace"
