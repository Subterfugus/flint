#!/bin/bash
# Start the image under one firmware trust variant and record what happens.
# Usage: run-variant.sh VARIANT [SECONDS]
# Env: DISK, NAME (see below).
#   VARIANT: a name from make-vars.py (both, 2011only, 2023only, sboff,
#            dbx-shim, sbat-shim, sbat-grub) or "stock" (Debian's
#            OVMF_VARS_4M.ms.fd, what tools/test uses in uefi-sb mode today).
# Screenshots every 2 s for the first 40 s (firmware and shim messages are
# short-lived), then waits for the test agent up to SECONDS (default 150).
# Writes $WORK/runs/VARIANT/: serial.log, shots, vars-before/after.fd, diff.
set -uo pipefail
. "$(dirname "$0")/env.sh"
v=$1 wait=${2:-150}
# DISK: start this disk instead of $IMAGE (e.g. a make-shims.sh copy); NAME: run name.
DISK=${DISK:-$IMAGE} NAME=${NAME:-$v}
R=$WORK/runs/$NAME; rm -rf "$R"; mkdir -p "$R"
if [ "$v" = stock ]; then before=/usr/share/OVMF/OVMF_VARS_4M.ms.fd; else before=$WORK/vars/$v.fd; fi
[ -f "$before" ] || { echo "no vars file for $v (run make-vars.py)"; exit 1; }
cp "$before" "$R/vars-before.fd"
vmquit uefi-sb >/dev/null 2>&1 || true
SB_VARS=$before $RUNVM uefi-sb --image "$DISK" --headless --memory 2560 >/dev/null || { kv "$NAME: VM did not start"; exit 1; }
t0=$(date +%s)
for i in $(seq 0 2 40); do
    $VMCTL uefi-sb screenshot "$R/t$(printf %02d "$i").png" >/dev/null 2>&1
    sleep 2
done
if $VMCTL uefi-sb wait-agent "$wait" >/dev/null 2>&1; then
    up=$(( $(date +%s) - t0 ))
    T=30 grun uefi-sb 'echo "sb-state: $(mokutil --sb-state 2>&1 | head -1)"; od -An -tx1 /sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c | sed "s/^/SecureBoot var:/"; echo "SBAT revocations (mokutil): $(mokutil --list-sbat-revocations 2>&1 | tr "\n" " ")"; dmesg | grep -iE "secure ?boot|integrity: Loaded" | head -5; dpkg-query -W shim-signed shim-helpers-amd64-signed grub-efi-amd64-signed linux-image-amd64 2>/dev/null; systemctl is-system-running' > "$R/guest.txt" 2>&1
    $VMCTL uefi-sb screenshot "$R/desktop.png" >/dev/null 2>&1
    kv "$NAME: STARTED (agent after ${up}s) | $(grep -E 'sb-state' "$R/guest.txt")"
else
    $VMCTL uefi-sb screenshot "$R/final.png" >/dev/null 2>&1
    kv "$NAME: DID NOT START within $(( $(date +%s) - t0 ))s"
fi
vmquit uefi-sb >/dev/null 2>&1; sleep 1
cp "$FLINT/out/vm/uefi-sb-serial.log" "$R/serial.log" 2>/dev/null
cp "$FLINT/out/vm/uefi-sb-vars.fd" "$R/vars-after.fd"
python3 -I "$EXP/vars-diff.py" "$R/vars-before.fd" "$R/vars-after.fd" > "$R/vars-diff.txt" 2>&1
echo "-- serial (firmware/shim text):"; tr -d '\r' < "$R/serial.log" | grep -av '^\s*$' | grep -aivE '^\[ *[0-9]' | head -40
echo "-- vars diff:"; cat "$R/vars-diff.txt"
[ -f "$R/guest.txt" ] && { echo "-- guest:"; cat "$R/guest.txt"; }
