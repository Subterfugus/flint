#!/bin/bash
# W0.8: the online half on the live, mounted root, as phase S would run it.
mkdir -p /run/hx; cd /run/hx
DEV=$(blkid -t TYPE=crypto_LUKS -o device | head -n1)
t0=$(date +%s.%N)
cryptsetup reencrypt --resume-only --key-file /usr/local/lib/hx/pw --progress-json --progress-frequency 1 "$DEV" >> /run/hx/reenc.log 2>&1
rc=$?
echo "DONE rc=$rc secs=$(awk "BEGIN{printf \"%.1f\", $(date +%s.%N) - $t0}")" >> /run/hx/reenc.log
