#!/bin/bash
# W0.3: what a desktop app feels during re-encryption. Every second: one 4 KiB
# O_DIRECT read at a random place in the file set (uncached) and one 4 KiB
# write + fdatasync on the root fs. Logs "uptime read_ms write_ms" to /run/hx/lat.log.
mkdir -p /run/hx
while :; do
    f=/srv/hx-fileset/f$(printf %04d $((RANDOM % 500))).bin
    a=$(date +%s%N); dd if=$f of=/dev/null bs=4k count=1 iflag=direct status=none
    b=$(date +%s%N); dd if=/dev/zero of=/var/tmp/hx-lat bs=4k count=1 oflag=dsync status=none
    c=$(date +%s%N)
    echo "$(cut -d' ' -f1 /proc/uptime) $(( (b-a)/1000000 )) $(( (c-b)/1000000 ))" >> /run/hx/lat.log
    sleep 1
done
