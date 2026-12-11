#!/bin/bash
# W0.8 items 2-3 on a SMALL synthetic stick (1.5 GiB): the proposal's datashift
# encryption (HO §13), cut at an exact write, optionally with that write torn,
# then recovered the way the next start would, and compared bit for bit with
# the pristine plain stick.
#
# The stick: GPT, partition 1 (P1, 1533 MiB) = PLAIN btrfs made 32 MiB smaller
# than the partition (-L flint), ~600 MiB of random files + 3000 small ones.
# The VM runs the dev image with this stick attached as a second usb-storage
# device. In the guest, exactly the two steps of the proposal:
#   1. offline (as the initramfs would): cryptsetup reencrypt $DS_ARGS --init-only
#      $FLINT_PBKDF_ARGS --key-file PW P1 hxsyn   (header written, device opened)
#   2. mount /dev/mapper/hxsyn (read-only, so the logical device must stay
#      bit-identical to the pristine one), then ONLINE
#      cryptsetup reencrypt --resume-only --key-file PW P1
# Usage: ./t-ds.sh prepare
#        ./t-ds.sh cut NAME POINT [tear] [SPEED]
#   POINT  none      no cut: write map of a whole run (which ranges, in order)
#          at:LO..HI#K power cut (QMP quit) at the K-th write touching P1+LO..P1+HI
#                      (bytes; LO/HI may use the names S = P1 size, M = MiB, e.g. at:S-16M..S#3)
#          after     power cut right after the command returned
#   tear   after the cut, the first 4 KiB block of the cut write keeps its first
#          2 KiB and gets 2 KiB of random bytes (a non-atomic sector write).
# Recovery (host, same cryptsetup 2.7.5): what blkid sees; password test;
# `cryptsetup open` (runs cryptsetup's own recovery) + close; offline
# `reencrypt --resume-only` if still in progress; then the whole logical device
# compared with the pristine plain P1 (cmp), file checksums, read-only scrub.
# If the cut left a plain btrfs (no LUKS header yet): checks it and redoes
# both steps on the host, as the next start would.
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
D=$EXP/syn; mkdir -p "$D"
P1=$((2048 * 512)); S=$((3139584 * 512)); M=$((1 << 20))
LOGSZ=$((S - 32 * M))   # the plain filesystem's size = the encrypted device's size
case $1 in
prepare)
    space syn-prepare
    sudo bash -s "$D" "$LOGSZ" <<'EOS'
set -e; D=$1 FS=$2
rm -f "$D/syn.raw"; truncate -s 1536M "$D/syn.raw"
sgdisk -n1:2048:3141631 -t1:8300 "$D/syn.raw" >/dev/null
L=$(losetup -f --show -P "$D/syn.raw")
trap 'umount "$D/m" 2>/dev/null; udevadm settle; losetup -d $L || { sleep 2; losetup -d $L; }; true' EXIT
mkfs.btrfs -q -f -L flint -b "$FS" "${L}p1"
mkdir -p "$D/m"; mount -o compress=zstd:1 "${L}p1" "$D/m"
python3 - "$D/m/fs" <<'PY'
import os, sys, random
d = sys.argv[1]; os.makedirs(d + "/small", exist_ok=True)
rnd = random.Random(99); total = 0; i = 0
while total < 600 << 20:
    n = rnd.choice([4096, 65536, 300000, 1 << 20, 3 << 20, 8 << 20])
    open(f"{d}/f{i:04d}.bin", "wb").write(os.urandom(n)); total += n; i += 1
for k in range(3000):
    open(f"{d}/small/s{k:04d}.txt", "w").write(f"small file {k} " * rnd.randint(1, 60))
PY
( cd "$D/m" && find fs -type f -print0 | sort -z | xargs -0 sha256sum ) > "$D/fileset.sha256"
btrfs filesystem df "$D/m" | tr '\n' ' '; echo
umount "$D/m"
btrfs inspect-internal dump-super "${L}p1" | grep -E '^(total_bytes|dev_item.total_bytes)'
exit 0
EOS
    [ $? = 0 ] || die "prepare failed"
    sudo chown -R "$(id -u):$(id -g)" "$D"
    sha256sum < <(head -c "$((P1 + LOGSZ))" "$D/syn.raw" | tail -c "$LOGSZ") | cut -c1-64 > "$D/plain.sha256"
    result "syn prepare: P1 $((S / M)) MiB, plain btrfs $((LOGSZ / M)) MiB, $(wc -l < "$D/fileset.sha256") files, logical sha256 $(cut -c1-16 "$D/plain.sha256")"
    exit 0 ;;
cut) N=$2 PT=$3 TEAR=${4:-} SP=${5:-good-usb3} ;;
*) sed -n '2,32p' "$0"; exit 1 ;;
esac
[ "$TEAR" = notear ] && TEAR=
printf %s "$PW" > "$D/pw"; chmod 600 "$D/pw"
space "ds $N $PT"
TAG="ds $PT${TEAR:+ +tear} $SP"
OV=$D/cut-$N.qcow2; SYS=$D/sys-$N.qcow2
overlay "$D/syn.raw" "$OV"; overlay "$DEVIMG" "$SYS"
"$HX/hvm.sh" "$N" --stick "$SYS" --stick2 "$OV" --speed2 "$SP" --trace >/dev/null 2>&1 || die "start"
"$HCTL" "$N" agent 240 || { vm_kill "$N"; rm -f "$OV" "$SYS"; die "no agent"; }
G=$(grun "$N" 'lsblk -ndo NAME,SERIAL | awk '"'"'$2=="HXSTICK2"{print "/dev/"$1}'"'")
[ -n "$G" ] || die "second stick not found in the guest"
grun "$N" "dd if=/dev/urandom of=$G bs=4096 seek=128 count=1 oflag=direct status=none" >/dev/null
export HX_BLK; HX_BLK=$("$HCTL" "$N" learnblk 524288 30) || die "learnblk"
TL=$EXP/vm/$N.trace
ev() { local e=${1//S/$S}; e=${e//M/*$M}; echo $((e)); }
RANGE=
case $PT in
    at:*) r=${PT#at:}; r=${r%%#*}; lo=${r%%..*}; hi=${r#*..}
          RANGE=$((P1 + $(ev "$lo")))-$((P1 + $(ev "$hi")))"#${PT##*#}" ;;
esac
KW=
[ -n "$RANGE" ] && { ( timeout 900 "$HCTL" "$N" killwhen "$RANGE" > "$D/kw-$N" ) & KW=$!; sleep 1; }
: > "$D/trace-mark-$N"
grun "$N" "mkdir -p /run/hx /mnt/hxsyn; printf %s '$PW' > /run/hx/pw; cat > /run/hx/ds-run.sh <<'EOR'
cd /run/hx
t0=\$SECONDS
cryptsetup reencrypt $DS_ARGS --init-only --batch-mode $FLINT_PBKDF_ARGS --key-file /run/hx/pw ${G}1 hxsyn > /run/hx/init.log 2>&1
echo INIT rc=\$? secs=\$((SECONDS - t0)) >> /run/hx/syn.log
mount -o ro /dev/mapper/hxsyn /mnt/hxsyn && echo MOUNTED >> /run/hx/syn.log
cryptsetup reencrypt --resume-only --key-file /run/hx/pw --progress-json --progress-frequency 1 ${G}1 >> /run/hx/syn.log 2>&1
echo DONE rc=\$? secs=\$((SECONDS - t0)) >> /run/hx/syn.log
EOR
systemd-run -q --unit=hx-ds bash /run/hx/ds-run.sh" >/dev/null
isdone() { grun "$N" 10 'grep -q DONE /run/hx/syn.log' >/dev/null 2>&1; }
case $PT in
    none)
        while ! isdone; do sleep 1; done
        # the write map: consecutive writes on the stick grouped by region
        map=$(awk -v blk="$HX_BLK" -v p1="$P1" -v S="$S" -v M="$M" '
            { for (i = 1; i <= NF; i++) { if ($i == "blk") b = $(i+1); if ($i == "offset") o = $(i+1); if ($i == "bytes") n = $(i+1) } }
            b != blk { next }
            { r = o - p1
              if (r < 0) c = "gpt"; else if (r < 16384) c = "hdr1"; else if (r < 32768) c = "hdr2";
              else if (r < 16*M) c = "keyslots"; else if (r < 32*M) c = "last-hz[16M,32M)";
              else if (r < S - 32*M) c = "data"; else if (r < S - 16*M) c = "first-hz[S-32M,S-16M)"; else c = "moved[S-16M,S)"
              if (c != prev) { if (prev != "") printf "%s x%d (%d KiB); ", prev, cnt, kb; prev = c; cnt = 0; kb = 0 }
              cnt++; kb += n / 1024 }
            END { printf "%s x%d (%d KiB)", prev, cnt, kb }' "$TL")
        echo "$map" > "$D/writemap.txt"
        result "$TAG whole run: $(grun "$N" 'grep -E "INIT|DONE" /run/hx/syn.log; tac /run/hx/syn.log | grep -m1 time_ms | cut -c1-160; head -c 300 /run/hx/init.log' | tr '\n' ' ')"
        result "$TAG write map: $(echo "$map" | cut -c1-3000)"
        what="(no cut)" ;;
    after)
        while ! isdone; do sleep 0.3; done
        "$HCTL" "$N" quit >/dev/null 2>&1; what="quit right after the command returned" ;;
    *)  wait "$KW"; what=$(cat "$D/kw-$N") ;;
esac
glog=$(grun "$N" 5 'grep -E "INIT|MOUNTED|DONE" /run/hx/syn.log | tr "\n" " "' 2>/dev/null)
vm_gone "$N" 30 || vm_kill "$N"
[ -n "$what" ] || what="(no matching write: the run ended first)"
nb=$(nbd_attach "$OV"); p=${nb}p1
tear=""
if [ -n "$TEAR" ]; then
    off=$(echo "$what" | grep -o 'offset=[0-9]*' | head -1 | cut -d= -f2)
    [ -n "$off" ] && tear=$(sudo python3 - "$nb" "$off" "$P1" <<'PY'
import os, sys
dev, off, p1 = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); blk = off // 4096 * 4096
fd = os.open(dev, os.O_RDWR)
b = os.pread(fd, 4096, blk)
os.pwrite(fd, b[:2048] + os.urandom(2048), blk); os.fsync(fd)
print(f"torn 4 KiB block at P1+{blk - p1}")
PY
)
fi
st() {  # one-line LUKS2 state of $p
    sudo cryptsetup luksDump --dump-json-metadata "$p" 2>/dev/null | python3 "$HX/guest/luks-st.py"; }
t0=$(sudo blkid -p -o value -s TYPE "$p" 2>/dev/null; true)
t0=${t0:-none}
result "$TAG cut: $what; guest: $glog; ${tear:+$tear; }blkid now: $t0; $(st)"
# Host-side recovery one at a time: every copy of the stick carries the same btrfs
# fsid, and the kernel refuses to mount a second device with a fsid already in use
# (the first sweep lost one check that way: "MOUNT FAILED" on an identical device).
exec 9> "$EXP/host.lock"; flock 9
PL=$(sudo losetup -f --show -r -P "$D/syn.raw")
MAP=hxds-$N; MT=$D/mnt-$N; mkdir -p "$MT"
check() {  # check DEV: logical device vs pristine, files, scrub (all read-only)
    local dev=$1 c f sc
    c=$(sudo cmp -n "$LOGSZ" "$dev" "${PL}p1" 2>&1 | head -1)
    [ -z "$c" ] && c="identical" || c="DIFFERS: $c"
    sudo btrfs device scan --forget >/dev/null 2>&1
    sudo mount -o ro,device="$dev" "$dev" "$MT" || { echo "logical=$c; MOUNT FAILED"; return; }
    f=$(cd "$MT" && sudo sha256sum -c --quiet "$D/fileset.sha256" 2>&1 | grep -c -v '^$')
    sc=$(sudo btrfs scrub start -B -r -R "$MT" 2>&1 | awk '/csum_errors|uncorrectable_errors|super_errors/{printf "%s=%s ", $1, $2}')
    sudo umount "$MT"
    echo "logical=$c files_bad=$f scrub: $sc"
}
case $t0 in
crypto_LUKS)
    pre=$(sudo cryptsetup open --test-passphrase --key-file "$D/pw" "$p" 2>&1 && echo "password opens" || echo "password REFUSED")
    if sudo cryptsetup open --key-file "$D/pw" "$p" "$MAP" 2>"$D/open-$N.err"; then
        st1=$(st); sudo cryptsetup close "$MAP"
        act=none
        case $st1 in *online-reencrypt*)
            act="resume"; sudo cryptsetup reencrypt --resume-only --batch-mode --key-file "$D/pw" "$p" > "$D/resume-$N.log" 2>&1; act="$act rc=$?" ;; esac
        sudo cryptsetup open --readonly --key-file "$D/pw" "$p" "$MAP" || result "$TAG REOPEN FAILED"
        chk=$(check "/dev/mapper/$MAP"); sudo cryptsetup close "$MAP"
        st2=$(st)
        v=clean
        case $chk in *DIFFERS*|*FAILED*) v=DAMAGE ;; esac
        echo "$chk" | grep -qE 'files_bad=[1-9]|errors=[1-9]' && v=DAMAGE
        case $st2 in *online-reencrypt*|*linear*) v="$v NOT-FINISHED" ;; esac
        result "$TAG recover: $pre; opened (after open: $st1); $act; $chk; final $st2 => $v"
    else
        result "$TAG recover: $pre; PASSWORD DOES NOT OPEN: $(tail -n1 "$D/open-$N.err"); $(st) => LOCKED-OUT"
        sudo dd if="$p" of="$D/hdr-$N.img" bs=1M count=16 status=none
    fi ;;
btrfs)
    chk=$(check "$p")
    # the next start sees a plain root and runs both steps again
    sudo bash -c "cd '$D' && cryptsetup reencrypt $DS_ARGS --batch-mode $FLINT_PBKDF_ARGS --key-file '$D/pw' '$p'" > "$D/redo-$N.log" 2>&1; rc=$?
    sudo cryptsetup open --readonly --key-file "$D/pw" "$p" "$MAP" 2>/dev/null && { chk2=$(check "/dev/mapper/$MAP"); sudo cryptsetup close "$MAP"; }
    v=clean; case "$chk ${chk2:-FAILED}" in *DIFFERS*|*FAILED*) v=DAMAGE ;; esac
    echo "$chk ${chk2:-}" | grep -qE 'files_bad=[1-9]|errors=[1-9]' && v=DAMAGE
    result "$TAG recover: still a plain btrfs: $chk; redo both steps rc=$rc: ${chk2:-could not open}; final $(st) => $v" ;;
*)
    sudo dd if="$p" of="$D/hdr-$N.img" bs=1M count=16 status=none
    result "$TAG recover: NEITHER LUKS NOR btrfs (blkid: $t0; header area kept as hdr-$N.img) => BROKEN" ;;
esac
sudo losetup -d "$PL"; nbd_detach "$nb"
done_disk "$OV" "$SYS" "$TL" "$D/trace-mark-$N" "$D/kw-$N" "$D/open-$N.err"
rmdir "$MT" 2>/dev/null
true
