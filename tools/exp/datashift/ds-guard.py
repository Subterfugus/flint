#!/usr/bin/env python3
"""W0.8 prototype: what the initramfs would have to do around
`cryptsetup reencrypt --encrypt --init-only --reduce-device-size 32M`, because
that step overwrites the head of the plain root (RESULTS.md item 2).

  ds-guard.py state   DEV KEYFILE   -> plain | luks | restore | broken   (read-only)
  ds-guard.py precopy DEV           copy the first 16 MiB to the last 16 MiB and flush
                                    (cryptsetup writes the same bytes there again, but
                                    doesn't flush before it overwrites the head)
  ds-guard.py restore DEV           put the saved first 16 MiB back, LUKS header last

States:
  plain    no LUKS header and an intact btrfs superblock: run (or rerun) --init-only
  luks     a LUKS2 header that the key opens: carry on
  restore  no usable header, but the saved copy is whole and the data pass never
           began (the 16 MiB in front of the copy, where its first write goes, are
           still zero): put the head back, then it is 'plain'
  broken   none of these
"""
import os, struct, subprocess, sys
M = 1 << 20; SH = 16 * M


def crc32c(b, _t=[]):
    if not _t:
        for i in range(256):
            c = i
            for _ in range(8): c = (c >> 1) ^ (0x82F63B78 if c & 1 else 0)
            _t.append(c)
    c = 0xFFFFFFFF
    for x in b: c = _t[(c ^ x) & 255] ^ (c >> 8)
    return c ^ 0xFFFFFFFF


def rd(fd, off, n):
    out = b""
    while len(out) < n:
        c = os.pread(fd, min(n - len(out), 4 * M), off + len(out))
        if not c: raise EOFError
        out += c
    return out


def super_ok(fd, at, size):   # btrfs superblock at `at`: magic, checksum, and it ends 32 MiB before the partition
    b = rd(fd, at, 4096)
    return (b[64:72] == b"_BHRfS_M" and struct.unpack_from("<Q", b, 0x30)[0] == 65536
            and struct.unpack_from("<I", b, 0)[0] == crc32c(b[32:])
            and struct.unpack_from("<Q", b, 0x70)[0] <= size - 32 * M)


def state(dev, key):
    fd = os.open(dev, os.O_RDONLY); size = os.lseek(fd, 0, 2)
    magic = [rd(fd, 0, 6) == b"LUKS\xba\xbe", rd(fd, 16384, 6) == b"SKUL\xba\xbe"]
    if not any(magic) and super_ok(fd, 65536, size): return "plain"
    if subprocess.run(["cryptsetup", "open", "--test-passphrase", "--key-file", key, dev],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0: return "luks"
    zero = not any(rd(fd, size - 2 * SH, SH))
    return "restore" if zero and super_ok(fd, size - SH + 65536, size) else "broken"


def copy(dev, src, dst, parts):
    fd = os.open(dev, os.O_RDWR)
    for a, b in parts:
        for o in range(a, b, M if b - a > M else b - a):
            os.pwrite(fd, rd(fd, src + o, min(M, b - o)), dst + o)
        os.fsync(fd)
    os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED); os.close(fd)


if __name__ == "__main__":
    verb, dev = sys.argv[1:3]
    fd = os.open(dev, os.O_RDONLY); size = os.lseek(fd, 0, 2); os.close(fd)
    if verb == "state": print(state(dev, sys.argv[3]))
    elif verb == "precopy": copy(dev, 0, size - SH, [(0, SH)])
    elif verb == "restore":   # both header copies last, so a cut restore is still 'restore'
        copy(dev, size - SH, 0, [(M, SH), (32768, M), (16384, 32768), (0, 16384)])
