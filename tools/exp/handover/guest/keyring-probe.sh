#!/bin/bash
# W0.3: read the typed password from root's user keyring the way HO §4.3 P2
# says (as a root unit with KeyringMode=shared), and test each NUL-separated
# entry against the LUKS header. One line to /run/hx/keyring.log + journal.
mkdir -p /run/hx
up=$(cut -d' ' -f1 /proc/uptime)
DEV=$(blkid -t TYPE=crypto_LUKS -o device | head -n1)
jfin=$(journalctl -b -o short-monotonic --no-pager 2>/dev/null | grep -m1 -E 'Finished systemd-cryptsetup@' | sed -E 's/^\[ *([0-9.]+)\].*/\1/')
id=$(python3 /usr/local/lib/hx/keyring.py search 2>/dev/null) || id=
n=0 ok=none exp=
if [ -n "$id" ]; then
    exp=$(awk -v id="$(printf '%08x' "$id")" '$1==id{print $3}' /proc/keys)
    i=0
    while IFS= read -r -d '' entry; do
        i=$((i+1))
        if printf '%s' "$entry" | cryptsetup open --test-passphrase --key-file - "$DEV" 2>/dev/null; then ok="${ok#none}entry$i,"; fi
    done < <(python3 /usr/local/lib/hx/keyring.py read; printf '\0')
    n=$i
fi
echo "keyring-probe uptime=$up unlocked_at=${jfin:-?} key=${id:-none} entries=$n opens=$ok expires_in=${exp:-?} dev=$DEV" | tee -a /run/hx/keyring.log
