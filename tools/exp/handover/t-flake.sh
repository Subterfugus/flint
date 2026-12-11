#!/bin/bash
# Repro for the intermittent restart failure: the password is typed (QMP send-key)
# but the boot never unlocks. Boots DISK (via a throwaway overlay) COUNT times,
# screenshots the prompt before typing, and on a failure tries Escape (Plymouth's
# details toggle) and slow retyping before giving up.
# Usage: ./t-flake.sh NAME DISK [COUNT]
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
N=$1 D=$2 C=${3:-6}
space "flake $N"
for i in $(seq 1 "$C"); do
    overlay "$D" "$EXP/flake-$N.qcow2"
    "$HX/hvm.sh" "$N" --stick "$EXP/flake-$N.qcow2"
    sleep 14; "$HCTL" "$N" screenshot "$SHOTS/flake-$N-$i-prompt.png" >/dev/null
    if HX_TRIES=1 "$HCTL" "$N" unlock "$PW" 1 >/dev/null 2>&1; then
        result "flake $N $i/$C $(basename "$D"): unlocked on the first typing"
    else
        "$HCTL" "$N" screenshot "$SHOTS/flake-$N-$i-stuck.png" >/dev/null
        r="NOT unlocked after the first typing (flake-$N-$i-stuck.png)"
        "$HCTL" "$N" key esc >/dev/null 2>&1; sleep 2
        "$HCTL" "$N" screenshot "$SHOTS/flake-$N-$i-esc.png" >/dev/null
        if HX_TRIES=2 "$HCTL" "$N" unlock "$PW" 3 >/dev/null 2>&1; then r+="; unlocked after Escape + retyping"
        else r+="; still not after Escape + 2 more typings"; "$HCTL" "$N" screenshot "$SHOTS/flake-$N-$i-final.png" >/dev/null; fi
        result "flake $N $i/$C $(basename "$D"): $r"
    fi
    vm_kill "$N"
done
done_disk "$EXP/flake-$N.qcow2"
