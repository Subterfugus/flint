#!/bin/bash
# Q5 / PW-S1, PW-S2, HO-7: the typed password in root's kernel keyring.
. "$(dirname "$0")/env.sh"; . "$EXP/lib.sh"
M=${1:-uefi}
vm_start $M
grun $M 'printf "flint:not-the-startup-password\n" | chpasswd && echo "account password changed behind Flint'\''s back"'
for E in exp-kbd-us exp-txt-us; do
    reboot_to $M $E
    wait_prompt $M keyring-$M-$E-prompt
    wrong $M; sleep 6
    type_pw $M $KEYS_main
    unlocked $M 120 || { kv "keyring $M $E: did not unlock"; exit 1; }
    kv "keyring $M $E: unlocked at $(grun $M 'journalctl -b -o short-monotonic --no-pager | grep "Finished systemd-cryptsetup@" | grep -o "^\[ *[0-9.]*\]"') ; agent now at uptime $(grun $M 'cut -d" " -f1 /proc/uptime')"
    kv "keyring $M $E unlock-sync prototype: $(grun $M 'journalctl -b -o cat --no-pager -u flint-unlock-sync-proto | grep unlock-sync-proto | tr "\n" "|"')"
    kv "keyring $M $E agent (default KeyringMode): $(grun $M 'id=$(keyctl search @u user cryptsetup) && echo "search ok id=$id"; keyctl pipe $id >/dev/null 2>&1 && echo "read OK" || echo "read DENIED"' | tr '\n' ' ')"
    for km in shared inherit private; do
        kv "keyring $M $E KeyringMode=$km: $(grun $M "systemd-run --wait --pipe -q -p KeyringMode=$km sh -c 'keyctl pipe %user:cryptsetup 2>&1 | tr \"\\0\" \"|\"'")"
    done
    kv "keyring $M $E account password now equals 'flintstone': $(grun $M 'H=$(getent shadow flint | cut -d: -f2) perl -e '\''print((crypt("flintstone",$ENV{H}) eq $ENV{H}) ? "yes" : "no")'\''')"
done
# Lifetime of the key after the last unlock. /proc/keys column 4 is the time
# left ("2m", "56s", "expd"); an expired key stays listed until the key GC runs,
# so test whether a reader can still get it.
for i in $(seq 40); do
    l=$(grun $M 'echo "$(cut -d" " -f1 /proc/uptime) left=$(grep " cryptsetup" /proc/keys | awk "{print \$4}") read=$(systemd-run --wait --pipe -q -p KeyringMode=shared sh -c "keyctl pipe %user:cryptsetup >/dev/null 2>&1 && echo ok || echo gone")"')
    case $l in *read=gone*) kv "keyring $M lifetime: unreadable at uptime $l"; break ;; esac
    [ $((i % 3)) = 1 ] && kv "keyring $M lifetime: uptime $l"
    sleep 10
done
grun $M 'journalctl -b -o short-monotonic --no-pager | grep -E "Finished systemd-cryptsetup@|Started flint-test-agent|Finished flint-unlock-sync-proto|Started sddm|Started display-manager" | head'
vmquit $M
