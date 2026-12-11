#!/usr/bin/python3
"""W0.3 item 6: counterfeit-stick checks.

capacity-probe.py design DISK      HO §4.5 G2 as written: 256 MiB-boundary wrap check
                                   against 3 reference offsets + blank check every 16 MiB
capacity-probe.py stride DISK      proposed replacement: same blank-check reads, but every
                                   tail sample is compared (per 512 B sector) with hashes of
                                   three 16 MiB reference windows (disk start, LUKS header,
                                   first ciphertext), which catches a wrap at ANY modulus
capacity-probe.py sentinel MAPPER BTRFS_BYTES
                                   HO §4.5 G7 as written: random 4 KiB at every 1 GiB
                                   boundary of MAPPER beyond BTRFS_BYTES, fdatasync, then read
                                   back. WRITES TO THE DISK.
Read-only modes never write. Output: one line, "verdict=..." first.
"""
import hashlib, mmap, os, subprocess, sys, time

MiB, GiB = 1 << 20, 1 << 30
BLK = 4096


def opendev(path, write=False):
    return os.open(path, (os.O_RDWR if write else os.O_RDONLY) | os.O_DIRECT)


BUF = mmap.mmap(-1, 16 * MiB)


def pread(fd, off, n=BLK):
    """O_DIRECT read; returns bytes or None on error."""
    try:
        got = os.preadv(fd, [memoryview(BUF)[:n]], off)
        return bytes(BUF[:got]) if got == n else None
    except OSError:
        return None


def p4_geometry(disk):
    name = os.path.basename(disk)
    part = f"/sys/block/{name}/{name}4"
    if not os.path.exists(part):
        part = f"/sys/block/{name}/{name}p4"   # loop/nvme naming
    start = int(open(f"{part}/start").read()) * 512
    size = int(open(f"{part}/size").read()) * 512
    dsize = int(open(f"/sys/block/{name}/size").read()) * 512
    return start, start + size, dsize


def trivial(b):
    return b.count(0) == len(b) or b.count(255) == len(b)


def design(disk):
    P4, E, D = p4_geometry(disk)
    fd = opendev(disk)
    refs = {}
    for r in (0, P4, P4 + 16 * MiB):
        refs[r] = pread(fd, r)
    reads = 0
    g = (E + 256 * MiB - 1) // (256 * MiB) * (256 * MiB)
    while g < D:
        for r, ref in refs.items():
            if g + r + BLK > D:
                continue
            b = pread(fd, g + r); reads += 1
            if b is None or b == ref:
                return f"verdict=counterfeit why={'read-error' if b is None else 'wrap'} at={g + r} ref={r} reads={reads}"
        g += 256 * MiB
    blank = True
    o = E
    while o + BLK <= D:
        b = pread(fd, o); reads += 1
        if b is None:
            return f"verdict=counterfeit why=read-error at={o} reads={reads}"
        if not trivial(b):
            blank = False
        o += 16 * MiB
    return f"verdict=ok tail={'blank' if blank else 'dirty'} reads={reads} P4={P4} E={E} D={D}"


def stride(disk, S=16 * MiB):
    P4, E, D = p4_geometry(disk)
    fd = opendev(disk)
    ref = {}
    for w in (0, P4, P4 + 16 * MiB):
        if pread(fd, w, S) is None:
            return f"verdict=counterfeit why=read-error at={w}"
        data = bytes(BUF[:S])
        for i in range(0, S, 512):
            s = data[i:i + 512]
            if not trivial(s):
                ref.setdefault(hashlib.blake2b(s, digest_size=16).digest(), w + i)
    reads = 0
    blank = True
    o = E
    while o + BLK <= D:
        b = pread(fd, o); reads += 1
        if b is None:
            return f"verdict=counterfeit why=read-error at={o} reads={reads}"
        for i in range(0, BLK, 512):
            s = b[i:i + 512]
            if trivial(s):
                continue
            blank = False
            hit = ref.get(hashlib.blake2b(s, digest_size=16).digest())
            if hit is not None:
                return f"verdict=counterfeit why=alias at={o + i} same-as={hit} reads={reads}"
        o += S
    return f"verdict=ok tail={'blank' if blank else 'dirty'} reads={reads} refsectors={len(ref)}"


def sentinel(mapper, btrfs_bytes):
    fd = opendev(mapper, write=True)
    size = int(subprocess.check_output(["blockdev", "--getsize64", mapper]))
    offs = list(range((btrfs_bytes + GiB - 1) // GiB * GiB, size - BLK + 1, GiB))
    pats = {}
    for o in offs:
        p = os.urandom(BLK)
        BUF[:BLK] = p
        os.pwritev(fd, [memoryview(BUF)[:BLK]], o)
        os.fdatasync(fd)
        pats[o] = p
    bad = [o for o in offs if pread(fd, o) != pats[o]]
    if bad:
        return f"verdict=counterfeit why=sentinel-mismatch count={len(bad)} first={bad[0]} written={len(offs)}"
    return f"verdict=ok written={len(offs)} offsets={offs[:1]}..{offs[-1:]}"


if __name__ == "__main__":
    t = time.monotonic()
    mode = sys.argv[1]
    if mode == "design":
        out = design(sys.argv[2])
    elif mode == "stride":
        out = stride(sys.argv[2])
    elif mode == "sentinel":
        out = sentinel(sys.argv[2], int(sys.argv[3]))
    else:
        sys.exit(__doc__)
    print(f"{out} secs={time.monotonic() - t:.1f}")
