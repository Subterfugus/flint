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
# any stick that boots with the release command line will do; base.img needs no re-encryption first
overlay "${BASE:-$EXP/reenc-done.qcow2}" "$EXP/slow-$N.qcow2"
t0=$(date +%s)
"$HX/hvm.sh" "$N" --stick "$EXP/slow-$N.qcow2" --speed "$SP" || die boot
"$HCTL" "$N" stalls "$SP" > "$EXP/vm/$N.stalls" 2>&1 & SPID=$!     # the profile's stalls from power-on
trap 'kill $SPID 2>/dev/null' EXIT
"$HCTL" "$N" unlock "$PW" "${UNLOCK_WAIT:-35}" >/dev/null || { result "slowboot $SP: did not unlock"; vm_kill "$N"; exit 1; }
gpush "$N" >/dev/null
result "slowboot $SP: agent after $(( $(date +%s) - t0 ))s; $(grun "$N" 120 'cat /run/hx/keyring.log
  u=$(journalctl -b -o short-monotonic | grep -m1 "Finished systemd-cryptsetup@" | sed -E "s/^\[ *([0-9.]+)\].*/\1/")
  for t in multi-user.target graphical.target; do
    a=$(systemctl show -P ActiveEnterTimestampMonotonic $t); echo "$t at $(awk -v a=$a "BEGIN{printf \"%.1f\", a/1e6}")s"
  done; echo "unlock at ${u}s"; systemd-analyze 2>/dev/null | head -n1; echo "first-session at $(journalctl -b -o short-monotonic | grep -m1 -E "New session|Started Session" | sed -E "s/^\[ *([0-9.]+)\].*/\1/")s"; python3 /usr/local/lib/hx/keyring.py search >/dev/null 2>&1 && echo "agent-read: ok" || echo "agent-read: denied/expired"' | tr '\n' ' ')"
vm_kill "$N"; done_disk "$EXP/slow-$N.qcow2"
