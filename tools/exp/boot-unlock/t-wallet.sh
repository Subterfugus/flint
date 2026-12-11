#!/bin/bash
# PW-W1 (part): with the §15 change, the wallet is created and opened at login
# from the random key file, with no dialog. Starts from no wallet at all.
. "$(dirname "$0")/env.sh"; . "$EXP/lib.sh"
M=${1:-uefi}
vm_start $M
grun $M 'rm -rf /home/flint/.local/share/kwalletd; ls -la /var/lib/flint/wallet/; sync'
# A normal start with the password (the key file is made by unlock-sync at boot).
reboot_to $M exp-kbd-us
wait_prompt $M wallet-$M-prompt
type_pw $M $KEYS_main
unlocked $M 150 || { kv "wallet $M: no agent"; exit 1; }
sleep 45; shot $M wallet-$M-desktop
q='sudo -u flint DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus busctl --user call org.kde.kwalletd6 /modules/kwalletd6 org.kde.KWallet'
kv "wallet $M: isOpen kdewallet -> $(grun $M "$q isOpen s kdewallet 2>&1"); files: $(grun $M 'ls -A /home/flint/.local/share/kwalletd/ | tr "\n" " "')"
kv "wallet $M: kwallet-unlock log: $(grun $M 'journalctl -b -o cat --no-pager | grep -i "kwallet" | grep -vi "debug" | tail -5 | tr "\n" "|"')"
vmquit $M
