#!/bin/bash
# Run a command as root in the prepared disk and keep the result:
# boots prep.qcow2 (default entry, factory key), pushes guest/ to
# /run/exp-guest, runs CMD through the agent, powers off and commits the
# throwaway overlay into prep.qcow2. Usage: guest-fix.sh "CMD"
set -euo pipefail
. "$(dirname "$0")/env.sh"; . "$EXP/lib.sh"
M=uefi
vm_start $M
payload=$(tar -C "$EXP" -cz guest layouts.sh | base64 -w0)
grun $M "rm -rf /run/exp-guest; mkdir -p /run/exp-guest; echo $payload | base64 -d | tar -xz -C /run/exp-guest; mv /run/exp-guest/guest/* /run/exp-guest/"
T=900 grun $M "$1"
grun $M "sync; (sleep 1; systemctl poweroff) >/dev/null 2>&1 &" || true
for i in $(seq 90); do $VMCTL $M status >/dev/null 2>&1 || break; sleep 2; done
$VMCTL $M status >/dev/null 2>&1 && { echo "VM did not power off"; exit 1; }
qemu-img commit -q "$FLINT/out/vm/$M.qcow2" && echo "committed into $DISK"
