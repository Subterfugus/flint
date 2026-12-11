#!/bin/bash
# W0.8: is the data intact? Checksums of the 1 GiB file set and of /usr (as made
# by mkplain.sh), btrfs scrub, LUKS state. One summary line.
cd /
echo 3 > /proc/sys/vm/drop_caches
fs=$(sha256sum -c --quiet /usr/local/lib/hx/fileset.sha256 2>&1 | grep -c -v '^$')
us=$(sha256sum -c --quiet /usr/local/lib/hx/usr.sha256 2>&1 | grep -c -v '^$')
sc=$(btrfs scrub start -B -R / 2>&1 | awk '/csum_errors|super_errors|corrected_errors|uncorrectable_errors/{printf "%s%s ", $1, $2}')
DEV=$(blkid -t TYPE=crypto_LUKS -o device | head -n1)
echo "verify fileset_bad=$fs usr_bad=$us scrub $sc $(cryptsetup luksDump --dump-json-metadata "$DEV" | python3 /usr/local/lib/hx/luks-st.py)"
