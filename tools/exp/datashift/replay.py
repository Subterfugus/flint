#!/usr/bin/env python3
"""W0.8: read a dm-log-writes log (QEMU blklogwrites) of the synthetic stick.

  replay.py LOG count               entries, writes, flushes
  replay.py LOG map                 writes grouped by region of partition 1, flushes shown as F
As a module: entries(log) -> list of (index, offset, length, flags, data_pos).
"""
import os, struct, sys
P1 = 2048 * 512; S = 3139584 * 512; M = 1 << 20
FLUSH, FUA, DISCARD, MARK = 1, 2, 4, 8


def entries(path):
    f = open(path, "rb", buffering=0)
    magic, ver, n, ss = struct.unpack("<QQQI", f.read(28))
    assert magic == 0x6A736677736872, hex(magic)
    out = []; pos = ss
    size = os.path.getsize(path)
    while pos < size:     # the superblock's count lags behind; stop at the first empty entry
        f.seek(pos); sec, nsec, fl, dl = struct.unpack("<QQQQ", f.read(32))
        if len(out) >= n and sec == nsec == fl == 0:
            break
        if sec == nsec == fl == 0 and len(out) > 0:
            break
        out.append((len(out), sec * ss, nsec * ss, fl, pos + ss))
        pos += ss + (0 if fl & DISCARD else nsec * ss)
    return out


def region(off):
    r = off - P1
    if r < 0: return "gpt"
    if r < 16384: return "hdr1"
    if r < 32768: return "hdr2"
    if r < 32768 + 262144: return "keyslot0"
    if r < 16 * M: return "keyslot-area"
    if r < 32 * M: return "last-hz"
    if r < S - 32 * M: return "data"
    if r < S - 16 * M: return "first-hz"
    if r < S: return "moved"
    return "gpt2"


if __name__ == "__main__":
    es = entries(sys.argv[1])
    w = [e for e in es if e[2] and not e[3] & DISCARD]
    print(f"{len(es)} entries, {len(w)} writes ({sum(e[2] for e in w) / M:.0f} MiB), "
          f"{sum(1 for e in es if e[3] & FLUSH)} flushes, {sum(1 for e in es if e[3] & DISCARD)} discards")
    if sys.argv[2] == "map":
        prev = None; cnt = kb = 0; first = 0; line = []
        for e in es + [(len(es), None, 0, 0, 0)]:
            c = None if e[1] is None else ("F" if e[3] & FLUSH and not e[2] else region(e[1]))
            if c != prev:
                if prev: line.append(f"{first}:{prev}" + (f"x{cnt}({kb:.0f}K)" if prev != "F" else ""))
                prev, cnt, kb, first = c, 0, 0, e[0]
            cnt += 1; kb += e[2] / 1024
        print("  ".join(line))
