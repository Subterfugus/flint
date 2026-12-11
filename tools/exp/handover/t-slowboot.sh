#!/bin/bash
# Item 8 on a slow stick: is the boot password still in root's keyring when a
# late root service reads it? Boots the re-encrypted stick throttled from power-on,
# then reads the keyring probe (hx-keyring.service, After=local-fs.target) and
# how long after the unlock multi-user.target and graphical.target were reached.
# Usage: ./t-slowboot.sh NAME SPEED
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
N=$1 SP=$2
space "slowboot $N $SP"
overlay "$EXP/reenc-done.qcow2" "$EXP/slow-$N.qcow2"
t0=$(date +%s)
UNLOCK_WAIT=${UNLOCK_WAIT:-35} vm_up "$N" "$EXP/slow-$N.qcow2" --speed "$SP" >/dev/null || { result "slowboot $SP: did not unlock"; vm_kill "$N"; exit 1; }
gpush "$N" >/dev/null
result "slowboot $SP: agent after $(( $(date +%s) - t0 ))s; $(grun "$N" 120 'cat /run/hx/keyring.log
  u=$(journalctl -b -o short-monotonic | grep -m1 "Finished systemd-cryptsetup@" | sed -E "s/^\[ *([0-9.]+)\].*/\1/")
  for t in multi-user.target graphical.target; do
    a=$(systemctl show -P ActiveEnterTimestampMonotonic $t); echo "$t at $(awk -v a=$a "BEGIN{printf \"%.1f\", a/1e6}")s"
  done; echo "unlock at ${u}s"; python3 /usr/local/lib/hx/keyring.py search >/dev/null 2>&1 && echo "agent-read: ok" || echo "agent-read: denied/expired"' | tr '\n' ' ')"
vm_kill "$N"; done_disk "$EXP/slow-$N.qcow2"
