"""Flint: the small set of things Flint does with the stick's encryption.

Used by unlock-sync, unlock-helper and first setup (flint-setupd). One place,
so there is one way to add a key, one way to remove a key, and one lock.

Rules every function here keeps:
  * A password never appears in a command line, in the environment, in a log or
    in a file. cryptsetup reads it from a pipe.
  * A keyslot is only removed after a different keyslot was opened, just now,
    with a key we have in hand (kill_slot). So no function here can remove the
    last way into the stick.
  * Files are replaced whole: written next to the old one, flushed to the
    stick, then renamed over it (write_file).
"""
import contextlib
import ctypes
import ctypes.util
import fcntl
import json
import os
import pwd
import re
import shlex
import subprocess
import sys
import tempfile
import time

# Paths, in one object so the checks (tools/test/checks) can point them at a
# scratch folder and a scratch disk.
class Paths:
    params = "/usr/lib/flint/luks-params"
    own_disk = "/usr/lib/flint/own-disk"
    # Only root can enter this folder (flint-boot's boot-lib.sh says why).
    lock = "/run/flint/locks/luks"
    backup_lock = "/run/flint/locks/backup"
    state_dir = "/var/lib/flint"
    run_dir = "/run/flint"
    keyslots = "/var/lib/flint/keyslots.json"
    hooks = "/usr/lib/flint/keyslots-changed.d"
    device = None          # set only by the checks; normally found by own-disk


class LuksError(Exception):
    """cryptsetup refused or failed. The text never contains a password."""


class Busy(Exception):
    """Something else is changing the keys right now (or a backup is running)."""


def log(text):
    """To the journal (these programs run as services)."""
    print(text, file=sys.stderr, flush=True)


# --- Files ---------------------------------------------------------------------

def fsync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_file(path, data, mode=0o644, uid=0, gid=0):
    """Replace a file in one step: a power cut leaves the old or the new one."""
    if isinstance(data, str):
        data = data.encode()
    folder = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(prefix="." + os.path.basename(path) + ".", dir=folder)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            os.fchmod(f.fileno(), mode)
            if os.geteuid() == 0:
                os.fchown(f.fileno(), uid, gid)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    fsync_dir(folder)


def remove_file(path):
    """Remove a file if it's there, and make sure that reached the stick."""
    try:
        os.unlink(path)
    except FileNotFoundError:
        return
    fsync_dir(os.path.dirname(path))


def rename_file(old, new):
    os.replace(old, new)
    fsync_dir(os.path.dirname(new))


def read_json(path):
    """The file's contents, or None if it's missing or not valid."""
    try:
        with open(path, encoding="utf-8") as f:
            value = json.load(f)
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def write_json(path, value, mode=0o600):
    write_file(path, json.dumps(value, indent=1, sort_keys=True) + "\n", mode)


def set_flag(name, text=""):
    """A marker in /run/flint (gone after a restart). Never anything secret."""
    os.makedirs(Paths.run_dir, mode=0o755, exist_ok=True)
    write_file(os.path.join(Paths.run_dir, name), text, 0o644)


def clear_flag(name):
    with contextlib.suppress(FileNotFoundError):
        os.unlink(os.path.join(Paths.run_dir, name))


def has_flag(name):
    return os.path.exists(os.path.join(Paths.run_dir, name))


# --- Running cryptsetup ----------------------------------------------------------

class Secret:
    """A password or key to hand to a command through a pipe.

    In the command's arguments it becomes /proc/self/fd/N."""

    def __init__(self, value):
        self.value = bytes(value)
        if not 0 < len(self.value) <= 8192:
            raise ValueError("a key must have 1 to 8192 bytes")


def run(args, timeout=None, ok=(0,)):
    """Run a command whose arguments may include Secret objects.

    Returns the finished process (exit status, output). Raises LuksError if
    the exit status isn't in `ok`."""
    argv, fds = [], []
    try:
        for a in args:
            if isinstance(a, Secret):
                r, w = os.pipe()
                fds.append(r)
                try:
                    # At most 8 KiB, so it always fits into the pipe at once.
                    os.write(w, a.value)
                finally:
                    os.close(w)
                argv.append(f"/proc/self/fd/{r}")
            else:
                argv.append(str(a))
        done = subprocess.run(
            argv, pass_fds=fds, stdin=subprocess.DEVNULL, capture_output=True,
            timeout=timeout, env=clean_env(), errors="replace", text=True)
    except subprocess.TimeoutExpired as e:
        raise LuksError(f"{argv[0]} {argv[1] if len(argv) > 1 else ''}: took too long") from e
    except FileNotFoundError as e:
        raise LuksError(f"{argv[0]} is not installed") from e
    finally:
        for r in fds:
            os.close(r)
    if done.returncode not in ok:
        why = [line for line in (done.stderr or done.stdout).strip().splitlines()
               if "dmesg(1)" not in line]       # (mount's last line, after the real reason)
        raise LuksError(f"{os.path.basename(argv[0])} {argv[1] if len(argv) > 1 else ''} failed "
                        f"(status {done.returncode}): {why[-1] if why else 'no reason given'}")
    return done


def clean_env():
    """English output, and nothing inherited that could change a command."""
    return {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8", "HOME": "/root"}


def params(name="FLINT_PBKDF_ARGS"):
    """The key-stretching arguments from /usr/lib/flint/luks-params."""
    with open(Paths.params, encoding="utf-8") as f:
        for line in f:
            if line.startswith(name + "="):
                value = shlex.split(line.split("=", 1)[1])
                return shlex.split(value[0])
    raise LuksError(f"{Paths.params} has no {name}")


# --- The stick's encrypted partition -----------------------------------------------

def device():
    """Partition 4 of the stick Flint is running from (never found by UUID)."""
    if Paths.device:
        return Paths.device
    return run([Paths.own_disk, "--part", "4", "--ignore-boot"], timeout=60).stdout.strip()


def header(dev):
    """The encryption header, as the dictionary cryptsetup keeps in it."""
    out = run(["cryptsetup", "luksDump", "--dump-json-metadata", dev], timeout=120).stdout
    try:
        return json.loads(out)
    except ValueError as e:
        raise LuksError("can't read the encryption header") from e


def luks_uuid(dev):
    return run(["cryptsetup", "luksUUID", dev], timeout=60).stdout.strip()


def slots(hdr):
    """Numbers of the keyslots that hold a key (not a re-encryption's own)."""
    return sorted(int(n) for n, s in hdr.get("keyslots", {}).items() if s.get("type") == "luks2")


def free_slot(hdr):
    """The lowest unused keyslot number (LUKS2 has 32)."""
    used = {int(n) for n in hdr.get("keyslots", {})}
    for n in range(32):
        if n not in used:
            return n
    raise LuksError("every keyslot is in use")


def opens(dev, slot, key):
    """Does this key open this keyslot? (A wrong key is False, trouble raises.)"""
    done = run(["cryptsetup", "open", "--test-passphrase", "--key-slot", slot,
                "--key-file", Secret(key), dev], timeout=300, ok=(0, 2))
    return done.returncode == 0


def which_slot(dev, key, candidates):
    """The first of these keyslots the key opens, or None."""
    present = slots(header(dev))
    for n in candidates:
        if n in present and opens(dev, n, key):
            return n
    return None


def add_slot(dev, slot, new, key, key_slot=None, random_key=False):
    """Add `new` as keyslot `slot`, opening the header with `key`. Tested."""
    args = ["cryptsetup", "luksAddKey", "--batch-mode",
            *params("FLINT_RANDOM_KEY_PBKDF_ARGS" if random_key else "FLINT_PBKDF_ARGS")]
    if key_slot is not None:
        args += ["--key-slot", key_slot]
    args += ["--new-key-slot", slot, "--key-file", Secret(key),
             "--new-keyfile", Secret(new), dev]
    run(args, timeout=600)
    if not opens(dev, slot, new):
        raise LuksError(f"keyslot {slot} was added but doesn't open")


def kill_slot(dev, slot, keep, key):
    """Remove keyslot `slot`. `key` must open keyslot `keep`, which stays.

    Does nothing if `slot` is already gone, so it can be repeated."""
    if slot == keep:
        raise LuksError(f"refusing to remove keyslot {slot}, the one that must stay")
    present = slots(header(dev))
    if slot not in present:
        return
    if keep not in present or not opens(dev, keep, key):
        raise LuksError(f"refusing to remove keyslot {slot}: keyslot {keep} doesn't open")
    # Without --batch-mode cryptsetup checks by itself, once more, that the key
    # opens one of the keyslots that stay.
    run(["cryptsetup", "luksKillSlot", "--key-file", Secret(key), dev, slot], timeout=600)
    if slot in slots(header(dev)):
        raise LuksError(f"keyslot {slot} is still there")


def set_priority(dev, slot, priority):
    """`prefer` = tried first at start-up. Needs no key."""
    run(["cryptsetup", "config", "--priority", priority, "--key-slot", slot, dev], timeout=120)


# --- One change at a time -----------------------------------------------------------

@contextlib.contextmanager
def luks_lock(wait=60):
    """Hold the lock that every Flint program takes before touching a keyslot."""
    fd = open_lock(Paths.lock)
    try:
        take_flock(fd, wait)
        yield
    finally:
        os.close(fd)


@contextlib.contextmanager
def no_backup_running():
    """Keep Back up Flint from starting, or raise Busy if one is running."""
    fd = open_lock(Paths.backup_lock)
    try:
        take_flock(fd, 0)
        yield
    finally:
        os.close(fd)


def open_lock(path):
    """The file of a lock, in a folder that only root can enter."""
    folder = os.path.dirname(path)
    if not os.path.isdir(os.path.dirname(folder)):
        os.makedirs(os.path.dirname(folder), exist_ok=True)
        os.chmod(os.path.dirname(folder), 0o755)        # /run/flint: everyone may read notices there
    os.makedirs(folder, mode=0o700, exist_ok=True)
    return os.open(path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)


def take_flock(fd, wait):
    end = time.monotonic() + wait
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if time.monotonic() >= end:
                raise Busy() from None
            time.sleep(0.2)


def run_hooks(event):
    """Tell whoever keeps a copy of the header that the keys changed."""
    try:
        names = sorted(os.listdir(Paths.hooks))
    except FileNotFoundError:
        return
    for name in names:
        path = os.path.join(Paths.hooks, name)
        if not (os.path.isfile(path) and os.access(path, os.X_OK)):
            continue
        try:
            run([path, event], timeout=120)
        except (LuksError, OSError) as e:
            log(f"keyslots-changed.d/{name}: {e}")


# --- keyslots.json: which keyslot holds what ------------------------------------------
#
# { "device": "<LUKS UUID>", "password": 1, "recovery": null or 2,
#   "pairing": [], "pending": null or {"old": 1, "new": 3}, "generation": 3,
#   "recovery_confirmed": true, "discard": [], "recovery_generation": 2 }
#
# "discard": keyslots being made or removed. If power fails in between, they
# are removed at the next start (unlock-sync).
# "generation" counts password changes, "recovery_generation" recovery keys made,
# replaced or removed (0 in a list from before they were counted). Back up Flint
# compares it with what each spare got at its last backup.

def new_keyslots(uuid, password_slot):
    return {"device": uuid, "password": password_slot, "recovery": None, "pairing": [],
            "pending": None, "generation": 1, "recovery_confirmed": True, "discard": [],
            "recovery_generation": 0}


def read_keyslots():
    """keyslots.json with every field present, or None if there's no valid one."""
    ks = read_json(Paths.keyslots)
    if ks is None or not isinstance(ks.get("password"), int):
        return None
    for name, default in (("device", ""), ("recovery", None), ("pairing", []), ("pending", None),
                          ("generation", 1), ("recovery_confirmed", True), ("discard", []),
                          ("recovery_generation", 0)):
        ks.setdefault(name, default)
    count = ks["recovery_generation"]
    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
        ks["recovery_generation"] = 0
    return ks


def write_keyslots(ks):
    write_json(Paths.keyslots, ks)


def keyslots_match(ks, dev, hdr, extra=()):
    """Does keyslots.json describe this header? Returns "" or what's wrong.

    `extra`: keyslots an unfinished password change may have added."""
    if ks["device"] != luks_uuid(dev):
        return "keyslots.json is about another stick"
    present = set(slots(hdr))
    pending = ks["pending"] or {}
    allowed = {ks["password"], *ks["pairing"], *ks["discard"], *extra,
               *(v for v in pending.values() if isinstance(v, int))}
    if ks["recovery"] is not None:
        allowed.add(ks["recovery"])
        if ks["recovery"] not in present:
            return f"the recovery key's keyslot {ks['recovery']} is missing"
    if present - allowed:
        return f"unknown keyslot(s) {sorted(present - allowed)}"
    if ks["password"] not in present and not extra and not pending:
        return f"the password's keyslot {ks['password']} is missing"
    return ""


# --- The password typed at start-up (the kernel keyring) ---------------------------------

_libc = ctypes.CDLL(None, use_errno=True)
_libc.syscall.restype = ctypes.c_long
_SYS_KEYCTL = 250                       # x86-64
_KEYCTL_SEARCH, _KEYCTL_READ = 10, 11
_USER_KEYRING = -4                      # @u


def typed_password():
    """The password that was typed at this start, or None.

    systemd keeps it in root's keyring for 2.5 minutes after the last try
    (wrong tries first, the right one last). Only services with
    KeyringMode=shared can read it, so what counts is whether it can be read,
    not whether it's listed. Nothing in Flint ever removes it: it expires by
    itself, and first setup may need it after us (decision C13)."""
    key = _libc.syscall(_SYS_KEYCTL, _KEYCTL_SEARCH, ctypes.c_int(_USER_KEYRING),
                        b"user", b"cryptsetup", ctypes.c_int(0))
    if key < 0:
        return None
    size = _libc.syscall(_SYS_KEYCTL, _KEYCTL_READ, ctypes.c_int(key), None,
                         ctypes.c_size_t(0))
    if size <= 0:
        return None
    buf = ctypes.create_string_buffer(size)
    got = _libc.syscall(_SYS_KEYCTL, _KEYCTL_READ, ctypes.c_int(key), buf,
                        ctypes.c_size_t(size))
    if got <= 0:
        return None
    entries = [e for e in buf.raw[:min(got, size)].split(b"\0") if e]
    ctypes.memset(buf, 0, size)
    return entries[-1] if entries else None


def kernel_args():
    with open("/proc/cmdline", encoding="utf-8", errors="replace") as f:
        return f.read().split()


def started_with_key_file():
    """True if this start used a key file (the factory key), so nobody typed."""
    return any(a.startswith("rd.luks.key=") for a in kernel_args())


# --- The account's password ---------------------------------------------------------------

def account_hash(user):
    with open("/etc/shadow", encoding="utf-8", errors="replace") as f:
        for line in f:
            parts = line.rstrip("\n").split(":")
            if parts[0] == user and len(parts) > 1:
                return parts[1]
    return ""


def account_has_password(user, password):
    """Is this the account's password? (A fraction of a second, no header access.)"""
    stored = account_hash(user)
    if not stored.startswith("$"):
        return False
    lib = ctypes.CDLL(ctypes.util.find_library("crypt") or "libcrypt.so.1")
    lib.crypt.restype = ctypes.c_char_p
    lib.crypt.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
    if b"\0" in password:
        return False
    result = lib.crypt(password, stored.encode())
    return result is not None and result.decode(errors="replace") == stored


def set_account_password(user, password):
    """Give the account this password. Changes nothing if it already has it."""
    if account_has_password(user, password):
        return
    if b"\n" in password or b"\0" in password:
        raise LuksError("this password can't be an account password")
    done = subprocess.run(["/usr/sbin/chpasswd"], input=user.encode() + b":" + password + b"\n",
                          capture_output=True, env=clean_env(), timeout=60)
    if done.returncode != 0 or not account_has_password(user, password):
        raise LuksError(f"setting the account password failed (status {done.returncode})")
    # chpasswd replaces /etc/shadow in one step; make sure it's on the stick.
    fsync_dir("/etc")
    fd = os.open("/etc/shadow", os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def people():
    """The accounts of people (not of services) on this stick."""
    return [p for p in pwd.getpwall()
            if 1000 <= p.pw_uid < 60000 and not p.pw_shell.endswith(("nologin", "false"))]


def flint_user():
    """The one account first setup made, or "" (test images have no such file)."""
    try:
        with open(os.path.join(Paths.state_dir, "user"), encoding="utf-8") as f:
            name = f.read().strip()
        pwd.getpwnam(name)
    except (OSError, KeyError):
        return ""
    return name if re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", name) else ""
