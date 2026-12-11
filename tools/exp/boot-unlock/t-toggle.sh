#!/bin/bash
# PW-K1 "us chosen with Russian as language", second half: Debian writes
# XKBLAYOUT="us,ru" + grp:alt_shift_toggle. Does Alt+Shift at the prompt switch
# to Cyrillic (an accidental lock-out)? exp-R-A = only install_items (the
# integrated mechanism), exp-R-mod = 91flint-unlock with the W0.2 fix.
# Needs prep-ru.sh. Usage: t-toggle.sh MODE
. "$(dirname "$0")/env.sh"; . "$EXP/lib.sh"
M=${1:-uefi}
vm_start $M || exit 1
for E in ${TOGGLE_ENTRIES:-exp-R-A exp-R-mod}; do
    reboot_to $M $E
    wait_prompt $M toggle-$M-$E-prompt
    keys $M alt-shift; sleep 1; shot $M toggle-$M-$E-after-alt-shift
    type_pw $M $KEYS_us
    if unlocked $M 60; then res="Alt+Shift had no effect: unlocked"; else
        shot $M toggle-$M-$E-fail
        keys $M alt-shift; sleep 1; type_pw $M $KEYS_us
        unlocked $M 90 && res="Alt+Shift SWITCHED the layout: wrong password; a second Alt+Shift switched back and it unlocked" \
                       || { kv "toggle $M $E: STUCK"; exit 1; }
    fi
    got=$(grun $M 'systemd-run --wait --pipe -q -p KeyringMode=shared sh -c "keyctl pipe %user:cryptsetup" | tr "\0" "|"')
    kv "toggle $M $E: $res; prompt received: '$got'"
done
vmquit $M
