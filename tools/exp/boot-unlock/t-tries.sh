#!/bin/bash
# Q2 / PW-B1, HO-5, PW-PR1: what wrong passwords do.
#  a) normal entry (tries=0): 10 wrong, then right; hints shown after 2, 4, 6.
#  b) proof entry flint-proof (tries=3, rd.shell=0 rd.emergency=reboot): 3 wrong.
#  c) tries=3 WITHOUT rd.shell=0 rd.emergency=reboot (Debian/systemd default).
. "$(dirname "$0")/env.sh"; . "$EXP/lib.sh"
M=${1:-uefi}; PARTS=${2:-abc}
if [[ $PARTS == *a* ]]; then
vm_start $M
reboot_to $M exp-kbd-us
wait_prompt $M tries-$M-a-prompt
for i in 1 2 3 4 5 6 7 8 9 10; do
    wrong $M; sleep 6
    case $i in 1|2|3|4|6|10) shot $M tries-$M-a-after-wrong-$i ;; esac
done
$VMCTL $M status
type_pw $M $KEYS_main
if unlocked $M 90; then kv "tries $M a (tries=0): UNLOCKED after 10 wrong"; else kv "tries $M a: NOT unlocked"; shot $M tries-$M-a-end; fi
grun $M 'echo "asks: $(journalctl -b -o cat -t flint-exp-probe | grep -c "flint-exp-probe: asked")  failed activations: $(journalctl -b -o cat | grep -c "Failed to activate with specified passphrase")"; journalctl -b -o short-monotonic --no-pager | grep -E "flint-boot-hints|Too many|tries" | head -20'
fi
if [[ $PARTS == *b* ]]; then
vm_start $M
grun $M 'journalctl --list-boots --no-pager | tail -3; grep -i ^Storage /etc/systemd/journald.conf /etc/systemd/journald.conf.d/* 2>/dev/null'
reboot_to $M flint-proof
wait_prompt $M tries-$M-b-prompt
for i in 1 2 3; do wrong $M; sleep 6; shot $M tries-$M-b-after-wrong-$i; done
t0=$(date +%s)
for s in 10 20 30 45 60; do sleep $(( s - ($(date +%s) - t0) )) 2>/dev/null; shot $M tries-$M-b-plus-${s}s; done
if unlocked $M 240; then kv "tries $M b (flint-proof, tries=3, rd.emergency=reboot): system came back $(( $(date +%s) - t0 )) s after the 3rd wrong password"
    grun $M 'echo "cmdline now: $(grep -o "flint\.[a-z]*=[a-z]*" /proc/cmdline | tr "\n" " ")"; grub-editenv /boot/grub/grubenv list; journalctl --list-boots --no-pager | tail -3; journalctl -b -1 -o short-monotonic --no-pager 2>/dev/null | grep -iE "Failed to activate|Too many|cryptsetup@|emergency|reboot|Reached target|dracut-emergency|Failed with result" | tail -25'
else kv "tries $M b: did NOT come back within 240 s"; shot $M tries-$M-b-stuck; fi
fi
if [[ $PARTS == *c* ]]; then
vm_start $M
reboot_to $M exp-t3-default
wait_prompt $M tries-$M-c-prompt
for i in 1 2 3; do wrong $M; sleep 6; shot $M tries-$M-c-after-wrong-$i; done
for s in 30 90 180; do sleep 30; [ $s = 90 ] && sleep 30; [ $s = 180 ] && sleep 60; shot $M tries-$M-c-plus-${s}s; done
unlocked $M 5 && kv "tries $M c: came up?!" || kv "tries $M c (tries=3, no rd.emergency=reboot): see tries-$M-c-plus-180s.png"
keys $M ret; sleep 3; shot $M tries-$M-c-after-enter
vmquit $M
fi
