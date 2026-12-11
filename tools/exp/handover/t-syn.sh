#!/bin/bash
# W0.3 item 1 sweeps on a SMALL synthetic stick (1.5 GiB): cut the design's
# online re-encryption at an exact write, optionally tear that write, then
# recover the way the fixed design does and check the data.
#
# The stick: GPT, partition 1 = LUKS2 made exactly like build.sh (aes-xts-plain64,
# 512-bit key, 4 KiB sectors, factory slot pbkdf2/1000), then the user's slot
# ($FLINT_PBKDF_ARGS, prefer) and the factory slot killed (state
# factory-slot-removed), btrfs (-L flint, compress=zstd:1) with ~600 MiB of
# random files plus 3000 small ones (metadata), SHA-256 manifest on the host.
# The VM runs the dev image (auto-unlock) with this stick attached as a second
# usb-storage device (throttled, default good-usb3); the mapping is open and
# mounted in the guest, so re-encryption is ONLINE, as in S2.
#
# Usage: ./t-syn.sh prepare
#        ./t-syn.sh cut NAME RESIL POINT [tear] [SPEED]
#   POINT  none     no cut: count the header-area writes of a whole run
#          hdr#K    power cut at the K-th write to the LUKS2 header area (P1+0..16M) from the start
#          end#K    power cut at the K-th header-area write after --progress-json reached 100 %
#          data#K   power cut at the K-th write to the data area (P1+16M..) from the start
#          at:LO-HI#K  power cut at the K-th write touching P1+LO..P1+HI (bytes) from the start,
#                   e.g. at:290816-548864#1 = first write into the old password slot's area
#                   (cryptsetup's multi-pass wipe of it after the data pass), at:0-16384#30 =
#                   the 30th primary JSON header write
#          pN       power cut (QMP quit) when progress reaches N %
#   tear   after the cut, tear the cut write: its first 4 KiB block keeps its
#          first 2 KiB and gets 2 KiB of random bytes after it (a sector write
#          that was not atomic). QEMU itself never tears a write.
# Recovery (host, same cryptsetup 2.7.5): the initramfs finisher
# (guest/luks-finish.py finish), `cryptsetup open` with the password (runs
# cryptsetup's own recovery of the hotzone), mount, the fixed S3 (resume /
# kill unbound slots + start again / nothing), then sha256 of the file set,
# btrfs scrub, LUKS state. One result line per step. Disks are deleted at the
# end (KEEP=1 keeps them).
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
D=$EXP/syn; mkdir -p "$D"
P1=$((2048 * 512)); HDR=$((16 << 20))
case $1 in
prepare)
    space syn-prepare
    sudo unshare -m --propagation private bash -s "$D" "$FACTORY_KEY" "$PW" "$FLINT_PBKDF_ARGS" <<'EOS'
set -e; D=$1 FK=$2 PW=$3 PB=$4
rm -f "$D/syn.raw"; truncate -s 1536M "$D/syn.raw"
sgdisk -n1:2048:3141631 -t1:8309 "$D/syn.raw" >/dev/null   # a 4 KiB multiple
L=$(losetup -f --show -P "$D/syn.raw")
trap 'umount "$D/m" 2>/dev/null; cryptsetup close hx-synprep 2>/dev/null; udevadm settle; losetup -d $L; true' EXIT
cryptsetup luksFormat --batch-mode --type luks2 --label flint-root --pbkdf pbkdf2 \
    --pbkdf-force-iterations 1000 --sector-size 4096 --key-file "$FK" "${L}p1"
printf '%s' "$PW" | cryptsetup luksAddKey --key-file "$FK" --new-keyfile - --new-key-slot 1 $PB "${L}p1"
cryptsetup config --priority prefer --key-slot 1 "${L}p1"
printf '%s' "$PW" | cryptsetup luksKillSlot --key-file - "${L}p1" 0
printf '%s' "$PW" | cryptsetup open --allow-discards --key-file - "${L}p1" hx-synprep
mkfs.btrfs -q -f -L flint /dev/mapper/hx-synprep
mkdir -p "$D/m"; mount -o compress=zstd:1 /dev/mapper/hx-synprep "$D/m"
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
umount "$D/m"; cryptsetup close hx-synprep
cryptsetup luksDump --dump-json-metadata "${L}p1" | python3 -c 'import json,sys; print([d["salt"] for d in json.load(sys.stdin)["digests"].values() if "0" in d["segments"]][0])' > "$D/vk_digest"
cryptsetup luksDump "${L}p1" | grep -E "^\s+[0-9]+: luks2|Priority|Memory"
EOS
    [ $? = 0 ] || die "prepare failed"
    sudo chown -R "$(id -u):$(id -g)" "$D"
    result "syn prepare: $(du -h --apparent-size "$D/syn.raw" | cut -f1) apparent, $(du -h "$D/syn.raw" | cut -f1) used, $(wc -l < "$D/fileset.sha256") files"
    exit 0 ;;
cut) N=$2 R=$3 PT=$4 TEAR=${5:-} SP=${6:-good-usb3} ;;
*) sed -n '2,30p' "$0"; exit 1 ;;
esac
[ "$TEAR" = notear ] && TEAR=
space "syn $N $PT"
TAG="syn $R $PT${TEAR:+ +tear} $SP"
OV=$D/cut-$N.qcow2; SYS=$D/sys-$N.qcow2
overlay "$D/syn.raw" "$OV"; overlay "$DEVIMG" "$SYS"
"$HX/hvm.sh" "$N" --stick "$SYS" --stick2 "$OV" --speed2 "$SP" --trace >/dev/null 2>&1 || die "start"
"$HCTL" "$N" agent 240 || { vm_kill "$N"; rm -f "$OV" "$SYS"; die "no agent"; }
G=$(grun "$N" 'lsblk -ndo NAME,SERIAL | awk '"'"'$2=="HXSTICK2"{print "/dev/"$1}'"'")
[ -n "$G" ] || die "second stick not found in the guest"
# learn which QEMU BlockBackend is the synthetic stick: a 4 KiB write into its GPT gap
grun "$N" "dd if=/dev/urandom of=$G bs=4096 seek=128 count=1 oflag=direct status=none" >/dev/null
export HX_BLK; HX_BLK=$("$HCTL" "$N" learnblk 524288 30) || die "learnblk"
grun "$N" "mkdir -p /run/hx /mnt/hxsyn; printf %s '$PW' | cryptsetup open --allow-discards --key-file - ${G}1 hxsyn && mount -o compress=zstd:1 /dev/mapper/hxsyn /mnt/hxsyn && echo opened" >/dev/null
case $PT in
    hdr*)  RANGE=$P1-$((P1 + HDR))"#${PT#*#}" ;;
    end*)  RANGE=$P1-$((P1 + HDR))"#${PT#*#}" ;;
    data*) RANGE=$((P1 + HDR))-$((1536 << 20))"#${PT#*#}" ;;
    at:*) r=${PT#at:}; r=${r%%#*}; RANGE=$((P1 + ${r%-*}))-$((P1 + ${r#*-}))"#${PT#*#}" ;;
    *) RANGE= ;;
esac
KW=
case $PT in hdr*|data*|at:*) ( timeout 600 "$HCTL" "$N" killwhen "$RANGE" > "$D/kw-$N" ) & KW=$!; sleep 1 ;; esac
: > "$D/trace-mark-$N"
# (a script file: systemd-run would expand % specifiers and $ in its arguments)
grun "$N" "cat > /run/hx/syn-run.sh <<'EOR'
printf %s '$PW' | cryptsetup reencrypt --key-file - --resilience $R --use-random --progress-json --progress-frequency 1 $FLINT_PBKDF_ARGS ${G}1 > /run/hx/syn.log 2>&1
echo DONE rc=\$? >> /run/hx/syn.log
EOR
systemd-run -q --unit=hx-syn bash /run/hx/syn-run.sh" >/dev/null
pct() { grun "$N" 10 'tac /run/hx/syn.log 2>/dev/null | grep -m1 device_bytes' 2>/dev/null | python3 -c 'import json,sys
try: j=json.loads(sys.stdin.read()); print("%.1f" % (100*int(j["device_bytes"])/int(j["device_size"])))
except Exception: print(0)'; }
isdone() { grun "$N" 10 'grep -q DONE /run/hx/syn.log' >/dev/null 2>&1; }
TL=$EXP/vm/$N.trace
case $PT in
    none)
        while ! isdone; do
            [ ! -s "$D/trace-mark-$N" ] && [ "$(pct)" = 100.0 ] && wc -l < "$TL" > "$D/trace-mark-$N"
            sleep 0.5
        done
        hw() { tail -n +"${1:-1}" "$TL" | awk -v blk="$HX_BLK" -v lo="$P1" -v hi="$((P1 + HDR))" '
            { for (i = 1; i <= NF; i++) { if ($i == "blk") b = $(i+1); if ($i == "offset") o = $(i+1); if ($i == "bytes") n = $(i+1) } }
            b == blk && o >= lo && o < hi { c++; s += n } END { printf "%d writes %d KiB", c, s/1024 }'; }
        dw=$(awk -v blk="$HX_BLK" -v lo="$((P1 + HDR))" '
            { for (i = 1; i <= NF; i++) { if ($i == "blk") b = $(i+1); if ($i == "offset") o = $(i+1); if ($i == "bytes") n = $(i+1) } }
            b == blk && o >= lo { c++; s += n } END { printf "%d writes %d MiB", c, s/1048576 }' "$TL")
        result "$TAG whole run: $(grun "$N" 'grep DONE /run/hx/syn.log; tac /run/hx/syn.log | grep -m1 time_ms | cut -c1-200' | tr '\n' ' ') header area: $(hw 1) in all, $(hw "$(cat "$D/trace-mark-$N")") after the 100 % line; data area: $dw"
        vm_kill "$N"; done_disk "$OV" "$SYS" "$TL" "$D/trace-mark-$N" "$D/kw-$N"; exit 0 ;;
    end*)
        while ! [ "$(pct)" = 100.0 ]; do isdone && break; sleep 0.2; done
        what=$(timeout 300 "$HCTL" "$N" killwhen "$RANGE") ;;
    p*)
        while :; do p=$(pct); awk -v a="$p" -v b="${PT#p}" 'BEGIN{exit !(a+0 >= b+0)}' && break; isdone && break; sleep 0.3; done
        "$HCTL" "$N" quit >/dev/null 2>&1; what="quit at $p %" ;;
    *)  wait "$KW"; what=$(cat "$D/kw-$N") ;;
esac
vm_gone "$N" 30 || vm_kill "$N"
[ -n "$what" ] || what="(no matching write: the run ended first)"
# --- tear the cut write (host) ---
tear=""
nb=$(nbd_attach "$OV")
if [ -n "$TEAR" ]; then
    off=$(echo "$what" | grep -o 'offset=[0-9]*' | head -1 | cut -d= -f2)
    if [ -n "$off" ]; then
        tear=$(sudo python3 - "$nb" "$off" <<'PY'
import os, sys
dev, off = sys.argv[1], int(sys.argv[2]); blk = off // 4096 * 4096
fd = os.open(dev, os.O_RDWR)
b = os.pread(fd, 4096, blk)
os.pwrite(fd, b[:2048] + os.urandom(2048), blk); os.fsync(fd)
print(f"torn 4 KiB block at stick offset {blk} (P1+{blk - 1048576})")
PY
)
    fi
fi
p=${nb}p1; VKD=$D/vk_digest
st0=$(sudo python3 "$HX/guest/luks-state.py" "$p" "$VKD" 2>&1 | tail -n1)
hot=$(sudo cryptsetup luksDump --dump-json-metadata "$p" | python3 -c 'import json,sys
j=json.load(sys.stdin); s=j["segments"]
print(" ".join(f"{k}:{v.get(\"flags\",[\"\"])[0] or \"data\"}@{v[\"offset\"]}+{v[\"size\"]}" for k,v in sorted(s.items())))')
result "$TAG cut: $what; $tear; state: $st0; segments: $hot"
# --- recover as the fixed design does ---
M=$D/mnt-$N; mkdir -p "$M"; MAP=hxsyn-$N
# without the finisher, would the password open it? (cryptsetup's own key check)
pre=$(printf '%s' "$PW" | sudo cryptsetup open --test-passphrase --key-file - "$p" 2>&1 && echo "password opens" || echo "password REFUSED")
fin=$(sudo python3 "$HX/guest/luks-finish.py" finish "$p" 2>&1)
if printf '%s' "$PW" | sudo cryptsetup open --allow-discards --key-file - "$p" "$MAP" 2>"$D/open-$N.err"; then
    sudo mount -o compress=zstd:1 "/dev/mapper/$MAP" "$M" || result "$TAG MOUNT FAILED"
    st1=$(sudo python3 "$HX/guest/luks-state.py" "$p" "$VKD")
    case $st1 in
        in-progress*) act="resume"; printf '%s' "$PW" | sudo cryptsetup reencrypt --resume-only --key-file - --resilience "$R" "$p" >/dev/null 2>&1; rc=$? ;;
        not-started*) act="kill-unbound+start"
            for s in $(sudo cryptsetup luksDump --dump-json-metadata "$p" | python3 -c 'import json,sys
j=json.load(sys.stdin)
print(" ".join(k for k,s in j["keyslots"].items() if s["type"]=="luks2" and not any(k in d["keyslots"] and d["segments"] for d in j["digests"].values())))'); do
                printf '%s' "$PW" | sudo cryptsetup luksKillSlot --key-file - "$p" "$s"; act+=" killed:$s"; done
            printf '%s' "$PW" | sudo cryptsetup reencrypt --key-file - --resilience "$R" --use-random $FLINT_PBKDF_ARGS "$p" >/dev/null 2>&1; rc=$? ;;
        *) act=none; rc=0 ;;
    esac
    sudo sh -c 'echo 3 > /proc/sys/vm/drop_caches'
    # The torn block itself: its plaintext now (final key) against its plaintext on
    # the pristine stick (syn.raw, opened read-only). Scrub only sees blocks btrfs
    # uses, so this says whether recovery restored the block, used or not.
    tb=""
    toff=$(echo "$tear" | grep -o 'P1+[0-9]*' | cut -c4-)
    if [ -n "$toff" ] && [ "$toff" -ge "$HDR" ]; then
        po=$((toff - HDR)); pl=$(sudo losetup -f --show -r -P "$D/syn.raw")
        if printf '%s' "$PW" | sudo cryptsetup open --readonly --key-file - "${pl}p1" "hxsynorig-$N"; then
            a=$(sudo dd if="/dev/mapper/hxsynorig-$N" bs=4096 skip=$((po / 4096)) count=1 iflag=direct status=none | sha256sum | cut -c1-16)
            sudo cryptsetup close "hxsynorig-$N"
        fi
        sudo losetup -d "$pl"
        b=$(sudo dd if="/dev/mapper/$MAP" bs=4096 skip=$((po / 4096)) count=1 iflag=direct status=none | sha256sum | cut -c1-16)
        [ "${a:-x}" = "$b" ] && tb="torn block restored (plaintext = original)" || tb="TORN BLOCK WRONG (plaintext $b, original ${a:-?})"
    fi
    bad=$(cd "$M" && sudo sha256sum -c --quiet "$D/fileset.sha256" 2>&1 | grep -c -v '^$')
    sc=$(sudo btrfs scrub start -B -R "$M" 2>&1)
    se=$(echo "$sc" | awk '/csum_errors|uncorrectable_errors|corrected_errors|super_errors/{printf "%s=%s ", $1, $2}')
    st2=$(sudo python3 "$HX/guest/luks-state.py" "$p" "$VKD")
    sudo umount "$M"; sudo cryptsetup close "$MAP"
    reopen=$(printf '%s' "$PW" | sudo cryptsetup open --test-passphrase --key-file - "$p" 2>&1 && echo ok || echo FAILED)
    verdict=clean; { [ "$bad" != 0 ] || echo "$se" | grep -qE '=[1-9]'; } && verdict=DAMAGE
    case $tb in TORN*) verdict="$verdict, torn block not restored" ;; esac
    case $st2 in reencrypted*) ;; *) verdict="$verdict NOT-SECURED" ;; esac
    result "$TAG recover: without finisher: $(echo "$pre" | tail -n1); finisher: $(echo "$fin" | tail -n1); opened (state $st1); S3 $act rc=$rc; files_bad=$bad scrub: $se; ${tb:+$tb; }final $st2; reopen $reopen => $verdict"
else
    # before calling it a lockout: re-attach the disk and try once more
    nbd_detach "$nb"; sleep 2; nb=$(nbd_attach "$OV"); p=${nb}p1
    again=$(printf '%s' "$PW" | sudo cryptsetup open --test-passphrase --key-file - "$p" 2>&1 && echo "opens after re-attach" || echo "still refused after re-attach")
    sudo cryptsetup luksHeaderBackup --header-backup-file "$D/hdr-$N.img" "$p" 2>/dev/null
    result "$TAG recover: finisher: $(echo "$fin" | tail -n1); PASSWORD DOES NOT OPEN: $(tail -n1 "$D/open-$N.err"); $again; state now $(sudo python3 "$HX/guest/luks-state.py" "$p" "$VKD" 2>&1 | tail -n1) (header kept as hdr-$N.img) => LOCKED-OUT"
fi
nbd_detach "$nb"
done_disk "$OV" "$SYS" "$TL" "$D/trace-mark-$N" "$D/kw-$N" "$D/open-$N.err"
rmdir "$D/mnt-$N" 2>/dev/null
