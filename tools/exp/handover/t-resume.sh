#!/bin/bash
# Finish an interrupted run whose restart was not reached by the harness
# (t-interrupt.sh keeps such disks as failed-NAME-POINT-TIME.qcow2): boot a
# throwaway overlay of it, unlock by typing, then the same S3 + verify steps.
# Usage: ./t-resume.sh NAME DISK [RESILIENCE]
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
N=$1 D=$2 R=${3:-checksum}
space "resume $N"
TAG="resume-kept $(basename "$D")"
OV=$EXP/resume-$N.qcow2; overlay "$D" "$OV"
t1=$(date +%s)
if ! vm_up "$N" "$OV" && ! "$HCTL" "$N" agent 300; then
    "$HCTL" "$N" screenshot "$SHOTS/resume-$N-$(basename "$D" .qcow2).png" >/dev/null
    result "$TAG: harness could not reach the agent again (screenshot resume-$N-$(basename "$D" .qcow2).png)"
    vm_kill "$N"; rm -f "$OV"; exit 1
fi
gpush "$N" >/dev/null
result "$TAG agent: $(grun "$N" 'systemctl list-units --failed --no-legend | head -5; journalctl -b -o short-monotonic --no-pager | grep -iE "flint-test-agent|virtio.ports|timed out|dependency" | head -8 | cut -c1-200' | tr '\n' ' ')"
result "$TAG restart: unlocked in $(( $(date +%s) - t1 ))s; $(grun "$N" 'sleep 4; cat /run/hx/keyring.log; python3 /usr/local/lib/hx/luks-summary.py $(blkid -t TYPE=crypto_LUKS -o device)' | tr '\n' ' ')"
out=$(grun "$N" 1800 'systemd-run -q --wait --pipe -p KeyringMode=shared bash /usr/local/lib/hx/s3.sh '"$R")
result "$TAG resume: $(echo "$out" | tr '\n' ' ') $(grun "$N" 'grep -o "pw-from=[a-z]*" /run/hx/reenc.log | tail -1')"
result "$TAG $(grun "$N" 900 'bash /usr/local/lib/hx/verify.sh')"
vm_kill "$N"; done_disk "$OV"
