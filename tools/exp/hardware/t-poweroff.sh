#!/bin/bash
# Does the PC really switch off after it has slept? (W0.5: in BIOS mode
# flint-unplugd asked for a power-off and QEMU stayed on.)
#
#   t-poweroff.sh CASE [--mode uefi|bios] [--nosleep] [--base IMAGE]
#
# CASE  normal     systemctl poweroff, stick plugged in
#       pull       unplug the stick (asleep, unless --nosleep): flint-unplugd
#       fallback   as pull, with a prototype fallback running: 5 s after the
#                  disk vanished, "echo b > /proc/sysrq-trigger" (restart at
#                  once). reboot(2) can't be used for that: the kernel keeps
#                  its reboot lock when a power-off fails.
# A restart is seen as a QMP RESET event / a fresh start-up screen.
set -uo pipefail
. "$(dirname "$0")/env.sh"
CASE=$1; shift; MODE=bios SLEEP=1 LABEL=""
while [ $# -gt 0 ]; do
    case $1 in
        --mode) MODE=$2; shift ;;
        --base) BASEIMG=$2; shift ;;
        --label) LABEL=-$2; shift ;;
        --nosleep) SLEEP=0 ;;
        *) die "unknown option $1" ;;
    esac; shift
done
TAG=off-$CASE-$MODE$([ $SLEEP = 0 ] && echo -nosleep)$LABEL; N=w05$RANDOM; S="python3 $HW/sctl.py $N"
OUT=$EXP/$TAG.log; : > "$OUT"
say() { printf '%s %s\n' "$(date +%T.%3N)" "$*" | tee -a "$OUT" >&2; }
grun() { timeout "${2:-90}" $S run --timeout "$((${2:-90} - 5))" "$1" 2>&1 | tee -a "$OUT"; }
o=$(overlay "$TAG")
trap '$S quit >/dev/null 2>&1; rm -f "$o" "$EXP/vm/$N".* "$EXP/vm/$N"-*' EXIT
"$HW/svm.sh" "$N" --stick "$o" --mode "$MODE" 2>>"$OUT" || exit 1
$S wait-agent 400 >/dev/null || { say "FAIL no agent"; exit 1; }
sleep 15
if [ "$CASE" = fallback ]; then
    cat > "$EXP/vm/$N.guest" <<'EOF_GUEST'
cat > /run/fallback.sh <<'EOF_FB'
mkfifo /run/fb; exec 9<>/run/fb 8>/dev/kmsg 7>/proc/sysrq-trigger
while [ -e /sys/dev/block/8:0 ]; do read -t 0.5 -u 9 x; done
echo "<0>fallback: the disk is gone; restart in 5 s if the power is still on" >&8
read -t 5 -u 9 x
echo "<0>fallback: still running: restarting now" >&8
echo b >&7
EOF_FB
systemd-run -q bash /run/fallback.sh; sleep 1; echo started
EOF_GUEST
    grun "$(cat "$EXP/vm/$N.guest")"
fi
if [ $SLEEP = 1 ]; then
    grun 'systemctl suspend' 20; $S waitstate suspended 60 >/dev/null || { say "FAIL not suspended"; exit 1; }
    sleep 4; [ "$CASE" = normal ] || $S pull; sleep 2
    $S wake; say wake
    [ "$CASE" = normal ] && { $S wait-agent 60 >/dev/null; sleep 5; }
fi
if [ "$CASE" = normal ]; then say "systemctl poweroff"; timeout 10 $S run --timeout 5 'systemctl poweroff' >/dev/null 2>&1
elif [ $SLEEP = 0 ]; then say pull; $S pull; fi
if [ "$CASE" = fallback ]; then
    # the stick is gone, so a restarted PC shows its firmware's "no boot disk"
    for i in $(seq 20); do sleep 1; $S gone 0.1 >/dev/null && break; done
    $S screenshot "$SHOTS/$TAG.png" >/dev/null 2>&1
fi
if g=$($S gone 60); then say "RESULT off"
else say "RESULT NOT off after 60 s (state $($S state))"; $S screenshot "$SHOTS/$TAG-60s.png" >/dev/null; fi
tail -n 12 "$EXP/vm/$N-serial.log" | cut -c1-160 >> "$OUT"
say "done $TAG"
