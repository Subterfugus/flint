#!/bin/bash
# W0.3: what a desktop app feels during re-encryption. Every second: one 4 KiB
# O_DIRECT read at a random place in the file set (uncached) and one 4 KiB
# write + fdatasync on the root fs; every 5th second also an uncached read of a
# whole 1-8 MiB file (what starting a program or opening a document costs).
# Logs "uptime read_ms write_ms bigread_ms(-1 if none) bigread_bytes" to /run/hx/lat.log.
mkdir -p /run/hx
mapfile -t BIG < <(find /srv/hx-fileset -type f -size +1000k)
i=0
while :; do
    f=/srv/hx-fileset/f$(printf %04d $((RANDOM % 500))).bin
    a=$(date +%s%N); dd if=$f of=/dev/null bs=4k count=1 iflag=direct status=none
    b=$(date +%s%N); dd if=/dev/zero of=/var/tmp/hx-lat bs=4k count=1 oflag=dsync status=none
    c=$(date +%s%N); g=-1 sz=0
    if [ $((i % 5)) = 0 ] && [ ${#BIG[@]} -gt 0 ]; then
        h=${BIG[$((RANDOM % ${#BIG[@]}))]}; sz=$(stat -c %s "$h")
        d=$(date +%s%N); dd if="$h" of=/dev/null bs=1M iflag=direct status=none; g=$(( ($(date +%s%N)-d)/1000000 ))
    fi
    echo "$(cut -d' ' -f1 /proc/uptime) $(( (b-a)/1000000 )) $(( (c-b)/1000000 )) $g $sz" >> /run/hx/lat.log
    i=$((i+1)); sleep 1
done
