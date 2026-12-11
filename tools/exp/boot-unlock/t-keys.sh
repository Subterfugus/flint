#!/bin/bash
# Q1 details: Caps Lock indicator, Num Lock / number pad (PW-K3), dead keys (PW-K4).
. "$(dirname "$0")/env.sh"; . "$EXP/lib.sh"
M=${1:-uefi}
got() { grun $M 'systemd-run --wait --pipe -q -p KeyringMode=shared sh -c "keyctl pipe %user:cryptsetup" | od -An -c | tr -s " " | tr "\n" " "'; }
vm_start $M
# us: Caps Lock icon; then the number pad with Num Lock untouched, then toggled on
reboot_to $M exp-kbd-us
wait_prompt $M keys-$M-us-prompt
keys $M caps_lock; sleep 1; shot $M keys-$M-capslock-on
keys $M f; sleep 1; shot $M keys-$M-capslock-on-typed
keys $M backspace caps_lock; sleep 1; shot $M keys-$M-capslock-off
keys $M shift-f l i n t minus u s kp_1 ret; sleep 6; shot $M keys-$M-numpad-numlock-untouched
keys $M num_lock; sleep 1
keys $M shift-f l i n t minus u s kp_1 ret
if unlocked $M 60; then kv "keys $M numpad: UNLOCKED only after Num Lock was pressed; attempts: $(got)"
else shot $M keys-$M-numpad-fail; type_pw $M $KEYS_main; unlocked $M 90; kv "keys $M numpad: kp_1 with Num Lock on did NOT unlock; attempts: $(got)"; fi
# fr: dead circumflex then e (ê), then the main password
reboot_to $M exp-kbd-fr
wait_prompt $M keys-$M-fr-prompt
keys $M bracket_left e ret; sleep 6; shot $M keys-$M-fr-deadkey
type_pw $M $KEYS_main
unlocked $M 90 && kv "keys $M fr dead key '^'+'e' arrived as: $(got)"
vmquit $M
