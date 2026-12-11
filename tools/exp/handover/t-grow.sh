#!/bin/bash
# W0.3 item 5 (HO-8): phase G on a live, re-encrypted stick that is bigger than
# the image, with an interruption at a chosen write, then a restart and a re-run
# of phase G (it must be idempotent), then checks.
# Usage: ./t-grow.sh NAME POINT [SIZE]
#   POINT  none          no interruption
#          gpt0#K        kill at the K-th write to the primary GPT (LBA 0-33)
#          gptend#K      kill at the K-th write to the last 17 KiB of the stick (backup GPT)
#          btrfs#K       kill at the K-th write into partition 4 after G6 (btrfs resize / sentinels)
#          pull-after-G4 QMP device_del right after the partition table step
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
N=$1 PT=$2 SIZE=${3:-32G}
space "grow $N $PT $SIZE"
OV=$EXP/grow-$N.qcow2
rm -f "$OV"; qemu-img create -q -f qcow2 -b "$EXP/reenc-done.qcow2" -F qcow2 "$OV" "$SIZE"
D=$(qemu-img info --output=json "$OV" | python3 -c 'import json,sys; print(json.load(sys.stdin)["virtual-size"])')
P4=$(( 3149824 * 512 ))
TAG="grow $PT $SIZE"
TR=; case $PT in gpt*|btrfs*) TR=--trace ;; esac
vm_up "$N" "$OV" $TR || die boot
gpush "$N" >/dev/null
case $PT in
    gpt0*)   r=0-17408 ;;
    gptend*) r=$((D - 17408))-$D ;;
    btrfs*)  r=$((P4 + 16777216))-$D ;;
esac
case $PT in gpt*) ( timeout 180 "$HCTL" "$N" killwhen "$r#${PT#*#}" > "$EXP/kw-$N" ) & sleep 1 ;; esac
grun "$N" 'rm -f /run/hx/grow.log; systemd-run -q --unit=hx-grow bash /usr/local/lib/hx/grow.sh design'
case $PT in
    none) while ! grun "$N" 'grep -q DONE /run/hx/grow.log'; do sleep 2; done ;;
    pull-after-G4)
        while ! grun "$N" 10 'grep -q "G4 check" /run/hx/grow.log'; do sleep 0.3; done
        "$HCTL" "$N" pull; vm_gone "$N" 30 || vm_kill "$N"
        result "$TAG interrupted: pulled after G4" ;;
    btrfs*) while ! grun "$N" 10 'grep -q "^[0-9.]* G6" /run/hx/grow.log'; do sleep 0.2; done
        result "$TAG interrupted: $(timeout 120 "$HCTL" "$N" killwhen "$r#${PT#*#}")"; vm_gone "$N" 20 ;;
    *) wait; result "$TAG interrupted: $(cat "$EXP/kw-$N")"; vm_gone "$N" 20 ;;
esac
if [ "$PT" != none ]; then
    vm_kill "$N"
    if ! vm_up "$N" "$OV"; then
        "$HCTL" "$N" screenshot "$SHOTS/grow-$PT-noboot.png" >/dev/null
        result "$TAG RESTART FAILED"; vm_kill "$N"; done_disk "$OV"; exit 1
    fi
    gpush "$N" >/dev/null
    result "$TAG after restart: fstab /boot: $(grun "$N" 'findmnt -no SOURCE /boot; findmnt -no SOURCE /boot/efi' | tr '\n' ' ') p4=$(grun "$N" 'blockdev --getsize64 /dev/sda4')"
    grun "$N" 300 'rm -f /run/hx/grow.log; bash /usr/local/lib/hx/grow.sh design >/dev/null'
fi
result "$TAG steps: $(grun "$N" "grep -E ' G4a rc| G4b rc| G4c| G4 check| G6| G7 btrfs| DONE' /run/hx/grow.log | cut -c1-230 | tr '\n' '|'")"
# Reboot once more (clean) to prove the new IDs and sizes boot, then verify.
grun "$N" 'systemctl reboot' >/dev/null 2>&1; sleep 3
"$HCTL" "$N" unlock "$PW" 14 >/dev/null && gpush "$N" >/dev/null
result "$TAG after reboot: $(grun "$N" 'findmnt -no SOURCE /boot /boot/efi | tr "\n" " "; lsblk -bno SIZE /dev/sda4; btrfs filesystem show --raw / | awk "/devid/{print \"btrfs=\"\$4}"; sgdisk -v /dev/sda | grep -E "No problems|Problem|ERROR"' | tr '\n' ' ')"
result "$TAG $(grun "$N" 900 'bash /usr/local/lib/hx/verify.sh')"
space "grow $N done"; vm_kill "$N"; done_disk "$OV" "$EXP/kw-$N"
