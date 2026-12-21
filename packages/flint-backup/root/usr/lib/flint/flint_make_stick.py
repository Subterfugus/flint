"""Flint: writing a new, blank Flint stick (Make a Flint stick, docs/decisions.md N11).

Runs as root, in flint-make-stickd. The window (/usr/bin/flint-make-stick)
downloads the release and hands it over through a pipe, byte by byte; this side
believes nothing the window says:

  * it checks the signed list itself (flint_release.checked), with Flint's own
    release key from the package, and refuses an older release than one this
    stick already knows (flint_release.too_old);
  * the stick must be one that Back up Flint could write to (flint_sticks: a USB
    stick or SD card, never the running stick or a disk of the PC, held by the
    kernel's diskseq). It is checked again right before every write;
  * nothing is erased before the download has really begun;
  * every part of the download is compared with the signed list when it ends, and
    the whole of it, and the unpacked image (its size and SHA-256). Writing starts
    before the last of these is known, so the image's first MiB (its partition
    tables and start-up code) is kept in memory and written only after everything
    matched. Until then the stick can't start a PC, and a cut leaves it that way;
  * when anything fails, the start and the end of the stick are wiped again, so it
    is clearly not a Flint stick; but never once the stick may have been swapped
    (unplugged, or changed while the PC slept): then nothing more is written;
  * at the end everything is read back from the stick itself, past every cache,
    and compared with the signed list, and so is a random block written behind the
    image (Marker). That catches sticks that are worn out or damaged, and fake ones
    that hold less than the image or write its end over its start. It is not the
    whole check for fake sticks: the new stick's own first setup looks at samples
    all over it before it grows Flint to fill it (capacity-probe, decision B9).

Sleep follows Back up Flint's rule (flint_sticks.Job): writing stops before the
PC sleeps, and after waking the stick must still hold the random block (Marker)
before anything more is written. A sleep before the first write, after the stick
was chosen, stops everything: nothing tells that stick from one swapped in
meanwhile. Every write goes straight to the stick (O_DIRECT), so nothing waits in
the PC's memory across a sleep to be written to whatever stick is there after it.
"""
import contextlib
import errno
import fcntl
import glob
import hashlib
import mmap
import os
import re
import select
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, "/usr/lib/flint")
import flint_luks as fl
import flint_release as fr
import flint_sticks as fs
from flint_luks import log
from flint_sticks import Cancelled, Problem

KiB, MiB, GiB = 1 << 10, 1 << 20, 1 << 30
HEAD = MiB                      # kept in memory until the end: partition tables, start-up code
BLOCK = 4 * MiB                 # one write
SYNC_EVERY = 64 * MiB           # onto the stick, so that the progress is honest
CHECK_EVERY = 256 * MiB         # the whole check of the stick (flint_sticks.Disk.check)
MIN_USE = 28_000_000_000        # "32 GB" on the pack: what Flint needs to be used
SECTOR = 512                    # the image's partition tables are made for 512-byte sectors
BLKFLSBUF = 0x1261
F_SETPIPE_SZ = 1031


class Paths:
    """Set by tests in their own process only; the service never changes them."""
    # zstd unpacks what came from the internet before its checksum is known: not as root.
    zstd = ["/usr/bin/setpriv", "--reuid=65534", "--regid=65534", "--clear-groups", "--inh-caps=-all",
            "--bounding-set=-all", "--no-new-privs", "--", "/usr/bin/zstd", "-dcq", "--no-progress"]
    dpkg_lock = "/var/lib/dpkg/lock-frontend"
    first_byte = 10 * 60        # seconds to wait for the download to begin
    quiet_for = 20 * 60         # seconds without a byte before giving up (the window retries meanwhile)


# (What became of the stick is said apart from these: Writer.run puts it in the
# problem's "left", and the window adds the words for it.)
DAMAGED = "Part of the download didn't match Flint's signed list, so Flint stopped. Try again later."
SHORT = "The download stopped before the end, so Flint stopped too. Try again when the connection is good."
BAD_STICK = ("The stick didn't give back what Flint wrote to it. It may be worn out, damaged or fake (some cheap "
             "sticks claim more space than they have). Use another stick.")
WRITE_FAILED = ("Flint couldn't write to the stick. It may be worn out, damaged or write-protected. Try another "
                "stick.")
UNPACK_FAILED = ("Flint couldn't unpack the download on this PC, so it stopped. The download itself was fine. "
                 "Restart the PC and try again.")
GONE = "The stick was unplugged or changed. Nothing more was written to it."
IN_USE = "Another program began to use the stick just now, so nothing was written to it. Close it, then try again."
SLEPT_BEFORE = ("The PC went to sleep before Flint began to write, so Flint can't be sure that the same stick is "
                "still plugged in. Nothing was written to it. Choose the stick again.")
SECTORS = ("This drive can't hold Flint: it divides its space into larger blocks than the Flint download is made "
           "for, so no PC could start Flint from it. Use another stick.")


def sectors_ok(disk):
    """Can a PC start the image from this drive? Its partition tables are made for
    512-byte sectors; on a drive with 4096-byte ones (some USB cases for SATA
    disks) neither the PC nor Linux would find them."""
    return disk.sector == SECTOR


def too_small(size, needed):
    words = (f"This stick is too small: the new Flint needs {fs.nice_size(needed)} just to be written, and this "
             f"stick holds {fs.nice_size(size)}.")
    if size < MIN_USE:
        words += " To use Flint, a stick of at least 32 GB is needed."
    return words


# --- Turns: a backup or an installation goes first ----------------------------------------------

def backup_running():
    """True if Back up Flint holds its lock (taken and let go at once, the way
    first-apps asks)."""
    try:
        fd = fl.open_lock(fl.Paths.backup_lock)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return False
    except OSError:
        return True
    finally:
        os.close(fd)


def locked(path):
    """Does someone hold a lock on this file (dpkg's)? Only asks; takes nothing."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
    except OSError:
        return False
    try:
        answer = fcntl.fcntl(fd, fcntl.F_GETLK, struct.pack("hh4xqqi4x", fcntl.F_RDLCK, 0, 0, 0, 0))
        return struct.unpack("hh4xqqi4x", answer)[0] != fcntl.F_UNLCK
    except OSError:
        return False
    finally:
        os.close(fd)


def busy():
    """"backup", "installing" or "": what Make a Flint stick waits for."""
    if backup_running():
        return "backup"
    if locked(Paths.dpkg_lock):
        return "installing"
    return ""


def wait_for_turn(job):
    while True:
        why = busy()
        if not why:
            return
        if job.stage_name != "waiting-" + why:
            job.stage("waiting-" + why)
        for _ in range(4):
            job.check()
            time.sleep(0.5)


def remember(version):
    """The newest release this stick has seen checked: never write an older one."""
    if version <= fr.newest_seen():
        return
    os.makedirs(os.path.dirname(fr.Places.seen), mode=0o755, exist_ok=True)
    fl.write_file(fr.Places.seen, version + "\n", 0o644)


# --- The sticks, as the window shows them --------------------------------------------------------

def volumes(disk):
    """The names of all the parts on a stick, in order ("" for a part without a
    name), as udev read them from the stick. A stick without partitions but with
    a file system is one part."""
    found = []
    for path in glob.glob(disk.sys + "/*/partition"):
        folder = os.path.dirname(path)
        known = fs.udev_values(folder)
        # (The container of an old-style table's extra partitions is not a part.)
        if known.get("ID_PART_ENTRY_TYPE", "").lower() in ("0x5", "0xf", "0x85"):
            continue
        number = int(fs.read_text(path, "0") or 0)
        found.append((number, fs.unescape(known.get("ID_FS_LABEL_ENC", "") or known.get("ID_FS_LABEL", ""))))
    if not found:
        known = fs.udev_values(disk.sys)
        if known.get("ID_FS_USAGE"):
            found.append((0, fs.unescape(known.get("ID_FS_LABEL_ENC", "") or known.get("ID_FS_LABEL", ""))))
    return [name for _, name in sorted(found)]


def parts_words(names):
    """“BACKUP”, “PHOTOS” and a part without a name"""
    named = [f"“{n}”" for n in names if n]
    unnamed = len(names) - len(named)
    if unnamed:
        named.append("a part without a name" if unnamed == 1 else f"{unnamed} parts without a name")
    if not named:
        return ""
    return named[0] if len(named) == 1 else ", ".join(named[:-1]) + " and " + named[-1]


def describe(disk, names):
    """Everything the person can see of a stick, outside and in Files: the names of
    all its parts, the make and model, the size. Two sticks described alike can't
    be told apart, and then nothing is written (first-use review, finding 1)."""
    kind = "SD card" if "mmcblk" in disk.name else "USB stick"
    model = disk.model if disk.model not in ("SD card", "USB stick") else ""
    what = f"{model + ', ' if model else ''}{fs.nice_size(disk.size)} {kind}"
    on = parts_words(names) or "Empty"
    return f"{on[0].upper()}{on[1:]} – {what}"


# --- The stick being written ---------------------------------------------------------------------

class Target:
    """The chosen stick (a flint_sticks.Disk), opened for writing and for reading
    back past every cache.

    Both go straight to the stick (O_DIRECT): when a write returns, it is on the
    stick (or in its own cache, which fdatasync empties), never waiting in the PC's
    memory. So nothing meant for this stick can be written after a sleep to
    another stick swapped in meanwhile (review S2)."""
    # O_EXCL: nobody can mount any part of it while Flint writes.
    WRITE = os.O_WRONLY | os.O_EXCL | os.O_DIRECT | os.O_CLOEXEC
    READ = os.O_RDONLY | os.O_DIRECT | os.O_CLOEXEC

    def __init__(self, disk):
        self.disk = disk
        self.size = disk.size
        self.sector = max(SECTOR, disk.sector)
        self.fd = self.reader = None
        self.bounce = None              # page-aligned, as O_DIRECT needs

    def check(self):
        """The whole check: still the chosen stick, still one Flint may write to."""
        self.disk.check(free=self.fd is None)

    def ours(self, fd):
        st = os.fstat(fd)
        buf = bytearray(8)
        fcntl.ioctl(fd, fs.BLKGETDISKSEQ, buf)
        if (not stat.S_ISBLK(st.st_mode) or f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}" != self.disk.dev
                or struct.unpack("=Q", buf)[0] != int(self.disk.seq)):
            raise Problem("gone", GONE)

    def open(self):
        self.check()
        try:
            self.fd = os.open(self.disk.path, self.WRITE)
            self.ours(self.fd)
            self.reader = os.open(self.disk.path, self.READ)
            self.ours(self.reader)
        except BaseException as e:
            self.close()
            if isinstance(e, OSError) and e.errno == errno.EBUSY:
                raise Problem("in-use", IN_USE) from None
            raise

    def quick(self):
        """Before every write: is the stick we hold still the one with that number?
        (Only asks the kernel, so it can be asked often.)"""
        if fs.read_text(self.disk.sys + "/diskseq") != self.disk.seq:
            raise Problem("gone", GONE)
        if self.fd is None:
            return
        try:
            self.ours(self.fd)
        except OSError:
            raise Problem("gone", GONE) from None

    def still(self):
        try:
            self.quick()
            return True
        except Problem:
            return False

    def write(self, offset, data):
        """Straight onto the stick: whole sectors, through a page-aligned buffer."""
        view = memoryview(data).cast("B")
        if offset % self.sector or len(view) % self.sector:
            raise OSError(errno.EINVAL, "not whole sectors")
        if self.bounce is None:
            self.bounce = mmap.mmap(-1, BLOCK)
        while len(view):
            n = min(len(view), len(self.bounce))
            self.bounce[:n] = view[:n]
            done = 0
            with memoryview(self.bounce) as aligned:
                while done < n:
                    k = os.pwrite(self.fd, aligned[done:n], offset + done)
                    if k <= 0:
                        raise OSError(errno.EIO, "nothing was written")
                    done += k
            offset, view = offset + n, view[n:]

    def flush(self):
        """Onto the stick, and the kernel's copies of it dropped."""
        os.fdatasync(self.fd)
        with contextlib.suppress(OSError):
            fcntl.ioctl(self.fd, BLKFLSBUF)

    def read_into(self, offset, buf, length):
        """Read from the stick itself (O_DIRECT); buf is page-aligned (mmap)."""
        with memoryview(buf) as view:
            return os.preadv(self.reader, [view[:length]], offset)

    def close(self):
        for name in ("reader", "fd"):
            fd = getattr(self, name)
            if fd is not None:
                setattr(self, name, None)
                with contextlib.suppress(OSError):
                    os.close(fd)
        if self.bounce is not None:
            self.bounce.close()
            self.bounce = None

    def power_off(self):
        """True: switched off, safe to pull."""
        try:
            return fs.switch_off(self.disk)
        except (OSError, Problem, fl.LuksError) as e:
            log(f"make-stick: {e}")
            return False


class Marker:
    """Recognises the stick after sleep (flint_sticks.Job's watch): a random block
    written behind where the image goes, read back past every cache. A stick
    swapped in while the PC slept doesn't have it. Without room for it (a stick
    exactly as big as the image), a sleep always stops the writing."""

    def __init__(self, target, at):
        self.target, self.disk, self.at = target, target.disk, at
        self.value = os.urandom(4096) if at is not None else None
        self.mounts = []
        self.unsure = False             # a write may have been under way when the PC slept

    def same(self):
        if self.value is None or self.unsure:
            return False
        buf = mmap.mmap(-1, 4096)
        try:
            return self.target.still() and self.target.read_into(self.at, buf, 4096) == 4096 \
                and bytes(buf) == self.value
        except OSError:
            return False
        finally:
            buf.close()

    def freeze(self, sure=True):
        """Before sleep. sure=False: a write didn't end in time (flint_sticks.Job.
        before_sleep), so after waking Flint can't vouch for the stick, whatever
        it holds: the work stops there (same() and thaw() say no)."""
        if not sure:
            self.unsure = True
        with contextlib.suppress(OSError):
            self.target.flush()

    def thaw(self):
        end = time.monotonic() + 25
        while not self.unsure and time.monotonic() < end:
            if self.same():
                return True
            if not os.path.isdir(self.disk.sys):
                break
            time.sleep(1)               # it may need a moment to wake up
        self.let_go()
        return False

    def let_go(self):
        if hasattr(self.disk, "sys") and hasattr(self.disk, "seq"):
            fs.Watch.let_go(self)


# --- Writing --------------------------------------------------------------------------------------

class _Stop(Exception):
    """The thread that unpacks has stopped; the one that reads the download follows."""


class Writer:
    def __init__(self, job, target, manifest, source):
        self.job, self.target, self.m, self.source = job, target, manifest, source
        self.failure = None             # what the thread that reads the download found
        self.stopping = False
        self.touched = False            # has anything been written to the stick?
        self.head_written = False       # is all of the image on it (its first MiB last)?
        self.download_ok = False        # did the whole download match the signed list?
        self.consumed = 0               # bytes of the download taken in

    def run(self):
        m, t, job = self.m, self.target, self.job
        if t.size < m.img_bytes:
            raise Problem("too-small", too_small(t.size, m.img_bytes))
        if not sectors_ok(t):
            raise Problem("sectors", SECTORS)
        self.wait_for_first_byte()
        job.stage("prepare")
        try:
            t.open()
            marker = Marker(t, t.size - HEAD if t.size - HEAD >= m.img_bytes else None)
            with job.step():
                # Slept since the stick was chosen? Then the stick in the slot may be
                # another one, and nothing could tell (review S1). (Job counts every
                # sleep while it lives: after_wake, and check() for one it wasn't told of.)
                if job.slept:
                    raise Problem("slept", SLEPT_BEFORE)
                t.check()
                self.touched = True
                self.wipe_places()
                if marker.value is not None:
                    t.write(marker.at, marker.value)
                t.flush()
                job.watch = marker      # (from here on, a sleep is checked against it)
            job.stage("write", m.zst_bytes)
            self.stream()
            job.stage("finish")
            with job.step():
                t.check()
                t.write(0, self.head)
                t.flush()
                self.head_written = True
            job.stage("verify", m.img_bytes)
            self.read_back()
            self.finish(marker)
        except BaseException as e:
            job.watch = None
            problem = e
            if isinstance(e, OSError):
                log(f"make-stick: {e}")
                problem = Problem("gone", GONE) if not t.still() else Problem("write-failed", WRITE_FAILED)
            swapped = isinstance(problem, Problem) and problem.code in ("gone", "slept")
            wiped = False
            if self.touched and not swapped:
                wiped = self.wipe()
            # What became of the stick, for the window's words.
            with contextlib.suppress(AttributeError):
                problem.left = ("untouched" if not self.touched else "wiped" if wiped
                                else "unchecked" if self.head_written else "unusable")
            if problem is not e:
                raise problem from None
            raise
        finally:
            t.close()
        job.stage_name, job.done, job.total, job.eta = "power-off", 0, 0, None
        return {"version": m.version, "switched_off": t.power_off()}

    def finish(self, marker):
        """Everything is on the stick and was read back. From here on finishing is
        quicker and safer than stopping: Cancel says "it's finishing"."""
        job, t = self.job, self.target
        job.check()
        with job.lock:
            if job.cancelled:
                raise Cancelled()
            job.no_cancel = True
        with job.step():
            t.quick()
            # The random block behind the image must still be there: a fake stick
            # that writes its end over its start would have put the image over it.
            if marker.value is not None and not marker.same():
                raise Problem("bad-stick", BAD_STICK)
            job.watch = None
            if marker.value is not None:
                t.write(marker.at, bytes(4096))
            t.flush()

    def wait_for_first_byte(self):
        """Nothing is erased before the download has really begun."""
        end = time.monotonic() + Paths.first_byte
        poll = select.poll()
        poll.register(self.source, select.POLLIN | select.POLLHUP)
        while True:
            self.job.check()
            events = poll.poll(1000)
            if any(e & select.POLLIN for _, e in events):
                return
            if events or time.monotonic() > end:
                raise Problem("no-download", "The download didn't begin, so nothing was written to the stick.")

    def wipe_places(self):
        """Zero the stick's start, the end of where the image goes (its spare
        partition table) and the stick's end: no partition table, no start-up code."""
        t, zeros = self.target, bytes(HEAD)
        for at in sorted({0, max(0, self.m.img_bytes - HEAD), max(0, t.size - HEAD)}):
            t.write(at, zeros[:min(HEAD, t.size - at)])

    def wipe(self):
        """After a failure: make the half-written stick unstartable and clearly not a
        Flint stick. Only if it is certainly still the chosen one. True: done."""
        t = self.target
        try:
            t.quick()
            t.check()
            self.wipe_places()
            t.flush()
            log("make-stick: the stick's start and end were wiped")
            return True
        except (Problem, OSError, fl.LuksError) as e:
            log(f"make-stick: the stick wasn't wiped: {e}")
            return False

    def take(self, n):
        """Up to n bytes of the download, as soon as there are some."""
        idle_since = time.monotonic()
        while True:
            if self.stopping:
                raise _Stop()
            self.job.check()
            ready, _, _ = select.select([self.source], [], [], 1.0)
            if ready:
                block = os.read(self.source, n)
                if not block:
                    raise Problem("short", SHORT)
                return block
            if time.monotonic() - idle_since > Paths.quiet_for:
                raise Problem("short", SHORT)

    def feed(self, p):
        """The download, part by part, compared with the signed list, into zstd."""
        whole = hashlib.sha256()
        try:
            for _name, size, want in self.m.parts:
                part, left = hashlib.sha256(), size
                while left:
                    block = self.take(min(left, MiB))
                    part.update(block)
                    whole.update(block)
                    p.stdin.write(block)
                    left -= len(block)
                    self.consumed += len(block)
                    self.job.progress(self.consumed)
                if part.hexdigest() != want:
                    raise Problem("damaged", DAMAGED)
            if whole.hexdigest() != self.m.zst_sha256:
                raise Problem("damaged", DAMAGED)
            self.download_ok = True
            p.stdin.close()
        except (BrokenPipeError, ValueError, _Stop):
            pass                        # zstd ended, or the other thread stopped: it says why
        except (Problem, Cancelled) as e:
            self.failure = e
            self.job.signal(p, 15)
        except Exception as e:          # (or the other thread would wait)
            log(f"make-stick: reading the download: {type(e).__name__}: {e}")
            self.failure = Problem("short", SHORT)
            self.job.signal(p, 15)

    def stream(self):
        with tempfile.TemporaryFile() as errors:        # (what zstd says, if it fails)
            self.unpack(errors)

    def unpack(self, errors):
        m, t, job = self.m, self.target, self.job
        p = job.start(Paths.zstd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors)
        with contextlib.suppress(OSError):       # (a bigger pipe: the stick waits less for zstd)
            fcntl.fcntl(p.stdout.fileno(), F_SETPIPE_SZ, MiB)
        feeder = threading.Thread(target=self.feed, args=(p,), daemon=True)
        feeder.start()
        image, self.head = hashlib.sha256(), bytearray()
        at = synced = checked = 0
        buf = bytearray(BLOCK)
        try:
            while True:
                n = 0
                while n < BLOCK:
                    got = p.stdout.readinto(memoryview(buf)[n:])
                    if not got:
                        break
                    n += got
                if self.failure:
                    raise self.failure
                job.check()
                if not n:
                    break
                if at + n > m.img_bytes:
                    raise Problem("damaged", DAMAGED)
                if n % SECTOR:          # (only at the end; img_bytes is whole sectors)
                    break               # (not written; zstd's status and the size say why)
                data = memoryview(buf)[:n]
                image.update(data)
                offset = at
                if at < HEAD:
                    keep = min(n, HEAD - at)
                    self.head += data[:keep]
                    data, offset = data[keep:], HEAD
                if len(data):
                    if offset - checked >= CHECK_EVERY:
                        with job.step():
                            t.check()
                        checked = offset
                    with job.step():
                        t.quick()
                        t.write(offset, data)
                at += n
                if at - synced >= SYNC_EVERY:
                    with job.step():
                        t.flush()
                    synced = at
            p.wait()
        finally:
            self.stopping = True
            job.stop(p)
            feeder.join()
            for pipe in (p.stdin, p.stdout):
                with contextlib.suppress(OSError, ValueError):
                    pipe.close()
        if self.failure:
            raise self.failure
        job.check()
        if p.returncode != 0:
            errors.seek(0)
            said = errors.read(4096).decode("utf-8", "replace").strip()
            log(f"make-stick: zstd ended with status {p.returncode}: {said[-300:]}")
            # zstd found the download damaged; or it couldn't run at all (then the
            # download isn't to blame).
            if p.returncode > 0 and ZSTD_DAMAGED.search(said):
                raise Problem("damaged", DAMAGED)
            raise Problem("unpack-failed", UNPACK_FAILED)
        if at != m.img_bytes or image.hexdigest() != m.img_sha256:
            raise Problem("damaged", DAMAGED)
        with job.step():
            t.flush()

    def read_back(self):
        """Everything written, read back from the stick itself and compared with
        the signed list."""
        m, t, job = self.m, self.target, self.job
        with job.step():
            t.check()
        image, at = hashlib.sha256(), 0
        buf = mmap.mmap(-1, BLOCK)
        try:
            while at < m.img_bytes:
                want = min(BLOCK, m.img_bytes - at)
                length = -(-want // t.sector) * t.sector
                with job.step():
                    t.quick()
                    n = t.read_into(at, buf, length)
                if n < want:
                    raise Problem("bad-stick", BAD_STICK)
                image.update(memoryview(buf)[:want])
                at += want
                job.progress(at)
        finally:
            buf.close()
        if image.hexdigest() != m.img_sha256:
            raise Problem("bad-stick", BAD_STICK)


ZSTD_DAMAGED = re.compile(r"Decoding error|unsupported format|premature end|orrupt|checksum|Unknown frame", re.I)


def make(job, target, raw, signature, source):
    """Everything the service does once the person said yes and typed the password.
    raw, signature: the release's list, as the window downloaded it; source: the
    pipe with the download. Returns {"version", "switched_off"}; raises Problem."""
    try:
        manifest = fr.checked(raw, signature)
    except fr.Refused as e:
        raise Problem(e.code, str(e)) from None
    why = fr.too_old(manifest.version)
    if why:
        raise Problem("older", why)
    remember(manifest.version)
    if target.size < manifest.img_bytes:
        raise Problem("too-small", too_small(target.size, manifest.img_bytes))
    if not sectors_ok(target):
        raise Problem("sectors", SECTORS)
    wait_for_turn(job)
    return Writer(job, target, manifest, source).run()
