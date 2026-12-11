#!/usr/bin/python3
"""W0.3: finish a LUKS2 online re-encryption whose last metadata write was cut.

cryptsetup 2.7.5 ends an online re-encryption in two steps: it first destroys
the keyslots of the OLD volume key, then rewrites the metadata (drops the
`online-reencrypt-v2` requirement and the backup segments). A power cut or pull
between the two leaves a header that no passphrase can activate: activation
still wants the old volume key for the `backup-previous` segment, and no
keyslot holds it any more ("No usable keyslot is available"). Every cryptsetup
command that could fix it refuses ("Operation incompatible with device marked
for LUKS2 reencryption"), and `repair` does not help.

In that state every data sector is already under the new key (exactly one
non-backup segment, bound to the new digest). This tool performs the missing
final metadata write itself. It needs no key and never touches data.

    luks-finish.py check DEV     exit 0 and print "stranded" if DEV is in that state
    luks-finish.py finish DEV    rewrite both header copies to the finished state

It refuses anything else (any keyslot still holds the old key, more than one
data segment, unexpected layout), so it is safe to run at every boot before the
password prompt.
"""
import hashlib, json, os, struct, sys

MAGIC1, MAGIC2 = b"LUKS\xba\xbe", b"SKUL\xba\xbe"


def read_hdr(fd, off):
    b = os.pread(fd, 4096, off)
    magic = b[:6]
    hdr_size, seqid = struct.unpack(">QQ", b[8:24])
    full = os.pread(fd, hdr_size, off)
    js = json.loads(full[4096:].split(b"\0", 1)[0])
    return {"off": off, "magic": magic, "size": hdr_size, "seqid": seqid, "raw": bytearray(full), "json": js}


def csum_ok(h):
    raw = bytearray(h["raw"]); want = bytes(raw[448:512]); raw[448:512] = b"\0" * 64
    alg = raw[72:104].split(b"\0", 1)[0].decode()
    d = hashlib.new(alg, raw).digest()
    return want[:len(d)] == d


def load(dev):
    fd = os.open(dev, os.O_RDWR | os.O_SYNC)
    h1 = read_hdr(fd, 0)
    if h1["magic"] != MAGIC1:
        sys.exit("not LUKS2")
    h2 = read_hdr(fd, h1["size"])
    good = [h for h in (h1, h2) if h["magic"] in (MAGIC1, MAGIC2) and csum_ok(h)]
    if not good:
        sys.exit("no valid header copy")
    cur = max(good, key=lambda h: h["seqid"])
    return fd, h1, h2, cur["json"], cur["seqid"]


def stranded(j):
    """Return the finished JSON if j is the cut-at-the-end state, else (None, why)."""
    req = j.get("config", {}).get("requirements", {}).get("mandatory", [])
    if not any(r.startswith("online-reencrypt") for r in req):
        return None, "no re-encryption requirement"
    segs = j["segments"]
    data = {k: s for k, s in segs.items() if not s.get("flags")}
    backup = {k: s for k, s in segs.items() if s.get("flags")}
    if len(data) != 1:
        return None, f"{len(data)} data segments: re-encryption not finished, use --resume-only"
    (dk, dseg), = data.items()
    final = [s for s in backup.values() if "backup-final" in s["flags"]]
    if not final or any(dseg.get(x) != final[0].get(x) for x in ("offset", "size", "encryption", "sector_size")):
        return None, "data segment is not the final layout"
    dig_new = [k for k, d in j["digests"].items() if dk in d["segments"]]
    if len(dig_new) != 1 or not j["digests"][dig_new[0]]["keyslots"]:
        return None, "no keyslot for the data segment's key"
    prev = [k for k, s in backup.items() if "backup-previous" in s["flags"]]
    dig_old = [k for k, d in j["digests"].items() if any(p in d["segments"] for p in prev)]
    if any(j["digests"][k]["keyslots"] for k in dig_old if k != dig_new[0]):
        return None, "a keyslot still holds the old key: cryptsetup can resume normally"
    # Build the finished metadata: one segment "0", one digest, user keyslots only.
    new = json.loads(json.dumps(j))
    new["segments"] = {"0": dseg}
    keep_ks = [k for k in j["digests"][dig_new[0]]["keyslots"] if j["keyslots"][k]["type"] == "luks2"]
    new["keyslots"] = {k: v for k, v in j["keyslots"].items() if k in keep_ks}
    d = dict(j["digests"][dig_new[0]]); d["segments"] = ["0"]; d["keyslots"] = keep_ks
    new["digests"] = {"0": d}
    rq = [r for r in req if not r.startswith("online-reencrypt")]
    if rq:
        new["config"]["requirements"]["mandatory"] = rq
    else:
        new["config"].pop("requirements", None)
    return new, "stranded"


def write(fd, h, js, seqid):
    raw = h["raw"]
    area = len(raw) - 4096
    blob = json.dumps(js, separators=(",", ":")).encode()
    if len(blob) >= area:
        sys.exit("JSON too large")
    raw[4096:] = blob + b"\0" * (area - len(blob))
    raw[16:24] = struct.pack(">Q", seqid)
    raw[448:512] = b"\0" * 64
    alg = raw[72:104].split(b"\0", 1)[0].decode()
    dg = hashlib.new(alg, raw).digest()
    raw[448:448 + len(dg)] = dg
    os.pwrite(fd, bytes(raw), h["off"])
    os.fsync(fd)


def main():
    cmd, dev = sys.argv[1], sys.argv[2]
    fd, h1, h2, j, seqid = load(dev)
    new, why = stranded(j)
    if cmd == "check":
        print(why)
        return 0 if new else 1
    if cmd == "finish":
        if not new:
            print(f"refused: {why}")
            return 1
        # same order as cryptsetup: primary then secondary, each with seqid+1
        write(fd, h1, new, seqid + 1)
        write(fd, h2, new, seqid + 1)
        print("finished: requirement dropped, backup segments and old digest removed")
        return 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main())
