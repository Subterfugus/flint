#!/bin/bash
# W0.8 item 2, window A on the REAL image: the stick as a power cut between the
# first and the third header write leaves it (both JSON copies there, the
# password keyslot only begun), started with the stock initramfs: what does the
# user see? Then ds-guard.py restore (host side) and the same start again.
# Usage: ./t-window-a.sh NAME
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
N=$1; OV=$EXP/wa-$N.qcow2; overlay "$EXP/plain.img" "$OV"; printf %s "$PW" > "$EXP/pw"
nb=$(nbd_attach "$OV"); p=${nb}p4
sudo dd if="$p" of="$EXP/head-$N" bs=1M count=16 status=none
(cd /dev/shm && sudo cryptsetup reencrypt $DS_ARGS --init-only --uuid 5f1e7c2a-0d8b-4c39-9a51-3b2f6e4d8c10 --batch-mode $FLINT_PBKDF_ARGS --key-file "$EXP/pw" "$p")
sudo dd if="$EXP/head-$N" of="$p" bs=128K skip=1 seek=1 conv=fsync status=none   # writes 2.. never arrived
sudo blockdev --flushbufs "$p"
result "windowA: guard says $(sudo python3 "$HX/ds-guard.py" state "$p" "$EXP/pw")"
nbd_detach "$nb"
"$HX/hvm.sh" "$N" --stick "$OV" >/dev/null 2>&1
HX_TRIES=2 "$HCTL" "$N" unlock "$PW" 14 && r=UNLOCKED || r="password refused"
"$HCTL" "$N" screenshot "$SHOTS/windowA-stock-start.png" >/dev/null
result "windowA stock start: $r (screenshot windowA-stock-start.png)"; vm_kill "$N"
nb=$(nbd_attach "$OV"); p=${nb}p4
sudo python3 "$HX/ds-guard.py" restore "$p"; sudo blockdev --flushbufs "$p"
result "windowA after restore: $(sudo python3 "$HX/ds-guard.py" state "$p" "$EXP/pw"), first 16 MiB $(sudo cmp -n 16777216 "$p" "$EXP/head-$N" && echo identical)"
nbd_detach "$nb"
vm_up "$N" "$OV" >/dev/null && gpush "$N" >/dev/null && result "windowA next start: $(grun "$N" 60 'bash /usr/local/lib/hx/ds-state.sh' | grep -o 'root=.*'); $(grun "$N" 900 'bash /usr/local/lib/hx/verify.sh')" || result "windowA next start FAILED"
vm_kill "$N"; rm -f "$OV" "$EXP/head-$N" "$EXP/pw"
