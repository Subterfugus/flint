#!/bin/bash
# W0.3: hx-s3.service body. Runs s3.sh (fixed S3), then the S4 checks; when
# the stick is secured it removes the arming marker (as setup records
# phase=reencrypted). Log: /run/hx/s3.log, last line "S3-AUTO END ...".
mkdir -p /run/hx
L=/run/hx/s3.log
r=$(cat /var/lib/hx/resil 2>/dev/null || echo checksum)
DEV=$(blkid -t TYPE=crypto_LUKS -o device | head -n1)
echo "$(cut -d' ' -f1 /proc/uptime) s3-auto start resil=$r $(python3 /usr/local/lib/hx/luks-state.py "$DEV")" >> $L
t0=$(date +%s.%N)
bash /usr/local/lib/hx/s3.sh "$r" >> $L 2>&1
st=$(python3 /usr/local/lib/hx/luks-state.py "$DEV")
echo "$(cut -d' ' -f1 /proc/uptime) state after S3: $st" >> $L
case $st in reencrypted*) rm -f /var/lib/hx/s3-armed; sync ;; esac
echo "S3-AUTO END secs=$(awk "BEGIN{printf \"%.1f\", $(date +%s.%N) - $t0}") $st $(grep -o 'pw-from=[a-z]*' /run/hx/reenc.log 2>/dev/null | tail -1)" >> $L
