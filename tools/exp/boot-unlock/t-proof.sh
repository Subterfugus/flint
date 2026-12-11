#!/bin/bash
# Q4 / PW-PR1, HO-5, HO-6: the proof-before-irreversible flow.
# Default entry = flint-setup (factory key). Slot 1 = the "new password" (argon2id).
#  1. failure: one-shot flint-proof, 3 wrong -> back in setup through the factory
#     key; nothing lost, both keys still work; the helper can tell it failed.
#  2. success: flint-proof, right password -> booted system knows it was proved
#     (cmdline + keyring), then P4: kill the factory slot with the keyring password.
#  3. HO-6: the setup entry's factory key no longer matches -> prompt appears and
#     the password works.
#  4. luksKillSlot with a WRONG remaining passphrase on stdin (does it check?).
. "$(dirname "$0")/env.sh"; . "$EXP/lib.sh"
M=${1:-uefi}
state() { grun $M 'DEV=$(blkid -t TYPE=crypto_LUKS -o device); echo "slots: $(cryptsetup luksDump $DEV | grep -E "^  [0-9]+: luks2" | tr -d " " | tr "\n" " ")"; echo "canary: $(cat /home/flint/canary.txt 2>/dev/null)"; printf flintstone | cryptsetup open --test-passphrase --key-slot 1 --key-file - $DEV && echo "new password opens slot 1"; cryptsetup open --test-passphrase --key-file /etc/flint/factory.key $DEV 2>/dev/null && echo "factory key still opens" || echo "factory key does NOT open"; echo "cmdline: $(grep -oE "(flint\.[a-z]+|rd\.luks\.key)=[^ ]*" /proc/cmdline | tr "\n" " ")"'; }
vm_start $M
grun $M 'echo "canary-$(date +%s%N)" > /home/flint/canary.txt; sync'
kv "proof $M 0 before: $(state | tr '\n' ';')"
# 1. failure
reboot_to $M flint-proof
wait_prompt $M proof-$M-1-prompt
for i in 1 2 3; do wrong $M; sleep 6; done
shot $M proof-$M-1-after-3-wrong
if unlocked $M 240; then
    kv "proof $M 1 after 3 wrong at flint-proof: $(state | tr '\n' ';')"
    kv "proof $M 1 decision: $(grun $M 'systemd-run --wait --pipe -q -p KeyringMode=shared /usr/lib/flint/exp-proof-check 1' | tr '\n' ' ')"
else kv "proof $M 1: did not come back"; shot $M proof-$M-1-stuck; exit 1; fi
# 2. success
reboot_to $M flint-proof
wait_prompt $M proof-$M-2-prompt
type_pw $M $KEYS_main
unlocked $M 120 || { kv "proof $M 2: right password did not unlock"; shot $M proof-$M-2-fail; exit 1; }
kv "proof $M 2 decision: $(grun $M 'systemd-run --wait --pipe -q -p KeyringMode=shared /usr/lib/flint/exp-proof-check 1' | tr '\n' ' ')"
kv "proof $M 2 P4 kill factory slot 0 with the keyring password: $(grun $M 'DEV=$(blkid -t TYPE=crypto_LUKS -o device); systemd-run --wait --pipe -q -p KeyringMode=shared sh -c "keyctl pipe %user:cryptsetup | tr \"\\0\" \"\\n\" | tail -n1 | tr -d \"\\n\" | cryptsetup luksKillSlot --key-file - $DEV 0" && echo killed || echo "kill failed rc=$?"' | tr '\n' ' ')"
kv "proof $M 2 after P4: $(state | tr '\n' ';')"
# 4. does luksKillSlot check the remaining passphrase when it comes on stdin?
kv "proof $M 4 luksKillSlot slot 8 with WRONG passphrase on stdin: $(grun $M 'DEV=$(blkid -t TYPE=crypto_LUKS -o device); printf definitely-wrong | cryptsetup luksKillSlot --key-file - $DEV 8 2>&1; echo "rc=$?"; cryptsetup luksDump $DEV | grep -c "^  8: luks2" | sed "s/^/slot 8 still there: /"' | tr '\n' ' ')"
kv "proof $M 4b same with the key file on a pipe fd (design's /proc/self/fd/3): $(grun $M 'DEV=$(blkid -t TYPE=crypto_LUKS -o device); cryptsetup luksKillSlot --key-file /proc/self/fd/3 $DEV 7 3< <(printf definitely-wrong) 2>&1; echo "rc=$?"; cryptsetup luksDump $DEV | grep -c "^  7: luks2" | sed "s/^/slot 7 still there: /"' | tr '\n' ' ')"
# 3. HO-6: default entry still flint-setup with the (now useless) factory key
grun $M "(sleep 1; systemctl reboot) >/dev/null 2>&1 &"; agent_gone $M
wait_prompt $M proof-$M-3-setup-entry-after-P4
type_pw $M $KEYS_main
if unlocked $M 120; then kv "proof $M 3 (HO-6) setup entry after P4: fell back to the prompt, password unlocked: $(state | tr '\n' ';')"
else kv "proof $M 3 (HO-6): did not unlock"; shot $M proof-$M-3-fail; fi
grun $M 'journalctl -b -o short-monotonic --no-pager | grep -E "systemd-cryptsetup\[|key file|keyfile|Failed to activate" | head -8'
vmquit $M
