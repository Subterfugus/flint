#!/bin/bash
# W0.3 item 5 (HO-8) and 6 (HO-13): HO §4.5 phase G exactly as written, on the
# running system. Safe to re-run (the design says every step is idempotent).
# Usage: grow.sh [design|stride|none]   (which capacity check runs in G2)
# Log: /run/hx/grow.log (one line per step; the host watches it).
PROBE=${1:-design}
L=/run/hx/grow.log; mkdir -p /run/hx /var/lib/hx
say() { echo "$(cut -d' ' -f1 /proc/uptime) $*" | tee -a $L; }
SRC=$(findmnt -no SOURCE / | sed 's/\[.*//'); MAP=$(basename "$SRC")
P4=$(cryptsetup status "$MAP" | awk '/device:/{print $2}')
DISK=/dev/$(lsblk -ndo PKNAME "$P4")
pw=$(cat /usr/local/lib/hx/pw)
# G1
tran=$(lsblk -ndo TRAN "$DISK")
mm() { lsblk -ndo MAJ:MIN "$1" | tr -d ' '; }
[ "$tran" = usb ] || [ "$tran" = mmc ] || { say "G1 FAIL transport=$tran"; exit 1; }
[ "$(mm "$(findmnt -no SOURCE /boot)")" = "$(mm "${DISK}3")" ] && [ "$(mm "$(findmnt -no SOURCE /boot/efi)")" = "$(mm "${DISK}2")" ] \
    && [ "$P4" = "${DISK}4" ] || { say "G1 FAIL layout"; exit 1; }
say "G1 ok disk=$DISK p4=$P4 map=$MAP"
command -v sgdisk >/dev/null || { say "FATAL sgdisk not installed (HO §8.4: gdisk)"; exit 3; }
# G2
if [ "$PROBE" != none ]; then
    r=$(python3 /usr/local/lib/hx/capacity-probe.py "$PROBE" "$DISK")
    say "G2 $PROBE: $r"
    case $r in verdict=counterfeit*) echo counterfeit > /var/lib/hx/tail_state; say "G2 counterfeit: not growing"; exit 0 ;; esac
    case $r in *tail=blank*) echo blank > /var/lib/hx/tail_state ;; *) echo dirty > /var/lib/hx/tail_state ;; esac
fi
# G3
G=/var/lib/hx/grow-guids
[ -s $G ] || { for k in disk p1 p2 p3 p4; do echo "$k=$(cat /proc/sys/kernel/random/uuid)"; done > $G.tmp; sync; mv $G.tmp $G; sync; }
. $G
say "G3 guids recorded"
# G4
START=$(sgdisk -i 4 "$DISK" | awk '/First sector/{print $3}')
say "G4a move-second-header start"
out=$(sgdisk --move-second-header "$DISK" 2>&1); rc=$?
say "G4a rc=$rc $(echo "$out" | tr '\n' ' ' | cut -c1-200)"
say "G4b rewrite start"
out=$(sgdisk --align-end --delete=4 --new=4:"$START":0 --typecode=4:8309 \
       --change-name=4:"Flint root" --disk-guid="$disk" --partition-guid=1:"$p1" \
       --partition-guid=2:"$p2" --partition-guid=3:"$p3" --partition-guid=4:"$p4" "$DISK" 2>&1); rc=$?
say "G4b rc=$rc $(echo "$out" | tr '\n' ' ' | cut -c1-300)"
out=$(partx --update --nr 4 "$DISK" 2>&1); rc=$?
say "G4c partx rc=$rc $out"
udevadm trigger --action=change --settle "$DISK"; say "G4d udev rc=$?"
want=$(( $(sgdisk -i 4 "$DISK" | awk '/Last sector/{print $3}') - START + 1 ))
have=$(( $(blockdev --getsize64 "$P4") / 512 ))
say "G4 check: sgdisk p4 sectors=$want kernel p4 sectors=$have $( [ "$want" = "$have" ] && echo MATCH || echo MISMATCH) aligned4k=$(( want % 8 == 0 ))"
# G5
cp /etc/fstab /etc/fstab.hxold 2>/dev/null
awk -v p2="$p2" -v p3="$p3" '
  $2=="/boot"     { $1="PARTUUID=" p3; if ($4 !~ /nofail/) $4=$4",nofail" }
  $2=="/boot/efi" { $1="PARTUUID=" p2; if ($4 !~ /nofail/) $4=$4",nofail" }
  { print }' /etc/fstab > /etc/fstab.tmp && sync && mv /etc/fstab.tmp /etc/fstab && sync
say "G5 fstab: $(grep -E '/boot' /etc/fstab | tr '\n' ' ' | tr -s ' ')"
# G6
out=$(printf '%s' "$pw" | cryptsetup resize --key-file - "$MAP" 2>&1); rc=$?
say "G6 cryptsetup resize rc=$rc $out mapper=$(blockdev --getsize64 "$SRC")"
# G7
B=$(btrfs filesystem show --raw / | awk '/devid/{print $4}')
if [ "$(cat /var/lib/hx/tail_state 2>/dev/null)" != counterfeit ]; then
    r=$(python3 /usr/local/lib/hx/capacity-probe.py sentinel "$SRC" "$B")
    say "G7 sentinel: $r"
    case $r in verdict=counterfeit*) echo counterfeit > /var/lib/hx/tail_state; say "G7 counterfeit: not growing btrfs"; exit 0 ;; esac
    out=$(btrfs filesystem resize max / 2>&1); rc=$?
    say "G7 btrfs resize rc=$rc $out"
fi
say "DONE btrfs=$(btrfs filesystem show --raw / | awk '/devid/{print $4}') p4=$(blockdev --getsize64 "$P4") disk=$(blockdev --getsize64 "$DISK") verify: $(sgdisk -v "$DISK" 2>&1 | tr '\n' ' ' | tr -s ' ' | cut -c1-200)"
