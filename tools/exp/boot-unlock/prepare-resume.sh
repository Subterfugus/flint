#!/bin/bash
# Continue prepare.sh when the VM is already up (re-push guest/, re-run prep).
set -euo pipefail
. "$(dirname "$0")/env.sh"
MODE=uefi
payload=$(tar -C "$EXP" -cz guest layouts.sh | base64 -w0)
grun $MODE "rm -rf /run/exp-guest; mkdir -p /run/exp-guest; echo $payload | base64 -d | tar -xz -C /run/exp-guest; mv /run/exp-guest/guest/* /run/exp-guest/"
T=900 grun $MODE "bash /run/exp-guest/prep.sh" 2>&1 | tee "$WORK/prep.log"
grep -q PREP-DONE "$WORK/prep.log" || { echo "prep failed"; exit 1; }
grun $MODE "systemctl poweroff" || true
for i in $(seq 60); do $VMCTL $MODE status >/dev/null 2>&1 || break; sleep 2; done
mv "$FLINT/out/vm/$MODE.qcow2" "$WORK/prep.qcow2"
echo "prepared: $WORK/prep.qcow2"
