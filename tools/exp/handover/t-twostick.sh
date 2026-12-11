#!/bin/bash
# W0.3 item 7 (HO-17): two sticks made from the same image attached at start-up.
# Both carry the same LUKS UUID, ext4 /boot UUID, FAT serial and btrfs fsid.
#
# Usage: ./t-twostick.sh prepare         build the sticks (prepare-host: sudo part; prepare-vm: phase G)
#        ./t-twostick.sh uniq SRC DST     per-stick LUKS and /boot ids on a copy (overlay) of SRC
#        ./t-twostick.sh clean            delete all two-stick disks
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
pwof() { case $1 in *2|*2u) echo "$PW2" ;; fresh) echo "" ;; *) echo "$PW" ;; esac; }
case $1 in
prepare|prepare-host)
    # Every stick is a qcow2 overlay (edited through qemu-nbd), not a copy:
    # only secured2's second re-encryption costs a full root's worth of space.
    space "twostick prepare"
    for s in fresh secured secured2; do rm -f "$T/$s.qcow2"; done
    qemu-img create -q -f qcow2 -b "$EXP/base-factory.qcow2" -F qcow2 "$T/fresh.qcow2"
    qemu-img create -q -f qcow2 -b "$EXP/reenc-done.qcow2" -F qcow2 "$T/secured.qcow2"
    qemu-img create -q -f qcow2 -b "$EXP/reenc-done.qcow2" -F qcow2 "$T/secured2.qcow2"
    for s in fresh secured secured2; do
        nb=$(nbd_attach "$T/$s.qcow2")
        sudo unshare -m --propagation private bash -s "$nb" "$s" "$T" "$FACTORY_KEY" "$PW" "$PW2" <<'EOS'
set -e; NB=$1 S=$2 T=$3 FK=$4 PW=$5 PW2=$6
[ -e "${NB}p4" ] || partx -a "$NB"
mkdir -p "$T/m"; mount "${NB}p3" "$T/m"   # tag the kernel command line of every entry
sed -i -E "s#(rd\.luks\.uuid=[^ ]+)#\1 hx.img=$S#" "$T/m/grub/grub.cfg"
[ "$S" = fresh ] && sed -i -E "s#(rd\.luks\.uuid=([^ ]+))#\1 rd.luks.key=\2=/etc/flint/factory.key#" "$T/m/grub/grub.cfg"
echo "$S: $(grep -m1 -o 'rd.luks.uuid.*' "$T/m/grub/grub.cfg" | cut -c1-200)"
umount "$T/m"
[ "$S" = fresh ] && cryptsetup luksKillSlot --key-file "$FK" "${NB}p4" 1
if [ "$S" = secured2 ]; then   # the same stick re-encrypted again (its own volume key), password PW2
    printf '%s' "$PW2" > "$T/pw2"
    printf '%s' "$PW" | cryptsetup luksAddKey --key-file - --new-keyfile "$T/pw2" --new-key-slot 1 --pbkdf pbkdf2 --pbkdf-force-iterations 1000 "${NB}p4"
    printf '%s' "$PW2" | cryptsetup luksKillSlot --key-file - "${NB}p4" 0
    cryptsetup reencrypt --key-file "$T/pw2" --pbkdf pbkdf2 --pbkdf-force-iterations 1000 --resilience none "${NB}p4" >/dev/null
    rm -f "$T/pw2"
fi
cryptsetup luksDump "${NB}p4" | grep -E "^\s+[0-9]+: luks2" | tr -d '\n'; echo
EOS
        nbd_detach "$nb"
    done
    [ "$1" = prepare-host ] && exit 0
    ;&
prepare-vm)
    for s in secured secured2; do   # phase G on each, alone
        g=${s/secured/grown}; rm -f "$T/$g.qcow2"
        qemu-img create -q -f qcow2 -b "$T/$s.qcow2" -F qcow2 "$T/$g.qcow2" 32G
        PW=$(pwof "$s") vm_up "tw$g" "$T/$g.qcow2" >/dev/null && gpush "tw$g" >/dev/null
        grun "tw$g" "printf %s '$(pwof "$s")' > /usr/local/lib/hx/pw"
        result "twostick prepare $g: $(grun "tw$g" 400 'bash /usr/local/lib/hx/grow.sh design 2>&1 | tail -n1 | cut -c1-200; grep -E "boot" /etc/fstab | tr "\n" " "')"
        grun "tw$g" 'sync'; vm_kill "tw$g"
    done
    ;;
uniq)
    # usb-creator-and-distribution.md §7 step 2 on a finished stick: its own LUKS
    # UUID and /boot ext4 UUID, and every reference to them rewritten (p3
    # grub.cfg, the ESP's EFI/BOOT/grub.cfg stub, the root's 20-flint-root.cfg).
    # ESP serial: not referenced once fstab uses PARTUUID (G5), so left alone.
    # BIOS core.img also embeds the /boot UUID: a real implementation must rerun
    # grub-install --target=i386-pc; this UEFI-only test does not.
    # Usage: t-twostick.sh uniq SRC DST   (e.g. grown2 grown2u)
    SRC=$2 DST=$3
    rm -f "$T/$DST.qcow2"; qemu-img create -q -f qcow2 -b "$T/$SRC.qcow2" -F qcow2 "$T/$DST.qcow2"
    nb=$(nbd_attach "$T/$DST.qcow2")
    sudo unshare -m --propagation private bash -s "$nb" "$(pwof "$SRC")" <<'EOS'
set -e; L=$1 PW=$2
[ -e "${L}p4" ] || partx -a "$L"; M=$(mktemp -d)
OL=$(cryptsetup luksUUID "${L}p4"); NL=$(uuidgen)
OB=$(blkid -s UUID -o value "${L}p3"); NB=$(uuidgen)
cryptsetup -q luksUUID --uuid "$NL" "${L}p4"
e2fsck -fy "${L}p3" >/dev/null 2>&1 || true; tune2fs -U "$NB" "${L}p3" >/dev/null
mount "${L}p3" "$M"; sed -i "s/$OL/$NL/g; s/$OB/$NB/g" "$M/grub/grub.cfg"
echo "p3 grub.cfg: luks refs $(grep -c "$NL" "$M/grub/grub.cfg"), boot refs $(grep -c "$NB" "$M/grub/grub.cfg"), old left $(grep -c -e "$OL" -e "$OB" "$M/grub/grub.cfg")"; umount "$M"
mount "${L}p2" "$M"; sed -i "s/$OB/$NB/g" "$M/EFI/BOOT/grub.cfg"; echo "ESP stub: $(head -1 "$M/EFI/BOOT/grub.cfg")"; umount "$M"
printf '%s' "$PW" | cryptsetup open --key-file - "${L}p4" hx-uniq
mount -o subvol=@ /dev/mapper/hx-uniq "$M"
grep -rl -e "$OL" -e "$OB" "$M/etc" 2>/dev/null | while read -r f; do sed -i "s/$OL/$NL/g; s/$OB/$NB/g" "$f"; echo "root: rewrote $f"; done
umount "$M"; cryptsetup close hx-uniq; rmdir "$M"
echo "LUKS $OL -> $NL, /boot $OB -> $NB"
EOS
    nbd_detach "$nb"
    ;;
clean)   # delete every two-stick disk
    rm -f "$T"/*.qcow2 "$T"/*.raw; rmdir "$T/m" 2>/dev/null
    ;;
run)
    N=$2 A=${3%%+*} B=${3#*+}
    space "twostick run $3"
    img() { echo "$T/$1.qcow2"; }
    for first in 1 2; do
        overlay "$(img "$A")" "$T/oA.qcow2"; overlay "$(img "$B")" "$T/oB.qcow2"
        "$HX/hvm.sh" "$N" --stick "$T/oA.qcow2" --stick2 "$T/oB.qcow2" --order "$first"
        if [ "$first" = 1 ]; then F=$A O=$B; else F=$B O=$A; fi
        TAG="twostick $A(HXSTICK1)+$B(HXSTICK2) firmware-first=$F:"
        sleep 25; "$HCTL" "$N" screenshot "$SHOTS/two-$A+$B-first-$F.png" >/dev/null
        how=""
        aw=5; [ -z "$(pwof "$A")$(pwof "$B")" ] && aw=120   # two fresh sticks: nothing to type, wait
        if "$HCTL" "$N" agent $aw; then how="no prompt (key file)"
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
            # Same btrfs fsid on both sticks: unlock and mount the other stick too
            # (what a user does by clicking it in the file manager), write on both, scrub both.
            if [ "${OPEN_OTHER:-1}" = 1 ] && [ -n "$(pwof "$A")" ] && [ -n "$(pwof "$B")" ]; then
                result "$TAG other stick mounted: $(grun "$N" 300 'm=$(findmnt -no SOURCE / | sed "s/\[.*//"); r=$(cryptsetup status $m | awk "/device:/{print \$2}")
                  rd=$(lsblk -ndo PKNAME $r); rs=$(lsblk -ndo SERIAL /dev/$rd)
                  for d in sda sdb; do [ $d != $rd ] && o=/dev/${d}4; done
                  [ "$rs" = HXSTICK1 ] && pw="'"$(pwof "$B")"'" || pw="'"$(pwof "$A")"'"
                  printf %s "$pw" | cryptsetup open --key-file - $o hxother || { echo "other stick $o did not open"; exit; }
                  mkdir -p /mnt/o; dmesg -C
                  if mount -o subvol=@ /dev/mapper/hxother /mnt/o; then
                    echo "mounted $o: $(dmesg | grep -iE "btrfs.*(temp|fsid|devid)" | head -2 | tr "\n" " ")"
                    echo "fsid /: $(btrfs filesystem show / | awk "/uuid/{print \$NF}"), other: $(btrfs filesystem show /mnt/o | awk "/uuid/{print \$NF}")"
                    head -c 64M /dev/urandom > /mnt/o/hx-other.bin; head -c 64M /dev/urandom > /root/hx-this.bin; sync
                    a=$(sha256sum < /mnt/o/hx-other.bin); b=$(sha256sum < /root/hx-this.bin)
                    echo 3 > /proc/sys/vm/drop_caches
                    [ "$a" = "$(sha256sum < /mnt/o/hx-other.bin)" ] && [ "$b" = "$(sha256sum < /root/hx-this.bin)" ] && echo "64 MiB written to each, both read back" || echo "READBACK MISMATCH"
                    echo "scrub /: $(btrfs scrub start -B -R / | grep -E "csum_errors|uncorrectable" | tr -s " " | tr "\n" " ") other: $(btrfs scrub start -B -R /mnt/o | grep -E "csum_errors|uncorrectable" | tr -s " " | tr "\n" " ")"
                    rm -f /mnt/o/hx-other.bin /root/hx-this.bin; umount /mnt/o
                  else echo "mount of the other stick refused: $(dmesg | tail -3 | tr "\n" " ")"; fi
                  cryptsetup close hxother; dmesg | grep -iE "btrfs.*(error|corrupt)" | head -3' | tr '\n' ' ')"
            fi
        else
            "$HCTL" "$N" screenshot "$SHOTS/two-$A+$B-first-$F-stuck.png" >/dev/null
            # Esc switches Plymouth to the text console: the boot messages show where it hangs
            "$HCTL" "$N" qmp human-monitor-command '{"command-line":"sendkey esc"}' >/dev/null 2>&1; sleep 4
            "$HCTL" "$N" screenshot "$SHOTS/two-$A+$B-first-$F-stuck-text.png" >/dev/null
            result "$TAG DID NOT BOOT with either password (screenshots two-$A+$B-first-$F-stuck.png, -stuck-text.png)"
        fi
        vm_kill "$N"
    done
    rm -f "$T/oA.qcow2" "$T/oB.qcow2"
    ;;
esac
