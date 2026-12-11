#!/bin/bash
# Q2 / HO-5 in detail: proof entry (tries=3, rd.shell=0 rd.emergency=reboot).
# Waits longer for the prompt, types wrong passwords 8 s apart and screenshots
# each time: the proof hints tell which request is showing (1 = "Type the
# password you just chose", 2-3 = "That didn't work", 4+ = "Not working? Turn
# the computer off"). Then watches for up to WATCH seconds for a restart.
# Usage: t-tries-b.sh MODE [ENTRY] [TAG]
. "$(dirname "$0")/env.sh"; . "$EXP/lib.sh"
M=${1:-uefi}; E=${2:-flint-proof}; TAG=${3:-b2}; WATCH=${WATCH:-300}
vm_start $M
reboot_to $M $E
PROMPT_WAIT=30 wait_prompt $M tries-$M-$TAG-prompt
for i in 1 2 3; do wrong $M; sleep 8; shot $M tries-$M-$TAG-after-wrong-$i; done
t0=$(date +%s)
if unlocked $M $WATCH; then
    kv "tries $M $TAG ($E): system came back by itself $(( $(date +%s) - t0 )) s after the 3rd wrong password; now: $(grun $M 'grep -oE "flint\.[a-z]+=[^ ]*|rd\.luks\.key" /proc/cmdline | tr "\n" " "')"
else
    shot $M tries-$M-$TAG-after-${WATCH}s
    kv "tries $M $TAG ($E): NO restart within $WATCH s after the 3rd wrong password (see tries-$M-$TAG-after-${WATCH}s.png)"
fi
vmquit $M
