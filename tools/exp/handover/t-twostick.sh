#!/bin/bash
# W0.3 item 7 (HO-17): two sticks made from the same image attached at start-up.
# Both carry the same LUKS UUID, ext4 /boot UUID, FAT serial and btrfs fsid.
#
# Usage: ./t-twostick.sh prepare         build the sticks (prepare-host: sudo part; prepare-vm: phase G)
#        ./t-twostick.sh run NAME A+B     boot with sticks A and B attached, A first in
#                                         the firmware order, then B first
# Sticks (each grub.cfg carries hx.img=<stick> so the kernel's origin is visible):
#   secured   re-encrypted, password $PW (after phase S, before G4's new GUIDs)
#   secured2  the same with a different volume key and password $PW2
#   grown     secured after phase G (new disk/partition GUIDs, fstab by PARTUUID)
#   grown2    secured2 after phase G
#   fresh     a fresh stick: factory slot only, boots with rd.luks.key (as shipped)
# The USB serials HXSTICK1 (A) and HXSTICK2 (B) tell the sticks apart in the guest.
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
PW2=Second-st1ck
T=$EXP/two; mkdir -p "$T"
pwof() { case $1 in *2) echo "$PW2" ;; fresh) echo "" ;; *) echo "$PW" ;; esac; }
case $1 in
prepare|prepare-host)
    sudo bash -s "$EXP" "$T" "$FACTORY_KEY" "$PW" "$PW2" <<'EOS'
set -e; EXP=$1 T=$2 FK=$3 PW=$4 PW2=$5
mark() {  # mark(raw, name): tag the kernel command line of every entry on p3
    L=$(losetup -f --show -P "$1"); mkdir -p "$T/m"; mount "${L}p3" "$T/m"
    sed -i -E "s#(rd\.luks\.uuid=[^ ]+)#\1 hx.img=$2#" "$T/m/grub/grub.cfg"
    [ "$2" = fresh ] && sed -i -E "s#(rd\.luks\.uuid=([^ ]+))#\1 rd.luks.key=\2=/etc/flint/factory.key#" "$T/m/grub/grub.cfg"
    echo "$2: $(grep -m1 -o 'rd.luks.uuid.*' "$T/m/grub/grub.cfg" | cut -c1-200)"
    umount "$T/m"
    [ "$2" = fresh ] && cryptsetup luksKillSlot --key-file "$FK" "${L}p4" 1
    cryptsetup luksDump "${L}p4" | grep -E "^\s+[0-9]+: luks2" | tr -d '\n'; echo
    losetup -d "$L"
}
cp --sparse=always "$EXP/base-factory.img" "$T/fresh.raw"; mark "$T/fresh.raw" fresh
qemu-img convert -O raw "$EXP/reenc-done.qcow2" "$T/secured.raw"; mark "$T/secured.raw" secured
# secured2: the same stick re-encrypted again (its own volume key), password PW2
qemu-img convert -O raw "$EXP/reenc-done.qcow2" "$T/secured2.raw"
L=$(losetup -f --show -P "$T/secured2.raw")
printf '%s' "$PW2" > "$T/pw2"
printf '%s' "$PW" | cryptsetup luksAddKey --key-file - --new-keyfile "$T/pw2" --new-key-slot 1 --pbkdf pbkdf2 --pbkdf-force-iterations 1000 "${L}p4"
printf '%s' "$PW2" | cryptsetup luksKillSlot --key-file - "${L}p4" 0
cryptsetup reencrypt --key-file "$T/pw2" --pbkdf pbkdf2 --pbkdf-force-iterations 1000 --resilience none "${L}p4" >/dev/null
rm -f "$T/pw2"; losetup -d "$L"; mark "$T/secured2.raw" secured2
chown -R "$(stat -c %u:%g "$EXP")" "$T"
EOS
    [ "$1" = prepare-host ] && exit 0
    ;&
prepare-vm)
    for s in secured secured2; do   # phase G on each, alone
        g=${s/secured/grown}; rm -f "$T/$g.qcow2"
        qemu-img create -q -f qcow2 -b "$T/$s.raw" -F raw "$T/$g.qcow2" 32G
        PW=$(pwof "$s") vm_up "tw$g" "$T/$g.qcow2" >/dev/null && gpush "tw$g" >/dev/null
        grun "tw$g" "printf %s '$(pwof "$s")' > /usr/local/lib/hx/pw"
        result "twostick prepare $g: $(grun "tw$g" 400 'bash /usr/local/lib/hx/grow.sh design 2>&1 | tail -n1 | cut -c1-200; grep -E "boot" /etc/fstab | tr "\n" " "')"
        grun "tw$g" 'sync'; vm_kill "tw$g"
    done
    ;;
run)
    N=$2 A=${3%%+*} B=${3#*+}
    img() { case $1 in grown*) echo "$T/$1.qcow2" ;; *) echo "$T/$1.raw" ;; esac; }
    for first in 1 2; do
        overlay "$(img "$A")" "$T/oA.qcow2"; overlay "$(img "$B")" "$T/oB.qcow2"
        "$HX/hvm.sh" "$N" --stick "$T/oA.qcow2" --stick2 "$T/oB.qcow2" --order "$first"
        if [ "$first" = 1 ]; then F=$A O=$B; else F=$B O=$A; fi
        TAG="twostick $A(HXSTICK1)+$B(HXSTICK2) firmware-first=$F:"
        sleep 25; "$HCTL" "$N" screenshot "$SHOTS/two-$A+$B-first-$F.png" >/dev/null
        how=""
        if "$HCTL" "$N" agent 5; then how="no prompt (key file)"
        else
            for s in "$F" "$O"; do
                p=$(pwof "$s"); [ -z "$p" ] && continue
                HX_TRIES=2 "$HCTL" "$N" unlock "$p" 3 >/dev/null 2>&1 && { how="unlocked with $s's password"; break; }
            done
        fi
        if [ -n "$how" ]; then
            gpush "$N" >/dev/null
            result "$TAG BOOTED, $how: $(grun "$N" 60 'm=$(findmnt -no SOURCE / | sed "s/\[.*//"); r=$(cryptsetup status $m | awk "/device:/{print \$2}")
              ser() { lsblk -ndo SERIAL /dev/$(lsblk -ndo PKNAME $1); }
              b=$(findmnt -no SOURCE /boot); e=$(findmnt -no SOURCE /boot/efi)
              echo "kernel-from=$(grep -o "hx.img=[a-z0-9]*" /proc/cmdline) root=$r($(ser $r)) boot=$b($(ser $b)) esp=$e($(ser $e))"
              echo "by-uuid/luks->$(readlink -f /dev/disk/by-uuid/$(cryptsetup luksUUID $r)) by-uuid/boot->$(readlink -f /dev/disk/by-uuid/$(blkid -s UUID -o value $b))"
              journalctl -b -o cat | grep -iE "duplicate|already|multiple" | head -3' | tr '\n' ' ')"
        else
            "$HCTL" "$N" screenshot "$SHOTS/two-$A+$B-first-$F-stuck.png" >/dev/null
            result "$TAG DID NOT BOOT with either password (screenshot two-$A+$B-first-$F-stuck.png)"
        fi
        vm_kill "$N"
    done
    rm -f "$T/oA.qcow2" "$T/oB.qcow2"
    ;;
esac
