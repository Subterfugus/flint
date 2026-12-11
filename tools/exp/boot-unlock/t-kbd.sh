#!/bin/bash
# PW-K1/PW-K2 matrix: for each case, one-shot boot an entry, press the PHYSICAL
# keys of that layout's test password, and see whether the stick unlocks.
# Afterwards read back what the prompt actually received (root's keyring).
# Usage: t-kbd.sh MODE CASE...   CASE = ENTRY:LAYOUT  e.g. exp-kbd-de:de exp-txt-fr:fr
. "$(dirname "$0")/env.sh"; . "$EXP/lib.sh"
M=$1; shift
vm_start $M || exit 1
for c in "$@"; do
    E=${c%%:*} L=${c#*:}
    eval "K=\$KEYS_$L"
    reboot_to $M "$E" || { kv "kbd $M $E: could not arm/reboot"; continue; }
    wait_prompt $M "kbd-$M-$E-prompt"
    type_pw $M $K
    if unlocked $M 75; then res=UNLOCKED; else
        res=FAILED; shot $M "kbd-$M-$E-fail"
        type_pw $M $KEYS_main
        unlocked $M 120 || { kv "kbd $M $E: STUCK (main password did not unlock either)"; exit 1; }
    fi
    got=$(grun $M 'systemd-run --wait --pipe -q -p KeyringMode=shared sh -c "keyctl pipe %user:cryptsetup" | tr "\0" "|"')
    kb=$(grun $M 'journalctl -b -o cat --no-pager -t flint-boot-keyboard | head -1')
    kv "kbd $M $E layout=$L: $res; prompt received: '$got' (want '$(eval echo "\$PW_$L")'); $kb"
done
vmquit $M
