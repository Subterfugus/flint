#!/bin/bash
# W0.3: is the data intact? Checksums of the 1 GiB file set and of /usr,
# btrfs scrub, LUKS state. One summary line.
cd /
echo 3 > /proc/sys/vm/drop_caches
fs=$(sha256sum -c --quiet /usr/local/lib/hx/fileset.sha256 2>&1 | grep -c -v '^$')
us=$(sha256sum -c --quiet /usr/local/lib/hx/usr.sha256 2>&1 | grep -c -v '^$')
sc=$(btrfs scrub start -B -R / 2>&1)
csum=$(echo "$sc" | awk '/csum_errors/{print $2}')
uncor=$(echo "$sc" | awk '/uncorrectable_errors/{print $2}')
corr=$(echo "$sc" | awk '/corrected_errors/{print $2}')
DEV=$(blkid -t TYPE=crypto_LUKS -o device | head -n1)
echo "verify fileset_bad=$fs usr_bad=$us scrub_csum=$csum scrub_corrected=$corr scrub_uncorrectable=$uncor $(python3 /usr/local/lib/hx/luks-summary.py "$DEV")"
