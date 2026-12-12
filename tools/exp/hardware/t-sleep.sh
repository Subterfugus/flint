#!/bin/bash
# One sleep/wake test (W0.5, CK-S2 / CK-S3 and variants).
#
#   t-sleep.sh SCEN [--mode uefi|uefi-sb|bios] [--ctrl xhci|ehci] [--s2idle]
#              [--watch] [--base IMAGE] [--label TEXT]
#
# SCEN  plain          suspend, wake (CK-S2)
#       pull           suspend, unplug the stick, wake (CK-S3)
#       replug-same    suspend, unplug, plug the same stick (same serial) into
#                      the same port, wake: a stick that lost power and came
#                      back as itself
#       replug-other   as replug-same but a different USB serial number (what
#                      USB-persist sees when the identity changed)
#       replug-port    same stick, same serial, a DIFFERENT port
#       replug-late    unplug during sleep, wake, plug back 3 s after waking
#       swap           during sleep, put ANOTHER Flint stick ($IMG2) with the
#                      same model and serial into the port
#       elsewhere      during sleep, unplug the stick, start ANOTHER PC (VM) from
#                      it, save a file there, shut that one down, plug the stick
#                      back, wake the first PC
#       nopersist      USB-persist switched off for the stick, then plain
#       pull-early     200 MB unwritten and a 10 MB/s stick: unplug 3 s after
#                      "sleep" was chosen, while Linux is still writing
#       cycles         10 x suspend and wake
# --s2idle suspend-to-idle ("modern standby") instead of S3: no reset of the
#          PC's hardware. Woken by a key press (QEMU's clock alarm can't do it)
# --guard  run the prototype guest/wake-guard.c in the guest
# --shots  screenshots every 0.3 s or so right after waking
# --watch  stop flint-unplugd first, to see what the kernel and btrfs do
#          on their own; then the VM is powered off by the script.
# NetworkManager is told to leave the network card alone, or it takes it
# down for sleep and netconsole goes quiet.
# Every run uses a fresh overlay on BASEIMG. Kernel messages arrive over
# netconsole in $EXP/TAG.kmsg (host time stamps). After a run in which the
# stick went away, the same overlay is booted again to check what was saved
# before sleep and that btrfs is clean (QEMU writes all it receives, so this
# measures Linux, not a stick's cache).
set -uo pipefail
. "$(dirname "$0")/env.sh"
SCEN=$1; shift; MODE=uefi WATCH=0 CTRL=xhci S2I=0 GUARD=0 BURST=0 LABEL=""
while [ $# -gt 0 ]; do
    case $1 in
        --mode) MODE=$2; shift ;;
        --ctrl) CTRL=$2; shift ;;
        --base) BASEIMG=$2; shift ;;
        --label) LABEL=-$2; shift ;;
        --s2idle) S2I=1 ;;
        --watch) WATCH=1 ;;
        --guard) GUARD=1 ;;
        --shots) BURST=1 ;;
        *) die "unknown option $1" ;;
    esac; shift
done
TAG=$SCEN-$MODE$([ $CTRL = xhci ] || echo "-$CTRL")$([ $S2I = 1 ] && echo -s2idle)$([ $WATCH = 1 ] && echo -watch)$([ $GUARD = 1 ] && echo -guard)$LABEL
N=w05$RANDOM; PORT=$((7000 + RANDOM % 2000))
S="python3 $HW/sctl.py $N"
KM=$EXP/$TAG.kmsg; OUT=$EXP/$TAG.log; : > "$KM"; : > "$OUT"
say() { printf '%s %s\n' "$(date +%T.%3N)" "$*" | tee -a "$OUT" >&2; }
grun() { timeout "${2:-90}" $S run --timeout "$((${2:-90} - 5))" "$1" 2>&1 | tee -a "$OUT"; }
LPID=""; o=$(overlay "$TAG"); o2=""; X=()
cleanup() { [ -n "$LPID" ] && kill "$LPID" 2>/dev/null; $S quit >/dev/null 2>&1; rm -f "$o" "$o2" "$EXP/vm/$N".* "$EXP/vm/$N"-*; }
trap cleanup EXIT
[ "$SCEN" = swap ] && { o2=$(overlay "$TAG-2" "$IMG2"); X=(--stick2 "$o2"); }
python3 "$HW/kmsg-listen.py" "$PORT" "$KM" & LPID=$!
"$HW/svm.sh" "$N" --stick "$o" --mode "$MODE" --ctrl "$CTRL" "${X[@]}" 2>>"$OUT" || { say "FAIL VM did not start"; exit 1; }
$S wait-agent 400 >/dev/null || { say "FAIL no agent"; exit 1; }
sleep 20   # let the desktop settle (session, autostart)
# btrfs commit by itself every 10 s; the file below is written right before
# sleep, without fsync, so only the sync at suspend can save it.
grun "uname -r; D=/sys/block/sda; while [ \"\$(cat \$(readlink -f \$D)/serial 2>/dev/null)\" = '' ]; do D=\$(dirname \$(readlink -f \$D)); [ \$D = / ] && break; done
echo \"stick: \$D serial \$(cat \$D/serial) persist \$(cat \$D/power/persist) reset_resume-quirk \$(cat \$D/quirks)\"
nmcli device set enp0s2 managed no; ip addr add 10.0.2.15/24 dev enp0s2 2>/dev/null; modprobe netconsole netconsole=6665@10.0.2.15/enp0s2,$PORT@10.0.2.2/52:55:0a:00:02:02; dmesg -n 8; echo netconsole-ok > /dev/kmsg
btrfs device stats / | grep -v ' 0\$' || true
[ $S2I = 1 ] && echo s2idle > /sys/power/mem_sleep; echo \"sleep mode: \$(cat /sys/power/mem_sleep)\"
[ $SCEN = nopersist ] && echo 0 > \$D/power/persist
[ $WATCH = 1 ] && systemctl stop flint-unplugd; echo \"flint-unplugd: \$(systemctl is-active flint-unplugd)\""
if [ "$SCEN" = cycles ]; then
    for i in $(seq 10); do
        grun 'systemctl suspend' 20
        t=$($S waitstate suspended 60) || { say "FAIL cycle $i never suspended"; exit 1; }
        sleep 2; $S wake; w=$(date +%s.%N)
        $S wait-agent 60 >/dev/null || { say "RESULT cycle $i: no answer after wake"; exit 1; }
        say "cycle $i ok"; sleep 3
    done
    grun 'journalctl -b -k --no-pager | grep -iE "reset .*USB|disconnect|descriptor" | tail -25; btrfs device stats / | grep -v " 0$" || echo "btrfs: no device errors"; journalctl -b --no-pager -u flint-unplugd | tail -3; echo ok > /home/flint/x && sync -f /home/flint && echo write-ok'
    say "RESULT 10 cycles done"; exit 0
fi
if [ $GUARD = 1 ]; then
    gcc -O2 -Wl,-z,now -s -o "$EXP/vm/$N.guard" "$HW/guest/wake-guard.c" 2>/dev/null
    grun "base64 -d <<'B' | gunzip > /run/wake-guard; chmod 755 /run/wake-guard
$(gzip -9c "$EXP/vm/$N.guard" | base64)
B
M=\$(findmnt -no SOURCE / | sed 's/\\[.*//'); systemd-run -q -p OOMScoreAdjust=-1000 /run/wake-guard /dev/sda4 \$M \$(findmnt -no UUID /); sleep 1; dmesg | grep wake-guard"
fi
[ "$SCEN" = pull-early ] && { $S speed 10000000; grun 'head -c 200M /dev/urandom > /home/flint/big.bin; grep -E "Dirty|Writeback:" /proc/meminfo'; }
BEFORE="echo before-sleep-\$(date +%s.%N) > /home/flint/before-$TAG.txt"
say "suspend"
gone_now() { say "stick unplugged (VM state $($S state 2>/dev/null))"; }
act() {   # what happens to the stick while the PC sleeps
    case $SCEN in pull|replug-*|swap|elsewhere) $S pull; gone_now; sleep 1 ;; esac
    if [ "$SCEN" = elsewhere ]; then
        $S detach; local S1=$S; S="python3 $HW/sctl.py $N-b"
        "$HW/svm.sh" "$N-b" --stick "$o" --mode "$MODE" 2>>"$OUT"; $S wait-agent 300 >/dev/null || say "FAIL other PC did not start"
        say "the other PC runs from the stick"; sleep 15
        grun "echo made-elsewhere > /home/flint/elsewhere.txt; head -c 30M /dev/urandom > /home/flint/elsewhere.bin; sync; cat /sys/fs/btrfs/*-*/generation"
        timeout 15 $S run --timeout 10 "systemctl poweroff" >/dev/null 2>&1; $S gone 90 >/dev/null || { say "other PC did not power down"; $S quit; }; sleep 1
        S=$S1; $S attach "$o"; $S plug W05STICK1 2; say "stick back in the first, sleeping PC"
    fi
    case $SCEN in
        replug-same) $S plug W05STICK1 2; say "same stick plugged back, port 2" ;;
        replug-other) $S plug OTHERSER99 2; say "stick plugged back with another serial, port 2" ;;
        replug-port) $S plug W05STICK1 3; say "same stick plugged into port 3" ;;
        swap) $S plug W05STICK1 2 stick2; say "another Flint stick, same model and serial, port 2" ;;
    esac
}
if [ "$SCEN" = pull-early ]; then
    grun "$BEFORE; systemctl suspend" 20 & sleep 3
    $S pull; gone_now; $S speed 0
elif [ $S2I = 1 ]; then
    grun "for w in /sys/devices/platform/i8042/serio*/power/wakeup; do echo enabled > \$w; done; $BEFORE; systemctl suspend" 20
    sleep 8; act; sleep 2
    $S gone 1 >/dev/null && say "NOTE the VM switched off before it was woken"
    timeout 8 $S run --timeout 4 true >/dev/null 2>&1 && say "NOTE awake before the key press" || say "asleep: no answer"
    $S key shift; say "wake (key press)"
else
    grun "$BEFORE; systemctl suspend" 20
    t=$($S waitstate suspended 60) || { say "FAIL never suspended"; exit 1; }
    say "suspended after ${t}s"
    sleep 4; act; sleep 2
    $S wake; say "wake"
    [ $BURST = 1 ] && for i in $(seq -w 12); do $S screenshot "$SHOTS/$TAG-wake-$i.png" >/dev/null 2>&1; say "shot $i"; done
fi
T0=$(date +%s.%N)
[ "$SCEN" = replug-late ] && { sleep 3; $S plug W05STICK1 2 2>&1 | tee -a "$OUT"; say "stick plugged back 3 s after wake"; }
GONE=0
if g=$($S gone 20); then
    say "RESULT VM powered off ${g}s after wake"
    GONE=1
else
    say "RESULT still running 20 s after wake (state $($S state))"
    $S screenshot "$SHOTS/$TAG-1-after.png" >/dev/null
    $S key shift; sleep 3; $S screenshot "$SHOTS/$TAG-1-after-key.png" >/dev/null
    if grep -q "powering off now" "$KM" || grep -qa "powering off now" "$EXP/vm/$N-serial.log"; then
        say "RESULT power-off was asked for but did not happen; asking the kernel what it waits for (sysrq w, l)"
        $S key alt-sysrq-w; sleep 2; $S key alt-sysrq-l; sleep 2
        grep -a -A400 "powering off now" "$EXP/vm/$N-serial.log" | cut -c1-200 > "$EXP/$TAG.hang"
    fi
    if timeout 60 $S wait-agent 50 >/dev/null; then
        say "agent answers"
        # only programs already in memory can run if the stick is gone
        grun 'echo after-wake > /home/flint/after-'$TAG'.txt; sync -f /home/flint && echo write-after-wake-ok || echo WRITE-AFTER-WAKE-FAILED
lsblk -o NAME,TYPE,MOUNTPOINTS | head -12; findmnt -no OPTIONS /
btrfs device stats / | grep -v " 0$" || echo "btrfs: no device errors"
journalctl -b --no-pager | grep -i "flint-unplugd\|logind.*[Ll]ock" | tail -5
loginctl show-session $(loginctl list-sessions --no-legend | awk "{print \$1; exit}") -p LockedHint' 60
    else
        say "RESULT agent does not answer"
    fi
    [ $WATCH = 1 ] && { sleep 30; $S screenshot "$SHOTS/$TAG-2-later.png" >/dev/null; }
    case $SCEN in swap|elsewhere) sleep 15 ;; esac
    $S quit >/dev/null 2>&1; sleep 2
fi
say "kernel messages around sleep and wake (netconsole):"
grep -viE "audit|apparmor|ata[0-9]|smpboot|NVS|CPU" "$KM" | awk '{ $1 = strftime("%T", $1); print }' | cut -c1-220 | head -90 >> "$OUT"
second() {   # second boot: what survived?
    say "second boot of $1"
    "$HW/svm.sh" "$N" --stick "$2" --mode "$MODE" --ctrl "$CTRL" 2>>"$OUT"
    if $S wait-agent 240 >/dev/null; then
        grun "cat /home/flint/before-$TAG.txt 2>/dev/null || echo BEFORE-FILE-MISSING; ls -la /home/flint/big.bin /home/flint/elsewhere* 2>/dev/null; md5sum /home/flint/elsewhere.bin 2>&1 | head -c 300
findmnt -no OPTIONS /; btrfs device stats / | grep -v ' 0\$' || echo 'btrfs: no device errors'
btrfs scrub start -B / 2>&1 | grep -iE 'error|status|summary' | head -5
dmesg | grep -i 'btrfs.*\(error\|warn\|corrupt\|replay\)' | head
journalctl -b -1 --no-pager -n 3 2>&1 | tail -3" 240
        timeout 15 $S run --timeout 10 "systemctl poweroff" >/dev/null 2>&1; $S gone 60 >/dev/null || $S quit
    else say "FAIL second boot of $1: no agent"; $S screenshot "$SHOTS/$TAG-3-noboot.png"; $S quit; fi
}
if [ $GONE = 1 ] || [ $WATCH = 1 ] || [ $SCEN = swap ] || [ $SCEN = elsewhere ]; then second "the same stick" "$o"; fi
[ $SCEN = swap ] && { sleep 2; second "the OTHER stick" "$o2"; }
say "done $TAG"
