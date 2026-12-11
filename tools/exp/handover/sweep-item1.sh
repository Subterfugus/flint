#!/bin/bash
# W0.3 item 1, job 2: re-verify both fixes end to end on the FIXED stick
# (base-fix.qcow2 from mkfix.sh: the key-less finisher in the initramfs and the
# automatic resume hx-s3.service), the stick as usb-storage at good-usb3.
# Every point: interrupt S2, restart, type the password once, let the stick
# resume by itself, then checksums + btrfs scrub + LUKS state (t-interrupt.sh).
# Two lanes, run side by side (two VMs, two test disks of <= 7.5 GB).
# Usage: ./sweep-item1.sh A|B|R|S
set -uo pipefail
. "$(dirname "$0")/env.sh"
case $1 in
    #   NAME POINT    METHOD  RESILIENCE
    A) set -- "a1 t1 kill" "a2 first#1 kill" "a3 t4 kill" "a4 p30 pull" \
              "a5 hdrA@50 kill" "a6 p99 pull" "a7 end#1 kill journal" ;;
    B) set -- "b1 p1 kill" "b2 hdrB@70 kill" "b3 kslot@85 kill" "b4 end#1 kill" \
              "b5 end#2 kill" "b6 p50 reboot" "b7 p99.9 pull journal" ;;
    # reruns of points whose restart the harness lost (QEMU stalled under host load)
    R) set -- "r2 first#1 kill" "r4 p30 pull" "rb2 hdrB@70 kill" "rb3 kslot@85 kill" "rk kold kill" "rkj kold kill journal" "r6 p50 reboot" ;;
    # the early-cut state (new slot in the JSON, no reencrypt metadata yet): the
    # 3rd/4th header-area writes are the JSON copies that add the new slot
    S) set -- "s3 first#3 kill" "s4 first#4 kill" "sk kold kill" "skj kold#40 kill journal" ;;
    *) sed -n '2,10p' "$0"; exit 1 ;;
esac
for spec in "$@"; do
    set -- $spec
    BASE=base-fix.qcow2 "$HX/t-interrupt.sh" "$1" "$2" "$3" "${4:-checksum}" good-usb3
done
