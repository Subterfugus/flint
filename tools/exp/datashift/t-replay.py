#!/usr/bin/env python3
"""W0.8 items 2-3, exact: rebuild the synthetic stick from rec.sh's log as a power
cut at write K would leave it, and recover it as the next start would. Run as root.

  t-replay.py LISTNAME [A/B]   run worker A of B over a list built from the log

Variants of each cut:
  cut     writes 0..K-1 arrived whole, K and later not at all
  torn    as cut, and write K arrived in part: its first half, then one 4 KiB block that
          is half new and half random bytes, then the old contents
  guard   (list) ds-guard.py's own steps: 'restore' cut after N writes with the next one
          torn, and 'lost' with ds-guard.py precopy done first
  lost    writes 0..K arrived, except those since the last flush that are in region R
          (a stick with a write cache that empties it out of order)
Check per state: ds-guard.py state; if 'luks', cryptsetup open (runs its recovery), then the
WHOLE logical device against the pristine plain filesystem (cmp); every RESUME-th also
resumes to the end and compares again; if 'plain', the filesystem against the pristine one;
if 'restore', ds-guard.py restore, then as plain.
The stick is a read-only raw file moved forward write by write, plus a throw-away
dm-snapshot per state.
"""
import os, random, subprocess, sys, time
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import replay
from replay import P1, S, M, FLUSH, DISCARD
D = os.environ["EXP"] + "/syn"; LS = S - 32 * M
KEY = D + "/pw"; RES = os.environ["EXP"] + "/replay-results.txt"


def sh(*a, ok=True, quiet=True):
    r = subprocess.run(a, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if ok and r.returncode: raise RuntimeError(f"{a}: {r.stdout}")
    return r


class Stick:
    def __init__(s, tag):
        s.tag = tag; s.raw = f"{D}/rp-{tag}.raw"; s.pos = 0
        sh("cp", "--sparse=always", D + "/syn.raw", s.raw)
        s.es = replay.entries(D + "/rec.log"); s.log = open(D + "/rec.log", "rb")

    def data(s, e):
        s.log.seek(e[4]); return s.log.read(e[2])

    def forward(s, k):    # writes 0..k-1 whole
        assert k >= s.pos
        fd = os.open(s.raw, os.O_RDWR)
        for e in s.es[s.pos:k]:
            if e[2] and not e[3] & DISCARD: os.pwrite(fd, s.data(e), e[1])
        os.fsync(fd); os.close(fd); s.pos = k

    def snap(s):
        s.l = sh("losetup", "-f", "--show", "-r", "-o", str(P1), "--sizelimit", str(S), s.raw).stdout.strip()
        cow = f"/dev/shm/ds-cow-{s.tag}"; sh("truncate", "-s", "2G", cow)
        s.c = sh("losetup", "-f", "--show", cow).stdout.strip(); s.cow = cow
        s.n = f"hxrp-{s.tag}"
        sh("dmsetup", "create", s.n, "--table", f"0 {S // 512} snapshot {s.l} {s.c} N 8")
        return f"/dev/mapper/{s.n}"

    def drop(s):
        sh("udevadm", "settle", ok=False)
        sh("dmsetup", "remove", "--retry", s.n); sh("losetup", "-d", s.c); sh("losetup", "-d", s.l); os.unlink(s.cow)


PRIST = None


def same(dev, n=LS):
    r = sh("cmp", "-n", str(n), dev, PRIST, ok=False).stdout.strip()
    return "identical" if not r else "DIFFERS " + r[-60:]


def recover(dev, tag, resume):
    st = sh(sys.executable, H + "/ds-guard.py", "state", dev, KEY).stdout.strip(); out = [st]
    if st == "restore":
        sh(sys.executable, H + "/ds-guard.py", "restore", dev)
        st2 = sh(sys.executable, H + "/ds-guard.py", "state", dev, KEY).stdout.strip(); out.append("->" + st2)
        if st2 == "plain": out.append(same(dev)); 
        return " ".join(out), st2 == "plain" and out[-1] == "identical"
    if st == "plain":
        c = same(dev); out.append(c); return " ".join(out), c == "identical"
    if st != "luks": return st, False
    m = f"hxrpo-{tag}"
    r = sh("cryptsetup", "open", "--key-file", KEY, dev, m, ok=False)
    if r.returncode: return f"luks OPEN FAILED {r.stdout.strip()[-100:]}", False
    c = same("/dev/mapper/" + m); sh("udevadm", "settle", ok=False); sh("cryptsetup", "close", m); out.append(c); ok = c == "identical"
    if resume and ok:
        j = sh("cryptsetup", "luksDump", "--dump-json-metadata", dev).stdout
        if "online-reencrypt" in j:
            r = sh("cryptsetup", "reencrypt", "--resume-only", "--batch-mode", "--key-file", KEY, dev, ok=False)
            out.append(f"resume rc={r.returncode}")
            if r.returncode:
                r2 = sh("cryptsetup", "repair", "--batch-mode", "--key-file", KEY, dev, ok=False)
                j = sh("cryptsetup", "luksDump", "--dump-json-metadata", dev).stdout
                out.append(f"({r.stdout.strip()[-60:]}) repair rc={r2.returncode}{' still pending' if 'online-reencrypt' in j else ''}")
                r = sh(sys.executable, H + "/guest/ds-finish.py", "finish", dev, ok=False)
                out.append(f"ds-finish rc={r.returncode}")
                tail = open(dev, "rb"); tail.seek(S - 16 * M + 65536 + 64); out.append("moved copy " + ("STILL THERE" if tail.read(8) == b"_BHRfS_M" else "wiped")); tail.close()
        sh("cryptsetup", "open", "--readonly", "--key-file", KEY, dev, m)
        c = same("/dev/mapper/" + m); sh("udevadm", "settle", ok=False); sh("cryptsetup", "close", m)
        fin = "online-reencrypt" not in sh("cryptsetup", "luksDump", "--dump-json-metadata", dev).stdout
        out.append(c + (" finished" if fin else " NOT FINISHED")); ok = c == "identical" and fin
    return " ".join(out), ok


def put(dev, parts):
    fd = os.open(dev, os.O_RDWR)
    for off, b in parts:
        # 512-byte-granular pieces through the page cache
        os.pwrite(fd, b, off)
    os.fsync(fd); os.close(fd)


def torn(stick, k):
    """Write K half-arrived: [first half new][4 KiB block: 2 KiB new + 2 KiB random][rest old]."""
    e = stick.es[k]; b = stick.data(e); off = e[1] - P1
    half = (e[2] // 2) // 4096 * 4096
    return [(off, b[:half] + b[half:half + 2048] + os.urandom(min(2048, max(0, e[2] - half - 2048))))]


def lost(stick, k, reg):
    """Undo, in writes 0..k since the last flush, those in region REG (old contents back)."""
    es = stick.es; a = max([e[0] for e in es[:k] if e[3] & FLUSH], default=-1)
    und = [e for e in es[a + 1:k] if e[2] and replay.region(e[1]) == reg]
    old = {}
    base = open(D + "/syn.raw", "rb")       # contents before those writes = replay to a+1 (only used where that is the pristine stick or an earlier write)
    for e in und:
        base.seek(e[1]); cur = bytearray(base.read(e[2]))
        for p in es[:a + 1]:
            if p[2] and p[1] < e[1] + e[2] and p[1] + p[2] > e[1]:
                d = stick.data(p); lo = max(p[1], e[1]); hi = min(p[1] + p[2], e[1] + e[2])
                cur[lo - e[1]:hi - e[1]] = d[lo - p[1]:hi - p[1]]
        old[e[1]] = bytes(cur)
    return len(und), [(o - P1, b) for o, b in old.items()]


def build(name, es):
    reg = [replay.region(e[1]) if e[2] and not e[3] & DISCARD else None for e in es]
    idx = lambda r: [i for i, x in enumerate(reg) if x == r]
    mv = idx("moved"); ks = idx("keyslot-area"); fh = idx("first-hz"); lh = idx("last-hz"); hd = [i for i, x in enumerate(reg) if x in ("hdr1", "hdr2")]; da = idx("data")
    h0 = hd[0]; L = []
    c = lambda i, v="cut", res=False: L.append((i, v, res))
    if name == "init":
        for i in mv[:128:16] + [mv[127]]: c(i); c(i, "torn")
        for i in range(h0, h0 + 8): c(i); c(i, "torn")
        for i in range(h0 + 8, h0 + 128, 12): c(i); c(i, "torn")
        c(h0 + 128)
        for i in (h0 + 1, h0 + 3, h0 + 64, h0 + 128): c(i, "lost:moved")
    elif name == "data":   # every metadata write and 12 data writes of the first, a middle and the last two hotzones
        mid = da[len(da) // 2]
        for anchor, n in ((fh, 0), ([x for x in da if x >= mid], 1), (lh, 2)):
            z0 = anchor[0]
            b = [i for i in hd if i < z0][-12:]; e2 = [i for i in hd if i > z0 + 127][:12]
            for j, i in enumerate(b + e2): c(i, "cut", j % 12 == 3); c(i, "torn")
            for j in (0, 1, 2, 31, 63, 64, 90, 126, 127): c(z0 + j, "cut", j == 64); c(z0 + j, "torn", j == 63)
    elif name == "final":
        z = lh[-1]; rest = [i for i in range(z + 1, len(es)) if reg[i]]
        mvw = [i for i in rest if reg[i] == "moved"]; ksw = [i for i in rest if reg[i] in ("keyslot-area", "keyslot0")]; hh = [i for i in rest if reg[i] in ("hdr1", "hdr2")]
        for j, i in enumerate(hh): c(i, "cut", True); c(i, "torn")
        for g in (mvw, ksw):
            for j in range(0, len(g), max(1, len(g) // 10)): c(g[j], "cut", j % 3 == 0); c(g[j], "torn")
        c(len(es), "cut", True)
    elif name == "guard":  # our own two steps, cut: restore stopped after n MiB-sized writes; lost writes after precopy
        for i in (h0 + 1, h0 + 2):
            for n in (0, 1, 7, 14, 15, 16, 17, 18): L.append((i, f"restorecut:{n}", False))
        for i in (h0 + 1, h0 + 3, h0 + 64, h0 + 128): L.append((i, "lostpre:moved", True))
    return sorted(set(L))


def main():
    global PRIST
    name = sys.argv[1]; a, b = (int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else "0/1").split("/"))
    PRIST = sh("losetup", "-f", "--show", "-r", "-o", str(P1), "--sizelimit", str(S), D + "/syn.raw").stdout.strip()
    st = Stick(f"{name}{a}"); L = build(name, st.es)[a::b]
    log = open(RES, "a", buffering=1); bad = 0; t0 = time.time(); ctr = {}
    for i, v, res in L:
        st.forward(i); dev = st.snap(); note = ""
        if v == "torn" and i < len(st.es): put(dev, torn(st, i))
        if v.startswith("lostpre"):   # precopy had flushed the same bytes before cryptsetup wrote them again
            head = open(PRIST, "rb").read(16 * M); put(dev, [(S - 16 * M, head)])
        elif v.startswith("restorecut"):   # ds-guard.py restore's writes, in order, the last one torn
            w = [(o, M) for o in range(M, 16 * M, M)] + [(32768, M - 32768), (16384, 16384), (0, 16384)]
            n = int(v.split(":")[1]); fd = os.open(dev, os.O_RDONLY)
            p = [(o, os.pread(fd, z, S - 16 * M + o)) for o, z in w[:n]]
            if n < len(w): o, z = w[n]; p.append((o, os.pread(fd, z, S - 16 * M + o)[:z // 2] + os.urandom(512)))
            os.close(fd); put(dev, p)
        elif v.startswith("lost"):
            n, p = lost(st, i, v.split(":")[1]); put(dev, p); note = f" ({n} unflushed writes lost)"
        r, ok = recover(dev, st.tag, res); st.drop()
        rg = replay.region(st.es[i][1]) if i < len(st.es) else "end"
        key = (v.split(":")[0], rg, r.split(" ")[0], ok); ctr[key] = ctr.get(key, 0) + 1; bad += not ok
        print(f"{name} #{i} {rg}+{(st.es[i][1] - P1) if i < len(st.es) else 0} {v}{note}: {r} => {'clean' if ok else 'DAMAGE'}", file=log)
    print(f"{name} {a}/{b}: {len(L)} states in {time.time() - t0:.0f} s, {bad} bad", file=log)
    for k, n in sorted(ctr.items()): print(f"{name} {a}/{b} summary: {k[0]} at {k[1]}: {k[2]} {'clean' if k[3] else 'DAMAGE'} x{n}", file=log)
    sh("losetup", "-d", PRIST); os.unlink(st.raw)


if __name__ == "__main__":
    main()
