#!/bin/bash
# W0.3 item 7 (HO-17): two sticks made from the same image attached at start-up.
# Same LUKS UUID, same ext4 /boot UUID, same FAT serial, same btrfs fsid.
#
# Usage: ./t-twostick.sh prepare        build the stick images (host, sudo)
#        ./t-twostick.sh run NAME SCEN   SCEN = secured+fresh | grown+fresh | secured+secured2
#                                        each is run with stick 1 first, then stick 2 first
# Sticks (USB serials HXSTICK1 / HXSTICK2 tell them apart in the guest):
#   secured   the re-encrypted stick, password $PW (state after phase S)
#   grown     the same after phase G (new GPT disk/partition GUIDs, fstab by PARTUUID)
#   fresh     a fresh stick from the same image: factory slot only, and its
#             grub.cfg boots like the design's setup entry (rd.luks.key=U=factory.key)
#   secured2  another secured stick with a different password ($PW2)
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
PW2=Second-st1ck
T=$EXP/two; mkdir -p "$T"
case $1 in
prepare)
    sudo bash -s "$EXP" "$T" "$FACTORY_KEY" "$PW" "$PW2" <<'EOS'
set -e; EXP=$1 T=$2 FK=$3 PW=$4 PW2=$5
cp --sparse=always "$EXP/base-factory.img" "$T/fresh.raw"
L=$(losetup -f --show -P "$T/fresh.raw")
cryptsetup luksKillSlot --key-file "$FK" "${L}p4" 1
U=$(cryptsetup luksUUID "${L}p4")
mkdir -p "$T/m"; mount "${L}p3" "$T/m"
sed -i -E "s#(rd\.luks\.uuid=[^ ]+)#\1 rd.luks.key=$U=/etc/flint/factory.key flint.setup=factory#" "$T/m/grub/grub.cfg"
grep -m1 -o "rd.luks.key=[^ ]*" "$T/m/grub/grub.cfg"; umount "$T/m"
cryptsetup luksDump "${L}p4" | grep -E "^\s+[0-9]+: luks2"
losetup -d "$L"
qemu-img convert -O raw "$EXP/reenc-done.qcow2" "$T/secured2.raw"
L=$(losetup -f --show -P "$T/secured2.raw")
printf '%s' "$PW2" > "$T/pw2"
printf '%s' "$PW" | cryptsetup luksAddKey --key-file - --new-keyfile "$T/pw2" --new-key-slot 1 --pbkdf pbkdf2 --pbkdf-force-iterations 1000 "${L}p4"
printf '%s' "$PW2" | cryptsetup luksKillSlot --key-file - "${L}p4" 0
cryptsetup luksDump "${L}p4" | grep -E "^\s+[0-9]+: luks2"
losetup -d "$L"; rm -f "$T/pw2"
chown -R "$(stat -c %u:%g "$EXP")" "$T"
EOS
    # grown: phase G on the secured stick, alone
    rm -f "$T/grown.qcow2"; qemu-img create -q -f qcow2 -b "$EXP/reenc-done.qcow2" -F qcow2 "$T/grown.qcow2" 32G
    vm_up gp "$T/grown.qcow2" && gpush gp >/dev/null
    result "twostick prepare grown: $(grun gp 300 'bash /usr/local/lib/hx/grow.sh design | tail -n1 | cut -c1-200')"
    grun gp 'sync'; vm_kill gp
    ;;
run)
    N=$2 SC=$3
    s1=${SC%%+*} s2=${SC#*+}
    img() { case $1 in secured) echo "$EXP/reenc-done.qcow2" ;; grown) echo "$T/grown.qcow2" ;; *) echo "$T/$1.raw" ;; esac; }
    for order in 1 2; do
        # throwaway overlays so nothing changes the prepared sticks
        overlay "$(img "$s1")" "$T/o1.qcow2"; overlay "$(img "$s2")" "$T/o2.qcow2"
        "$HX/hvm.sh" "$N" --stick "$T/o1.qcow2" --stick2 "$T/o2.qcow2" --order "$order"
        TAG="twostick $SC firmware-first=stick$order"
        sleep 18; "$HCTL" "$N" screenshot "$SHOTS/two-$SC-first$order-prompt.png" >/dev/null
        # Password of stick 1 ($PW). If the boot took the fresh stick's setup entry, no prompt is needed.
        if "$HCTL" "$N" unlock "$PW" 1 >/dev/null 2>&1 || "$HCTL" "$N" wait-agent 5 >/dev/null 2>&1; then
            gpush "$N" >/dev/null
            result "$TAG BOOTED: $(grun "$N" 'r=$(cryptsetup status $(findmnt -no SOURCE / | sed "s/\[.*//") | awk "/device:/{print \$2}")
              ser() { lsblk -ndo SERIAL /dev/$(lsblk -ndo PKNAME $1); }
              echo "root=$r($(ser $r)) boot=$(findmnt -no SOURCE /boot)($(ser $(findmnt -no SOURCE /boot))) esp=$(findmnt -no SOURCE /boot/efi)($(ser $(findmnt -no SOURCE /boot/efi)))"
              grep -o "rd.luks.key=[^ ]*\|flint.setup=[a-z]*" /proc/cmdline | tr "\n" " "; echo "keyring: $(cat /run/hx/keyring.log 2>/dev/null | grep -o "opens=[^ ]*")"
              echo "by-uuid -> $(readlink -f /dev/disk/by-uuid/$(cryptsetup luksUUID $r))"
              dmesg | grep -iE "btrfs.*(duplicate|temp-fsid|scanned)" | tail -2' | tr '\n' ' ')"
        else
            "$HCTL" "$N" screenshot "$SHOTS/two-$SC-first$order-stuck.png" >/dev/null
            result "$TAG DID NOT BOOT with stick 1's password after 6 tries (screenshot two-$SC-first$order-stuck.png)"
        fi
        vm_kill "$N"
    done
    rm -f "$T/o1.qcow2" "$T/o2.qcow2"
    ;;
esac
