#!/bin/bash
# EXPERIMENT prototype of flint-unlock-sync steps 1-3 (password-and-unlock.md §8.2):
# read the start-up password from root's keyring, and if it opens the password
# slot but the account password differs, set the account password (chpasswd).
# Logs only facts, never the password.
set -u
USER_=flint; SLOT=1
DEV=$(blkid -t TYPE=crypto_LUKS -o device)
echo "unlock-sync-proto: started at uptime $(cut -d' ' -f1 /proc/uptime) s"
wallet_key() {   # step 5 (§15) runs whether or not a password was typed
    install -d -m 0755 /var/lib/flint/wallet
    kf=/var/lib/flint/wallet/$USER_.key
    if [ ! -e "$kf" ]; then
        head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' > "$kf.tmp" && chown "$USER_": "$kf.tmp" && chmod 0400 "$kf.tmp" && mv "$kf.tmp" "$kf"
        echo "unlock-sync-proto: wallet key created"
    fi
}
id=$(keyctl search @u user cryptsetup 2>/dev/null) || { echo "unlock-sync-proto: no cryptsetup key in @u (expired or none typed)"; wallet_key; exit 0; }
keyctl rdescribe "$id" | sed 's/^/unlock-sync-proto: key: /'
grep -i ' cryptsetup' /proc/keys | sed 's/^/unlock-sync-proto: \/proc\/keys: /'
last=; n=0
while IFS= read -r -d '' pw || [ -n "$pw" ]; do n=$((n+1)); last=$pw; done < <(keyctl pipe "$id" 2>/dev/null)
echo "unlock-sync-proto: $n attempt(s) in the keyring"
[ -n "$last" ] || { echo "unlock-sync-proto: could not read the key (KeyringMode?)"; wallet_key; exit 0; }
hash=$(getent shadow "$USER_" | cut -d: -f2)
same=$(PW="$last" H="$hash" perl -e 'print((crypt($ENV{PW},$ENV{H}) eq $ENV{H}) ? "yes" : "no")')
echo "unlock-sync-proto: account password equals start-up password: $same"
if [ "$same" = no ]; then
    if printf '%s' "$last" | cryptsetup open --test-passphrase --key-slot $SLOT --key-file - "$DEV" 2>/dev/null; then
        printf '%s:%s\n' "$USER_" "$last" | chpasswd && echo "unlock-sync-proto: account password re-synced"
    else echo "unlock-sync-proto: last attempt does not open slot $SLOT; no change"; fi
fi
last=
wallet_key
