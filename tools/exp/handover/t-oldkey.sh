#!/bin/bash
# W0.3 item 4 on the real image (host only): after the design's re-encryption,
# is anything readable under the OLD (public) volume key, and does old key
# material survive in the LUKS2 header?
# Usage: ./t-oldkey.sh [DONE.qcow2]   (default $EXP/reenc-done.qcow2 from t-reenc.sh ... reenc-done)
set -uo pipefail
[ "$EUID" = 0 ] || exec sudo HOME="$HOME" bash "$0" "$@"
# mounts in a private mount namespace: a WSL session started meanwhile would
# otherwise copy them and keep the mapping busy after umount (seen 12:31)
[ -n "${HX_NS:-}" ] || exec env HX_NS=1 unshare -m --propagation private bash "$0" "$@"
. "$(dirname "$0")/env.sh"
DONE=${1:-$EXP/reenc-done.qcow2}
W=$EXP/fx; mkdir -p "$W"
cleanup() { set +e; dmsetup remove hx-old 2>/dev/null; for l in ${LA:-} ${LB:-}; do losetup -d $l; done; }
trap cleanup EXIT
log "converting $DONE to raw"
qemu-img convert -O raw "$DONE" "$W/done.raw"
LA=$(losetup -f --show -r -P "$EXP/base.img"); LB=$(losetup -f --show -r -P "$W/done.raw")
MARK=$(cat "$EXP/marker")
for x in "base(before) ${LA}p4" "done(after) ${LB}p4"; do
    set -- $x
    sz=$(( $(blockdev --getsz "$2") - 32768 ))
    sed "s#DEV#$2#" "$EXP/table0" | awk -v s=$sz '{$2=s; print}' | dmsetup create hx-old --readonly
    result "oldkey $1: marker lines readable through the OLD volume key: $(grep -a -c "$MARK" /dev/mapper/hx-old)"
    dmsetup remove hx-old
done
result "oldkey done: marker in raw plaintext anywhere on the stick: $(grep -a -c "$MARK" "$W/done.raw")"
python3 - "$EXP" "${LA}p4" "${LB}p4" "$W/done.raw" <<'PY' | tee -a "$EXP/results.txt"
import hashlib, json, mmap, subprocess, sys
EXP, pa, pb, raw = sys.argv[1:5]
HDR = 16 << 20
def hdr_json(path):
    return json.loads(subprocess.run(["cryptsetup", "luksDump", "--dump-json-metadata", path], capture_output=True, text=True).stdout)
for name in ("hdr-factory.img", "hdr0.img"):
    old = open(f"{EXP}/{name}", "rb").read()
    j = hdr_json(f"{EXP}/{name}")
    new = open(pb, "rb").read(HDR)
    newset = {new[i:i+512] for i in range(0, HDR, 512)}
    for n, ks in j["keyslots"].items():
        off, size = int(ks["area"]["offset"]), int(ks["area"]["size"])
        blocks = [old[i:i+512] for i in range(off, off+size, 512) if old[i:i+512].count(0) != 512]
        print(f"oldkey header {name} slot {n} ({ks['kdf']['type']}): {sum(b in newset for b in blocks)} of {len(blocks)} 512 B blocks of its area still in the new header")
    salts = [ks["kdf"]["salt"] for ks in j["keyslots"].values()] + [d["salt"] for d in j["digests"].values()] + [d["digest"] for d in j["digests"].values()]
    print(f"oldkey header {name}: old salts/digests in new header: {sum(s.encode() in new for s in salts)} of {len(salts)}")
vk0 = open(f"{EXP}/vk0.bin", "rb").read()
with open(raw, "rb") as f:
    m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    print(f"oldkey done: old volume key bytes anywhere on the stick: {m.find(vk0) != -1}, first 32 bytes: {m.find(vk0[:32]) != -1}")
# Same-offset comparison of the data area: blocks that re-encryption did not rewrite.
same = nonzero_same = total = 0
with open(pa, "rb") as A, open(pb, "rb") as B:
    A.seek(HDR); B.seek(HDR)
    while True:
        a = A.read(1 << 20); b = B.read(1 << 20)
        if not a: break
        for i in range(0, len(a), 4096):
            total += 1
            if a[i:i+4096] == b[i:i+4096]:
                same += 1
                if a[i:i+4096].count(0) != 4096: nonzero_same += 1
print(f"oldkey done: data-area 4 KiB blocks identical before/after: {same} of {total} (non-zero: {nonzero_same})")
PY
rm -f "$W/done.raw"
