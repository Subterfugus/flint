#!/bin/bash
# Exploration: how long until the prompt; does flint.kbd=de unlock with QWERTZ keys.
. "$(dirname "$0")/env.sh"; . "$EXP/lib.sh"
M=${1:-uefi}
vm_start $M
reboot_to $M exp-kbd-de
sleep 22; shot $M explore-$M-prompt
type_pw $M $KEYS_de
sleep 2; shot $M explore-$M-after-enter
if unlocked $M 90; then kv "explore $M exp-kbd-de: UNLOCKED"; else kv "explore $M exp-kbd-de: NOT unlocked"; shot $M explore-$M-fail; fi
grun $M 'cat /proc/cmdline; journalctl -b -o short-monotonic --no-pager | grep -E "flint-|plymouth-start|Plymouth|systemd-cryptsetup|console-setup|vconsole|ask-password" | head -60'
