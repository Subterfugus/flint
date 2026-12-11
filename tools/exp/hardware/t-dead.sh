#!/bin/bash
# A stick that is still plugged in but no longer works (W0.5, input for
# flint-unplugd trigger C). No sleep involved.
#
#   t-dead.sh CASE [--mode M] [--base IMAGE] [--label TEXT]
#
# CASE  offline   the kernel's own "gave up" state, set by hand:
#                 echo offline > /sys/block/sda/device/state
#       hang20    the stick stops answering for 20 s, then works again
#       hang90    ... for 90 s (longer than the 30 s SCSI command timeout)
#       hang      the stick stops answering and never recovers (watched 5 min)
#       reset     usbreset-style port reset while in use (must be harmless)
#       unbind    the usb-storage driver is unbound from the stick
# "Stops answering" = QEMU holds back the stick's reads and writes (sctl.py
# speed 1); the USB side of the stick still answers, as with a stick whose
# controller is busy or whose flash has died.
# In the guest a bash loop (built-ins only, so it needs no disk) writes the
# disk's SCSI state and whether / is read-only to the kernel log every 2 s.
set -uo pipefail
. "$(dirname "$0")/env.sh"
CASE=$1; shift; MODE=uefi LABEL=""
while [ $# -gt 0 ]; do
    case $1 in
        --mode) MODE=$2; shift ;;
        --base) BASEIMG=$2; shift ;;
        --label) LABEL=-$2; shift ;;
        *) die "unknown option $1" ;;
    esac; shift
done
TAG=dead-$CASE-$MODE$LABEL; N=w05$RANDOM; PORT=$((7000 + RANDOM % 2000))
S="python3 $HW/sctl.py $N"; KM=$EXP/$TAG.kmsg; OUT=$EXP/$TAG.log; : > "$KM"; : > "$OUT"
say() { printf '%s %s\n' "$(date +%T.%3N)" "$*" | tee -a "$OUT" >&2; }
grun() { timeout "${2:-90}" $S run --timeout "$((${2:-90} - 5))" "$1" 2>&1 | tee -a "$OUT"; }
LPID=""; o=$(overlay "$TAG")
cleanup() { [ -n "$LPID" ] && kill "$LPID" 2>/dev/null; $S quit >/dev/null 2>&1; rm -f "$o" "$EXP/vm/$N".* "$EXP/vm/$N"-*; }
trap cleanup EXIT
python3 "$HW/kmsg-listen.py" "$PORT" "$KM" & LPID=$!
"$HW/svm.sh" "$N" --stick "$o" --mode "$MODE" 2>>"$OUT" || exit 1
$S wait-agent 400 >/dev/null || { say "FAIL no agent"; exit 1; }
sleep 20
cat > "$EXP/vm/$N.guest" <<'EOF_GUEST'
ip addr add 10.0.2.15/24 dev enp0s2 2>/dev/null; nmcli device set enp0s2 managed no; ip addr add 10.0.2.15/24 dev enp0s2 2>/dev/null; ip link set enp0s2 up
modprobe netconsole netconsole=6665@10.0.2.15/enp0s2,PORT@10.0.2.2/52:55:0a:00:02:02; dmesg -n 8
echo before > /home/flint/before-dead.txt; sync
cat > /run/watch.sh <<'EOF_WATCH'
mkfifo /run/w; exec 9<>/run/w 8>/dev/kmsg 7</sys/block/sda/device/state
last=""; n=0
while :; do
    st=GONE; [ -e /sys/block/sda/device/state ] && read -r st < /sys/block/sda/device/state
    ro=rw; while read -r a b c d e f g; do [ "$e" = / ] && case $f in ro*) ro=ro ;; esac; done < /proc/self/mountinfo
    n=$((n + 1)); [ "$st $ro" != "$last" ] || [ $((n % 15)) = 0 ] && echo "<4>w05-state: disk=$st root=$ro" >&8
    last="$st $ro"; read -t 2 -u 9 x
done
EOF_WATCH
systemd-run -q bash /run/watch.sh
# something that keeps writing, as a desktop does
systemd-run -q bash -c 'while :; do echo x >> /home/flint/w.txt; sync -d /home/flint/w.txt; read -t 1 x <> <(:); done'
sleep 3; systemctl is-active flint-unplugd; cat /sys/block/sda/device/state /sys/block/sda/device/timeout
EOF_GUEST
grun "$(sed "s/PORT@/$PORT@/" "$EXP/vm/$N.guest")"
say "inject: $CASE"; T0=$(date +%s.%N); HEALS=1
case $CASE in
    offline) HEALS=0; timeout 10 $S run --timeout 5 'echo offline > /sys/block/sda/device/state' >/dev/null 2>&1 ;;
    unbind) HEALS=0; timeout 10 $S run --timeout 5 'echo -n 2-2:1.0 > /sys/bus/usb/drivers/usb-storage/unbind' >/dev/null 2>&1 ;;
    reset) grun 'for i in 1 2 3; do python3 -c "import fcntl,os; b=open(\"/sys/bus/usb/devices/2-2/busnum\").read(); d=open(\"/sys/bus/usb/devices/2-2/devnum\").read(); fcntl.ioctl(os.open(\"/dev/bus/usb/%03d/%03d\" % (int(b),int(d)), os.O_WRONLY), 21780, 0)"; sleep 2; done' ;;
    hang20) $S speed 1; sleep 20; $S speed 0; say "the stick answers again" ;;
    hang90) $S speed 1; sleep 90; $S speed 0; say "the stick answers again" ;;
    hang) HEALS=0; $S speed 1 ;;
esac
W=30; [ "$CASE" = hang ] && W=300
if g=$($S gone $W); then say "RESULT VM powered off ${g}s later"
else
    say "RESULT still running after $W s"
    $S screenshot "$SHOTS/$TAG.png" >/dev/null
    grun 'echo after > /home/flint/after.txt && sync -f /home/flint && echo write-ok || echo WRITE-FAILED; btrfs device stats / | grep -v " 0$" || echo "no btrfs errors"' 60
fi
$S quit >/dev/null 2>&1; $S speed 0 >/dev/null 2>&1; sleep 2
say "kernel messages:"
grep -v "audit\|run_delalloc\|delalloc range\|journald" "$KM" | awk -v t="$T0" '$1 >= t - 3 { $1 = sprintf("%+.1f", $1 - t); print }' | cut -c1-200 | head -120 >> "$OUT"
say "second boot"
"$HW/svm.sh" "$N" --stick "$o" --mode "$MODE" 2>>"$OUT"
if $S wait-agent 240 >/dev/null; then
    grun 'cat /home/flint/before-dead.txt; btrfs device stats / | grep -v " 0$" || echo "btrfs: no device errors"; btrfs scrub start -B / 2>&1 | grep -iE "error|status" | head -4' 240
else say "FAIL second boot"; fi
say "done $TAG"
