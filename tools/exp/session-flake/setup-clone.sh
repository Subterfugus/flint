#!/bin/bash
# Test-only tweak of the WSL clone's tools/run-vm.sh for boot-loop.py
# (never committed to run-vm.sh itself, which the integration task owns):
#   VM_SMP=N        number of virtual CPUs (default 2, as before)
#   QEMU_EXTRA=...  extra QEMU arguments, split on spaces (boot-loop.py's
#                   variant B passes "-smbios type=11,..." with the fix)
set -euo pipefail
f=${1:-$HOME/flint-w18}/tools/run-vm.sh
grep -q QEMU_EXTRA "$f" && { echo "already patched"; exit 0; }
sed -i 's/-cpu host -smp 2 -m "\$MEMORY"/-cpu host -smp "${VM_SMP:-2}" -m "$MEMORY"/' "$f"
sed -i 's/^rm -f "\$QMP"$/read -r -a _extra <<< "${QEMU_EXTRA:-}"; ARGS+=("${_extra[@]}")\nrm -f "$QMP"/' "$f"
grep -n -E 'VM_SMP|QEMU_EXTRA' "$f"
