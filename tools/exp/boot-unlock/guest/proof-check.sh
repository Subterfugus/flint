#!/bin/bash
# EXPERIMENT prototype of the proof decision (password-and-unlock.md §12.3,
# first-boot-handover.md §4.3 P1/P2). Run as root with KeyringMode=shared:
#   systemd-run --wait --pipe -p KeyringMode=shared /usr/lib/flint/exp-proof-check SLOT
# Prints one of: proved | proved-by-elimination | fallback | armed
slot=${1:-1}
DEV=$(blkid -t TYPE=crypto_LUKS -o device)
cmd=$(cat /proc/cmdline)
case " $cmd " in *" rd.luks.key="*) echo "fallback (rd.luks.key on the command line: the factory key was used)"; exit 0 ;; esac
case " $cmd " in *" flint.proof="*) ;; *) echo "armed (not a proof boot)"; exit 0 ;; esac
id=$(keyctl search @u user cryptsetup 2>/dev/null) || id=
if [ -z "$id" ]; then
    # By elimination: only the factory slot (pbkdf2, untypeable random key) and the user slot exist?
    n=$(cryptsetup luksDump --dump-json-metadata "$DEV" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)["keyslots"]))')
    echo "no cached password; keyslots=$n -> $([ "$n" = 2 ] && echo proved-by-elimination || echo armed)"; exit 0
fi
i=0; found=
# NUL-separated attempts, newest last: test each against the user's slot.
while IFS= read -r -d '' pw || [ -n "$pw" ]; do
    i=$((i+1))
    if printf '%s' "$pw" | cryptsetup open --test-passphrase --key-slot "$slot" --key-file - "$DEV" 2>/dev/null; then found=$i; fi
    pw=
done < <(keyctl pipe "$id")
echo "attempts in keyring: $i; entry opening slot $slot: ${found:-none}"
[ -n "$found" ] && echo proved || echo armed
