#!/bin/bash
# W0.8: what this start did: the initramfs step, the unlock, the root, the LUKS state. One line.
journalctl -b -o cat -k --no-pager | grep 'flint-ds:' | tr '\n' ';'
journalctl -b -o short-monotonic --no-pager | grep -E 'systemd-cryptsetup\[|flint-ds-init' | grep -viE 'cipher|Deactivated' | tail -n5 | cut -c1-170 | tr '\n' ';'
DEV=$(blkid -t TYPE=crypto_LUKS -o device | head -n1)
echo " root=$(findmnt -no SOURCE,OPTIONS / | cut -c1-60); dm: $(dmsetup table | cut -c1-70 | tr '\n' '|'); luks: $(cryptsetup luksDump --dump-json-metadata "$DEV" | python3 /usr/local/lib/hx/luks-st.py); failed units: $(systemctl --failed --no-legend | awk '{print $2}' | tr '\n' ' ')"
