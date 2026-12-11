#!/bin/bash
# Diagnose what the prompt receives: boot ENTRY, press KEYS + Enter, then the
# main password (+ Enter) and read every attempt back from root's kernel
# keyring (systemd-cryptsetup stores all typed passwords there, NUL-separated).
# Usage: t-diag.sh MODE ENTRY TAG KEYS...
. "$(dirname "$0")/env.sh"; . "$EXP/lib.sh"
M=$1 E=$2 TAG=$3; shift 3
vm_start $M
reboot_to $M $E
wait_prompt $M diag-$TAG-prompt
type_pw $M "$@"
sleep 6; shot $M diag-$TAG-after
type_pw $M $KEYS_main
if unlocked $M 120; then kv "diag $TAG ($M $E): unlocked with main password afterwards"; else kv "diag $TAG: could not unlock with main either"; shot $M diag-$TAG-stuck; exit 1; fi
grun $M 'echo "keyring:"; systemd-run --wait --pipe -q -p KeyringMode=shared sh -c "keyctl pipe %user:cryptsetup | od -An -c"; 
journalctl -b -o short-monotonic --no-pager | grep -E "flint-boot-keyboard|flint-exp-probe|Set cipher|Failed to activate|Finished systemd-cryptsetup|plymouthd.*(SEGV|signal)|plymouth-start.service: (Main|Failed)|console-setup|initqueue" | head -30'
