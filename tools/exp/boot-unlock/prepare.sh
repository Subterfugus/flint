#!/bin/bash
# Build the prepared test disk: boot a copy of the dev image (factory key),
# push guest/ in, run guest/prep.sh, power off, keep the result as
# $WORK/prep.qcow2 (a qcow2 on top of $WORK/base.img; the dev image itself is
# never touched). Usage: prepare.sh [DEV-IMAGE]
set -euo pipefail
. "$(dirname "$0")/env.sh"
SRC=${1:-}
if [ -n "$SRC" ] || [ ! -f "$WORK/base.img" ]; then
    SRC=${SRC:-$(ls -t ~/flint-integration/out/flint-DEV-*.img | head -n1)}
    flock -n /run/lock/flint-build.lock true || { echo "a build is running; try later"; exit 1; }
    echo "copying $SRC"; cp --sparse=always "$SRC" "$WORK/base.img"
fi
MODE=uefi
vmquit $MODE || true
$RUNVM $MODE --image "$WORK/base.img" --headless --memory 2560
$VMCTL $MODE wait-agent 300
# push guest/ (small text files) through the agent as a tar stream in base64
payload=$(tar -C "$EXP" -cz guest layouts.sh | base64 -w0)
grun $MODE "rm -rf /run/exp-guest; mkdir -p /run/exp-guest; echo $payload | base64 -d | tar -xz -C /run/exp-guest; mv /run/exp-guest/guest/* /run/exp-guest/; ls -R /run/exp-guest | head"
T=900 grun $MODE "bash /run/exp-guest/prep.sh" 2>&1 | tee "$WORK/prep.log"
grep -q PREP-DONE "$WORK/prep.log" || { echo "prep failed"; exit 1; }
grun $MODE "systemctl poweroff" || true
for i in $(seq 60); do $VMCTL $MODE status >/dev/null 2>&1 || break; sleep 2; done
mv "$FLINT/out/vm/$MODE.qcow2" "$WORK/prep.qcow2"
echo "prepared: $WORK/prep.qcow2"
