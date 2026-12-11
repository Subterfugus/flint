#!/usr/bin/python3
"""W0.3: minimal keyctl through syscalls (the image has no keyutils).
keyring.py search|read|unlink   -- acts on %user:cryptsetup in @u (root's user keyring)
read prints the raw payload to stdout."""
import ctypes, os, sys
libc = ctypes.CDLL(None, use_errno=True)
SYS_keyctl = 250
KEYCTL_SEARCH, KEYCTL_READ, KEYCTL_UNLINK = 10, 11, 9
KEY_SPEC_USER_KEYRING = -4
libc.syscall.restype = ctypes.c_long
def kc(*a):
    r = libc.syscall(SYS_keyctl, *a)
    if r < 0:
        e = ctypes.get_errno(); raise OSError(e, os.strerror(e))
    return r
def search():
    return kc(KEYCTL_SEARCH, KEY_SPEC_USER_KEYRING, b"user", b"cryptsetup", 0)
cmd = sys.argv[1]
try:
    kid = search()
except OSError as e:
    print(f"none ({e.strerror})", file=sys.stderr); sys.exit(1)
if cmd == "search":
    print(kid)
elif cmd == "read":
    n = kc(KEYCTL_READ, kid, None, 0)
    buf = ctypes.create_string_buffer(n)
    kc(KEYCTL_READ, kid, buf, n)
    sys.stdout.buffer.write(buf.raw[:n])
elif cmd == "unlink":
    kc(KEYCTL_UNLINK, kid, KEY_SPEC_USER_KEYRING); print("unlinked")
