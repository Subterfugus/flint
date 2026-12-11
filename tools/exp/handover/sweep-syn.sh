#!/bin/bash
# W0.3 item 1/HO-3 on the small synthetic stick (t-syn.sh): does a TORN write
# during S2 damage data, in checksum and in journal mode?
#   ./sweep-syn.sh count            whole runs, counts header-area and data-area writes
#   ./sweep-syn.sh cut RESIL [tear|notear] POINT...   e.g. cut checksum tear data#300 hdr#5
set -uo pipefail
. "$(dirname "$0")/env.sh"
case $1 in
    count) "$HX/t-syn.sh" cut s-cc checksum none; "$HX/t-syn.sh" cut s-cj journal none ;;
    cut) R=$2 T=$3; shift 3; i=0
         for pt in "$@"; do i=$((i+1)); "$HX/t-syn.sh" cut "s-${R:0:1}${T:0:1}$i" "$R" "$pt" "$T"; done ;;
    *) sed -n '2,6p' "$0"; exit 1 ;;
esac
