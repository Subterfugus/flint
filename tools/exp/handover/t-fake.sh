#!/bin/bash
# W0.3 item 6 (HO-13): does the design's capacity check catch a fake stick
# before the grow, without destroying data? Boots the re-encrypted test stick
# on a fake device, runs both read-only probes, then the design's whole phase G
# (grow.sh with the chosen probe), restarts and verifies.
# Usage: ./t-fake.sh NAME CASE [design|stride]
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
N=$1 C=$2 PR=${3:-design}
space "fake $N $C $PR"
DEV=$("$HX/mkfake.sh" "$C" | tail -n1)
TAG="fake $C probe=$PR"
vm_up "$N" "$DEV" || die "boot"
gpush "$N" >/dev/null
result "$TAG read-only design: $(grun "$N" 600 'python3 /usr/local/lib/hx/capacity-probe.py design /dev/sda')"
result "$TAG read-only stride: $(grun "$N" 600 'python3 /usr/local/lib/hx/capacity-probe.py stride /dev/sda')"
result "$TAG phase G: $(grun "$N" 900 "bash /usr/local/lib/hx/grow.sh $PR >/dev/null; grep -E '^[0-9.]+ (G2|G4 check|G6|G7|DONE)' /run/hx/grow.log | cut -c1-260 | tr '\n' '|'")"
grun "$N" 'sync' >/dev/null
"$HCTL" "$N" quit >/dev/null 2>&1; vm_gone "$N" 20
if vm_up "$N" "$DEV"; then
    gpush "$N" >/dev/null
    result "$TAG after restart: $(grun "$N" 900 'bash /usr/local/lib/hx/verify.sh; lsblk -bno SIZE /dev/sda4; btrfs filesystem show --raw / | grep devid')"
else
    "$HCTL" "$N" screenshot "$SHOTS/fake-$C-$PR-restart.png" >/dev/null
    result "$TAG after restart: DOES NOT UNLOCK/BOOT (screenshot fake-$C-$PR-restart.png)"
fi
space "fake $N $C done"
vm_kill "$N"
[ "$KEEP" = 1 ] || "$HX/mkfake.sh" remove
