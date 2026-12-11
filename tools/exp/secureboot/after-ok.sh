#!/bin/bash
# What follows shim's "Verification failed: (0x1A) Security Violation" box
# once the user presses OK (sbat-grub variant): screenshots 3 s and 15 s later.
set -uo pipefail
. "$(dirname "$0")/env.sh"
R=$WORK/runs/sbat-grub-ok; rm -rf "$R"; mkdir -p "$R"
vmquit uefi-sb >/dev/null 2>&1 || true
SB_VARS=$WORK/vars/sbat-grub.fd $RUNVM uefi-sb --image "$IMAGE" --headless --memory 2560 >/dev/null
for i in $(seq 15); do timeout 1 tail -f /dev/null; done
$VMCTL uefi-sb screenshot "$R/box.png"; $VMCTL uefi-sb key ret
for i in 1 2 3; do timeout 1 tail -f /dev/null; done; $VMCTL uefi-sb screenshot "$R/ok+3s.png"
for i in $(seq 12); do timeout 1 tail -f /dev/null; done; $VMCTL uefi-sb screenshot "$R/ok+15s.png"
$VMCTL uefi-sb status && kv "sbat-grub-ok: VM still running after OK" || kv "sbat-grub-ok: VM gone after OK"
vmquit uefi-sb >/dev/null 2>&1
tr -d '\r' < "$FLINT/out/vm/uefi-sb-serial.log" | sed 's/\x1b\[[0-9;=]*[A-Za-z]//g' | grep -aE '[A-Za-z]{4}' | grep -av 'ERROR\|│\|─' | tail -8
cp "$R"/*.png "$SHOTS/raw/" 2>/dev/null; for f in "$R"/*.png; do cp "$f" "$SHOTS/raw/sbat-grub-$(basename "$f")"; done
