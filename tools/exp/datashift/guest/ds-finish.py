#!/usr/bin/python3
"""W0.8: finish a datashift encryption that was cut after its last hotzone.

W0.3's key-less finisher (tools/exp/handover/guest/luks-finish.py), with one
addition: it overwrites the `backup-moved-segment` (the plain copy of the
filesystem's first 16 MiB at the end of the partition) before it drops the
re-encryption requirement, as cryptsetup's own last step would have.

State it repairs: all data is encrypted and the password opens the device, but
the `online-reencrypt-v2` requirement is still set. cryptsetup 2.7.5 cannot get
out of it: `reencrypt --resume-only` ends with "Failed to set device segments
for next reencryption hotzone" (RESULTS.md item 2), and every command that
changes keyslots refuses a device with that requirement.

    ds-finish.py check DEV     exit 0 and print "stranded" if DEV is in that state
    ds-finish.py finish DEV    do cryptsetup's remaining steps
Needs no key; refuses every other state. Must run before the filesystem is grown.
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
    fk = [k for k, s in backup.items() if "backup-final" in s["flags"]]
    if not any(fk[0] in d["segments"] for k, d in j["digests"].items() if k == dig_new[0]):
        return None, "the data segment is not under the final key"
    prev = [k for k, s in backup.items() if "backup-previous" in s["flags"]]
    dig_old = [k for k, d in j["digests"].items() if any(p in d["segments"] for p in prev) and k != dig_new[0]]
    old_slots = sorted({s for k in dig_old for s in j["digests"][k]["keyslots"]})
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
    dropped = sorted(k for k in j["keyslots"] if k not in keep_ks)
    return new, f"stranded (old-key slots {','.join(old_slots) or 'none'}; dropping slots {','.join(dropped)})"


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
        for sg in j["segments"].values():      # W0.8: the plain copy first, while the header still names it
            if "backup-moved-segment" in sg.get("flags", []):
                o, n = int(sg["offset"]), int(sg["size"])
                for p in range(o, o + n, 1 << 20):
                    os.pwrite(fd, os.urandom(min(1 << 20, o + n - p)), p)
        os.fsync(fd)
        # same order as cryptsetup: primary then secondary, each with seqid+1
        write(fd, h1, new, seqid + 1)
        write(fd, h2, new, seqid + 1)
        # then zero the areas of the dropped keyslots, as cryptsetup wipes a freed slot
        for k, ks in j["keyslots"].items():
            if k in new["keyslots"]:
                continue
            a = ks.get("area", {}); off, size = int(a.get("offset", 0)), int(a.get("size", 0))
            if off >= 2 * h1["size"] and size:
                os.pwrite(fd, b"\0" * size, off)
        os.fsync(fd)
        print(f"finished: requirement dropped, backup segments and old digest removed; {why}")
        return 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main())
