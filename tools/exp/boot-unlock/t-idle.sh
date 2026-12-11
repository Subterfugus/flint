#!/bin/bash
# PW-B2: does the normal prompt (tries=0, rd.shell=0 rd.emergency=reboot) wait
# when nobody types? dracut's initqueue gives up after rd.retry (180 s) and
# then runs the emergency action (here: reboot), unless a password request is
# pending. Leave the prompt alone for IDLE seconds, then type the password.
# Usage: t-idle.sh MODE [IDLE]
. "$(dirname "$0")/env.sh"; . "$EXP/lib.sh"
M=${1:-uefi}; IDLE=${2:-420}
vm_start $M
grun $M 'grep -n "ask-password\|RDRETRY" /usr/lib/dracut/modules.d/99base/dracut-lib.sh /usr/lib/dracut/modules.d/98dracut-systemd/dracut-initqueue.sh 2>/dev/null | head -12'
reboot_to $M exp-kbd-us
wait_prompt $M idle-$M-prompt
t0=$(date +%s)
for s in 120 240 360 $IDLE; do
    sleep $(( s - ($(date +%s) - t0) )) 2>/dev/null; shot $M idle-$M-plus-${s}s
done
type_pw $M $KEYS_us
if unlocked $M 90; then
    f=$(grun $M 'grep -oE "flint\.[a-z]+=[^ ]*|rd\.luks\.key" /proc/cmdline | tr "\n" " "')
    kv "idle $M: prompt left alone ${IDLE}s, then the password unlocked; booted with: $f (flint.kbd=us = still the same boot; rd.luks.key = it had restarted into flint-setup)"
    grun $M 'journalctl -b -o short-monotonic --no-pager | grep -iE "initqueue.*(timeout|Could not)|emergency|Starting.*cryptsetup|Finished systemd-cryptsetup" | head'
else
    shot $M idle-$M-end; kv "idle $M: NOT unlocked after ${IDLE}s idle (see idle-$M-plus-*.png)"
fi
vmquit $M
