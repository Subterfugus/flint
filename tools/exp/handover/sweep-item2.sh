#!/bin/bash
# W0.3 item 2 (HO-1): S2 on the mounted root of the shipped stick (7.25 GiB
# btrfs, 7440 MiB P4) at the three stick speeds, in checksum and journal mode,
# with the desktop-latency probe running (t-reenc.sh). Two lanes side by side.
# Lane K (last) keeps an unthrottled run as reenc-done.qcow2, the "secured"
# stick items 5, 6, 7 and the slow-boot test start from.
# Usage: ./sweep-item2.sh C|J|K
set -uo pipefail
. "$(dirname "$0")/env.sh"
case $1 in
    C) for sp in good-usb3 cheap-usb3 usb2; do "$HX/t-reenc.sh" "c-$sp" "$sp" checksum; done ;;
    J) for sp in good-usb3 cheap-usb3 usb2; do "$HX/t-reenc.sh" "j-$sp" "$sp" journal; done ;;
    K) "$HX/t-reenc.sh" k none checksum reenc-done ;;
    *) sed -n '2,8p' "$0"; exit 1 ;;
esac
