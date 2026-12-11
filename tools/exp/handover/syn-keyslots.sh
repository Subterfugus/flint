#!/bin/bash
# W0.3 items 3 and 4 on small synthetic volumes (host, loop devices).
#
# Usage: ./syn-keyslots.sh [VARIANT...]     (default: all)
#   design      slot 0 factory killed first, reencrypt --key-file - (one slot)  [HO §4.4 S2]
#   keyslot1    slots 0+1, reencrypt --key-slot 1 --key-file -
#   noslot2     slots 0+1, reencrypt --key-file - without --key-slot (expect refusal)
#   nopbkdf     like design, but no $FLINT_PBKDF_ARGS on reencrypt
#   journal     like design, --resilience journal
#   none        like design, --resilience none
#
# Each variant: fresh 320 MiB LUKS2 volume made exactly like build.sh (factory
# key slot 0, pbkdf2/1000, 4 KiB sectors), password slot 1 with Flint's
# argon2id settings and priority "prefer", btrfs on top, mounted, a marker file
# written. Then online re-encryption, then forensics:
#   - which keyslots exist, their numbers, PBKDF and priority
#   - does the factory key / password still open
#   - is any 4 KiB block of the old header's keyslot areas, or of the old
#     ciphertext, still present anywhere in the new header (first 16 MiB)
#   - does the old volume key appear anywhere on the device
#   - is the marker readable through a dm-crypt mapping with the OLD volume key
set -uo pipefail
[ "$EUID" = 0 ] || exec sudo HOME="$HOME" bash "$0" "$@"
# mounts in a private mount namespace: a WSL session started meanwhile would
# otherwise copy them and keep the mapping busy after umount (seen 12:31)
[ -n "${HX_NS:-}" ] || exec env HX_NS=1 unshare -m --propagation private bash "$0" "$@"
. "$(dirname "$0")/env.sh"

W=$EXP/syn; mkdir -p "$W"
VARIANTS=("$@"); [ ${#VARIANTS[@]} -gt 0 ] || VARIANTS=(design keyslot1 noslot2 nopbkdf journal none)

cleanup() {
    umount "$W/mnt" 2>/dev/null
    for m in hx-syn hx-syn-old; do dmsetup remove "$m" 2>/dev/null; done
    [ -n "${LOOP:-}" ] && losetup -d "$LOOP" 2>/dev/null
    LOOP=
}
trap cleanup EXIT

blocks_hash() {   # FILE OFFSET LENGTH -> sha1 of every non-trivial 4 KiB block, one per line
    python3 - "$@" <<'PY'
import hashlib, sys
f, off, ln = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
with open(f, 'rb') as fh:
    fh.seek(off)
    left = ln
    while left > 0:
        b = fh.read(min(4096, left)); left -= len(b)
        if not b: break
        if b.count(0) == len(b) or b.count(255) == len(b): continue
        print(hashlib.sha1(b).hexdigest())
PY
}

run_variant() {
    local v=$1 resil=checksum pbkdf="$FLINT_PBKDF_ARGS" kill0=1 slotarg=""
    case $v in
        design) ;;
        keyslot1) kill0=0 slotarg="--key-slot 1" ;;
        noslot2)  kill0=0 ;;
        nopbkdf)  pbkdf="" ;;
        journal)  resil=journal ;;
        none)     resil=none ;;
        *) die "unknown variant $v" ;;
    esac
    local D=$W/$v; rm -rf "$D"; mkdir -p "$D" "$W/mnt"
    log "== variant $v"
    truncate -s 320M "$D/vol.img"
    LOOP=$(losetup -f --show "$D/vol.img")
    cryptsetup luksFormat --batch-mode --type luks2 --label flint-root \
        --pbkdf pbkdf2 --pbkdf-force-iterations 1000 --sector-size 4096 \
        --key-file "$FACTORY_KEY" "$LOOP" || die "luksFormat"
    # HO §4.2 A3 step 3, exactly as designed (password on stdin via --new-keyfile -)
    printf '%s' "$PW" | cryptsetup luksAddKey --key-file "$FACTORY_KEY" --new-keyfile - \
        --new-key-slot 1 $FLINT_PBKDF_ARGS "$LOOP"; echo "luksAddKey rc=$?" >> "$D/log"
    printf '%s' "$PW" | cryptsetup open --test-passphrase --key-slot 1 --key-file - "$LOOP"
    echo "test slot1 rc=$?" >> "$D/log"
    cryptsetup config --priority prefer --key-slot 1 "$LOOP"
    cryptsetup open --allow-discards --key-file "$FACTORY_KEY" "$LOOP" hx-syn || die open
    mkfs.btrfs -q -f /dev/mapper/hx-syn
    mount -o compress=zstd:1 /dev/mapper/hx-syn "$W/mnt"
    MARK="HXMARKER-OLDKEY-$(head -c6 /dev/urandom | od -An -tx1 | tr -d ' \n')"
    echo "$MARK" > "$D/marker"
    # 1 MiB of marker lines (compressible, so also check it is findable at all)
    yes "$MARK" | head -c 1048576 > "$W/mnt/marker.txt"
    # incompressible copy too: every 4 KiB block = marker + random bytes
    python3 -c 'import os,sys; m=(sys.argv[1]+"\n").encode(); sys.stdout.buffer.write(b"".join(m+os.urandom(4096-len(m)) for _ in range(512)))' "$MARK" > "$W/mnt/marker.bin"
    head -c 150M /dev/urandom > "$W/mnt/random.bin"
    ( cd "$W/mnt" && sha256sum marker.txt marker.bin random.bin > "$D/sums" )
    sync; btrfs filesystem sync "$W/mnt"; echo 3 > /proc/sys/vm/drop_caches
    # Old state: volume key, the live dm table, header and whole raw device.
    cryptsetup luksDump --dump-volume-key --volume-key-file "$D/vk0.bin" --batch-mode \
        --key-file "$FACTORY_KEY" "$LOOP" >/dev/null
    # (the live table names a keyring key, so put the hex key in ourselves)
    dmsetup table hx-syn | awk -v k="$(od -An -tx1 -v "$D/vk0.bin" | tr -d ' \n')" \
        '{$5=k; $7="LOOPDEV"; print}' > "$D/table0"
    cat "$D/table0" | awk '{$5="<vk0>"; print "table0:", $0}' >> "$D/log"
    cryptsetup luksDump --dump-json-metadata "$LOOP" > "$D/before.json"
    dd if="$LOOP" of="$D/raw-before.img" bs=1M status=none
    grep -c "$MARK" "$D/raw-before.img" | sed 's/^/marker in raw plaintext before: /' >> "$D/log"

    # Positive control: the marker IS visible through the old-key mapping now.
    sed "s#LOOPDEV#$LOOP#" "$D/table0" | dmsetup create hx-syn-old --readonly
    echo "marker hits through OLD key before: $(grep -a -c "$MARK" /dev/mapper/hx-syn-old)" >> "$D/log"
    dmsetup remove hx-syn-old
    if [ $kill0 = 1 ]; then
        printf '%s' "$PW" | cryptsetup luksKillSlot --key-file - "$LOOP" 0
        echo "killslot0 rc=$?" >> "$D/log"
    fi
    # The design's command (HO §4.4 S2), online: the mapping is active and mounted.
    local t0=$SECONDS
    printf '%s' "$PW" | cryptsetup reencrypt --key-file - $slotarg --resilience "$resil" \
        --use-random $pbkdf "$LOOP" > "$D/reencrypt.out" 2>&1
    local rc=$?
    echo "reencrypt rc=$rc in $((SECONDS - t0)) s ($resil, slotarg='$slotarg', pbkdf='${pbkdf:-default}')" >> "$D/log"
    sed 's/^/  reencrypt: /' "$D/reencrypt.out" | tail -3 >> "$D/log"

    cryptsetup luksDump --dump-json-metadata "$LOOP" > "$D/after.json"
    cryptsetup luksDump "$LOOP" > "$D/after.txt"
    python3 - "$D/before.json" "$D/after.json" >> "$D/log" <<'PY'
import json, sys
b, a = (json.load(open(p)) for p in sys.argv[1:3])
def slots(j):
    out = []
    for n, s in sorted(j["keyslots"].items(), key=lambda x: int(x[0])):
        k = s.get("kdf", {})
        out.append(f'{n}:{s["type"]}:{k.get("type")}:m={k.get("memory")}:t={k.get("time", k.get("iterations"))}:p={k.get("cpus")}:prio={s.get("priority", "normal")}:area={s["area"]["offset"]}+{s["area"]["size"]}')
    return out
print("slots before:", slots(b))
print("slots after: ", slots(a))
print("segments after:", [(n, s["type"], s.get("size")) for n, s in a["segments"].items()])
print("requirements after:", a["config"].get("requirements"))
print("digests before:", {n: d["segments"] for n, d in b["digests"].items()}, "after:", {n: d["segments"] for n, d in a["digests"].items()})
PY
    if cryptsetup open --test-passphrase --key-file "$FACTORY_KEY" "$LOOP" 2>/dev/null; then
        echo "FACTORY KEY STILL OPENS" >> "$D/log"; else echo "factory key refused (good)" >> "$D/log"; fi
    if printf '%s' "$PW" | cryptsetup open --test-passphrase --key-file - "$LOOP" 2>/dev/null; then
        echo "password opens" >> "$D/log"; else echo "PASSWORD DOES NOT OPEN" >> "$D/log"; fi
    printf '%s' "$PW" | cryptsetup luksDump --dump-volume-key --volume-key-file "$D/vk1.bin" \
        --batch-mode --key-file - "$LOOP" >/dev/null 2>&1
    if cmp -s "$D/vk0.bin" "$D/vk1.bin"; then echo "VOLUME KEY UNCHANGED" >> "$D/log"
    else echo "volume key changed" >> "$D/log"; fi

    # Forensics on the new header (first 16 MiB) and the whole raw device.
    dd if="$LOOP" of="$D/raw-after.img" bs=1M status=none
    python3 - "$D" >> "$D/log" <<'PY'
import hashlib, json, sys, os
D = sys.argv[1]
before = json.load(open(f"{D}/before.json"))
rb = open(f"{D}/raw-before.img", "rb").read()
ra = open(f"{D}/raw-after.img", "rb").read()
HDR = 16 << 20
def blocks(buf, start, end, step=4096):
    s = set()
    for o in range(start, end, step):
        b = buf[o:o+step]
        if b.count(0) == len(b) or b.count(255) == len(b): continue
        s.add(hashlib.sha1(b).digest())
    return s
# old keyslot areas (512-byte granularity: AF material is not 4K aligned inside)
for n, ks in before["keyslots"].items():
    off, size = int(ks["area"]["offset"]), int(ks["area"]["size"])
    old = blocks(rb, off, off + size, 512)
    new_hdr = blocks(ra, 0, HDR, 512)
    same_place = sum(1 for o in range(off, off+size, 512) if rb[o:o+512] == ra[o:o+512] and rb[o:o+512].count(0) != 512)
    print(f"old keyslot {n} area {off}+{size}: {len(old & new_hdr)} of {len(old)} non-zero 512 B blocks still in new header ({same_place} at the same place)")
# old ciphertext (data area under VK0) anywhere in the new header, or in the new data area
oldct = blocks(rb, HDR, len(rb))
print(f"old-key ciphertext 4K blocks found in new header: {len(oldct & blocks(ra, 0, HDR))}; in new data area: {len(oldct & blocks(ra, HDR, len(ra)))} (of {len(oldct)})")
vk0 = open(f"{D}/vk0.bin", "rb").read()
print("old volume key bytes on device after:", ra.count(vk0), "(first half alone:", ra.count(vk0[:32]), ")")
for word in ("salt",):
    pass
# old salts / digests (base64 in the JSON) still in the header?
olds = []
for n, ks in before["keyslots"].items(): olds.append(ks["kdf"]["salt"])
for n, d in before["digests"].items(): olds += [d["salt"], d["digest"]]
hits = [s for s in olds if s.encode() in ra[:HDR]]
print(f"old JSON salts/digests still present in new header: {len(hits)} of {len(olds)}")
PY
    # The marker through the OLD key: map the device with the pre-reencryption table.
    sed "s#LOOPDEV#$LOOP#" "$D/table0" | dmsetup create hx-syn-old --readonly
    echo "marker hits through OLD key after: $(grep -a -c "$(cat "$D/marker")" /dev/mapper/hx-syn-old)" >> "$D/log"
    dmsetup remove hx-syn-old
    echo "marker hits in raw plaintext after: $(grep -a -c "$(cat "$D/marker")" "$D/raw-after.img")" >> "$D/log"
    echo 3 > /proc/sys/vm/drop_caches
    ( cd "$W/mnt" && sha256sum -c --quiet "$D/sums" ) && echo "file checksums OK" >> "$D/log" || echo "FILE CHECKSUMS BAD" >> "$D/log"
    btrfs scrub start -B "$W/mnt" > "$D/scrub" 2>&1; grep -E "Error summary|no errors" "$D/scrub" | sed 's/^/scrub: /' >> "$D/log"
    # Survives close + reopen with the password?
    umount "$W/mnt"; dmsetup remove hx-syn
    if printf '%s' "$PW" | cryptsetup open --key-file - "$LOOP" hx-syn; then
        mount /dev/mapper/hx-syn "$W/mnt" && ( cd "$W/mnt" && sha256sum -c --quiet "$D/sums" ) \
            && echo "reopen with password + checksums OK" >> "$D/log"
        umount "$W/mnt"; dmsetup remove hx-syn
    else echo "REOPEN FAILED" >> "$D/log"; fi
    rm -f "$D/raw-before.img" "$D/raw-after.img" "$D/vol.img.keep"
    losetup -d "$LOOP"; LOOP=
    sed "s/^/[$v] /" "$D/log" | tee -a "$RESULTS"
    rm -f "$D/vol.img"
}

for v in "${VARIANTS[@]}"; do run_variant "$v"; done
