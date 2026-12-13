"""Flint: which stick is which, and holding on to it.

Used by Back up Flint (flint_backup.py) and its rescue part (flint_rescue.py).
Design: docs/design/backup.md §5, §6.

Writing to the wrong stick would destroy someone's only copy of something, so
there is one rule everywhere: when anything is unclear, stop and write nothing.

  * Only a USB stick (or drive) or an SD card can be chosen. Never a disk of the
    PC, never the stick Flint is running from, never a drive that is in use.
  * A chosen stick is held by the number the kernel gave it when it was plugged
    in (diskseq). That number is never used again, so if it's unplugged, every
    path to it stops existing. Names like /dev/sdb are used only to look things
    up, and the result is compared with that number.
  * Disk.check() is called right before everything that writes to a whole stick.
  * During sleep, the kernel can't tell that a stick was swapped for another one
    of the same model with the same serial number (found in tools/exp/hardware).
    So before sleep all writing stops (Job.before_sleep), and after waking the
    stick's own contents are compared before anything is written again.
"""
import contextlib
import fcntl
import glob
import mmap
import os
import re
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zlib

sys.path.insert(0, "/usr/lib/flint")
import flint_luks as fl
from flint_luks import log

KiB, MiB, GiB = 1 << 10, 1 << 20, 1 << 30
BLKGETDISKSEQ = 0x80081280
TYPE_BIOS = "21686148-6449-6e6f-744e-656564454649"
TYPE_EFI = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"


class Paths:
    """In one object, so the checks (tools/test/checks) can use scratch folders."""
    work = "/run/flint/backup"          # where sticks are mounted; only we can look
    classify = "/usr/lib/flint/hostguard-classify"
    test_disks = set()                  # scratch disks of a check, e.g. {"loop7"}
    test_own = None                     # a scratch disk that plays the running stick


class Problem(Exception):
    """Something the user is told about. `code` names the kind of problem."""

    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


class Cancelled(Exception):
    """The user (or a shutdown) stopped the work."""


def read_text(path, default=""):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return default


def nice_size(n):
    """As printed on the pack: 64 GB, and 2.1 GB for small amounts."""
    gb = n / 1e9
    return f"{gb:.0f} GB" if gb >= 10 else f"{gb:.1f} GB" if gb >= 1 else f"{max(1, round(n / 1e6))} MB"


# --- The partition table, read directly --------------------------------------------------

class Partition:
    def __init__(self, number, name, start, size, type_, guid, label):
        self.number, self.name = number, name       # name: the kernel's, e.g. sdb4
        self.start, self.size = start, size         # bytes
        self.type, self.guid, self.label = type_, guid, label


def read_at(fd, offset, size):
    """Read past the page cache, so this is what the stick says right now."""
    start = offset // 4096 * 4096
    length = -(-(offset + size - start) // 4096) * 4096
    with mmap.mmap(-1, length) as buf:
        got = os.preadv(fd, [buf], start)
        if got < offset + size - start:
            raise OSError(5, "short read")
        return bytes(buf[offset - start:offset - start + size])


def read_gpt(path, sector):
    """(disk GUID, {number: (first byte, size, type, GUID, name)}) or None."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_DIRECT | os.O_CLOEXEC)
    except OSError:
        return None
    try:
        head = read_at(fd, sector, 92)
        if head[:8] != b"EFI PART":
            return None
        size, crc = struct.unpack("<II", head[12:20])
        if not 92 <= size <= sector:
            return None
        whole = bytearray(read_at(fd, sector, size))
        whole[16:20] = b"\0\0\0\0"
        if zlib.crc32(whole) != crc:
            return None
        where, count, width, table_crc = struct.unpack("<QIII", head[72:92])
        if width < 128 or count > 1024:
            return None
        table = read_at(fd, where * sector, count * width)
        if zlib.crc32(table) != table_crc:
            return None
    except (OSError, struct.error):
        return None
    finally:
        os.close(fd)
    parts = {}
    for i in range(count):
        e = table[i * width:(i + 1) * width]
        if e[:16] == b"\0" * 16:
            continue
        first, last = struct.unpack("<QQ", e[32:48])
        parts[i + 1] = (first * sector, (last - first + 1) * sector,
                        str(uuid.UUID(bytes_le=e[:16])), str(uuid.UUID(bytes_le=e[16:32])),
                        e[56:128].decode("utf-16-le", "replace").rstrip("\0"))
    return str(uuid.UUID(bytes_le=head[56:72])), parts


def low_probe(dev):
    """What is on this device, read from the device itself (blkid -p)."""
    done = fl.run(["blkid", "-p", "-o", "export", dev], timeout=60, ok=(0, 2, 8))
    return dict(line.split("=", 1) for line in done.stdout.splitlines() if "=" in line)


def udev_values(sysdir):
    done = fl.run(["udevadm", "info", "--query=property", f"--path={sysdir}"], timeout=30, ok=(0, 1))
    return dict(line.split("=", 1) for line in done.stdout.splitlines() if "=" in line)


def unescape(text):
    text = re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), text)
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


# --- A disk ------------------------------------------------------------------------------

class Disk:
    """A whole disk as it is right now, found by its kernel name."""

    def __init__(self, name):
        self.name = name
        self.sys = os.path.realpath(f"/sys/class/block/{name}")
        if not os.path.isdir(self.sys) or os.path.exists(self.sys + "/partition"):
            raise Problem("gone", "The stick isn't plugged in any more.")
        self.seq = read_text(self.sys + "/diskseq")
        self.dev = read_text(self.sys + "/dev")
        self.size = int(read_text(self.sys + "/size", "0") or 0) * 512
        self.sector = int(read_text(self.sys + "/queue/logical_block_size", "512") or 512)
        self.path = f"/dev/disk/by-diskseq/{self.seq}"
        known = udev_values(self.sys)
        self.serial = known.get("ID_SERIAL", "")
        self.port = known.get("ID_PATH", "")
        vendor = unescape(known.get("ID_VENDOR_ENC", "") or known.get("ID_VENDOR", ""))
        model = unescape(known.get("ID_MODEL_ENC", "") or known.get("ID_MODEL", "")
                         or known.get("ID_NAME", ""))
        if vendor.lower() in ("generic", "usb", "") or model.lower().startswith(vendor.lower()):
            vendor = ""
        self.model = f"{vendor} {model}".strip() or ("SD card" if "mmcblk" in name else "USB stick")
        self.read_partitions()

    @property
    def title(self):
        return f"{self.model}, {nice_size(self.size)}"

    def read_partitions(self):
        gpt = read_gpt(f"/dev/{self.name}", self.sector)
        self.guid, self.parts = None, {}
        if gpt:
            self.guid = gpt[0]
            names = {}
            for folder in glob.glob(f"{self.sys}/*/partition"):
                names[int(read_text(folder, "0") or 0)] = os.path.basename(os.path.dirname(folder))
            for n, (start, size, type_, guid, label) in gpt[1].items():
                self.parts[n] = Partition(n, names.get(n, ""), start, size, type_, guid, label)

    def part(self, n):
        return f"{self.path}-part{n}"

    @property
    def identity(self):
        return (self.name, self.seq, self.dev, self.size, self.serial, self.port)

    @property
    def layout(self):
        """Does it have the four partitions of a Flint stick?"""
        p = self.parts
        return (set(p) == {1, 2, 3, 4} and p[1].type == TYPE_BIOS and p[2].type == TYPE_EFI
                and all(x.name for x in p.values()))

    def same_disk(self):
        """Is the disk we chose still there, under the same number?"""
        if read_text(self.sys + "/diskseq") != self.seq or read_text(self.sys + "/dev") != self.dev:
            return False
        if int(read_text(self.sys + "/size", "0") or 0) * 512 != self.size:
            return False
        try:
            if os.path.realpath(self.path) != f"/dev/{self.name}":
                return False
            fd = os.open(self.path, os.O_RDONLY | os.O_CLOEXEC)
        except OSError:
            return False
        try:
            st = os.fstat(fd)
            if f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}" != self.dev:
                return False
            buf = bytearray(8)
            fcntl.ioctl(fd, BLKGETDISKSEQ, buf)
            return struct.unpack("=Q", buf)[0] == int(self.seq)
        except (OSError, ValueError):
            return False
        finally:
            os.close(fd)

    def check(self, free=True, write=True):
        """Call right before writing to the whole stick: is it certainly the one
        that was chosen, and is it one we may write to? Raises Problem if not.

        free=False: we have parts of it open ourselves. write=False: we only
        read from it, so a write-protected stick is fine."""
        for _ in range(25):             # (udev may be renewing the path just now)
            if self.same_disk() or read_text(self.sys + "/diskseq") != self.seq:
                break
            time.sleep(0.2)
        if not self.same_disk() or Disk(self.name).identity != self.identity:
            raise Problem("gone", "The stick was unplugged or changed. Nothing more was written to it. "
                                  "Plug it in and try again.")
        why = refused(self, own(), free, write)
        if why:
            raise Problem("not-allowed", why[1])

    def wait_for_links(self, numbers=(1, 2, 3, 4), seconds=30):
        """After making partitions: until udev has made the paths to them."""
        end = time.monotonic() + seconds
        while True:
            self.read_partitions()
            good = all(n in self.parts and self.parts[n].name
                       and os.path.realpath(self.part(n)) == f"/dev/{self.parts[n].name}" for n in numbers)
            if good:
                return
            # (The path to the stick itself may be missing for a moment, too, while udev
            # renews it: only another number means that it's gone.)
            if time.monotonic() > end or read_text(self.sys + "/diskseq") != self.seq:
                raise Problem("gone", "The stick stopped answering while Flint was preparing it. "
                                      "Plug it in again, or try another stick.")
            time.sleep(0.2)


def disk_of(name):
    """The whole disk a partition (or the disk itself) belongs to."""
    folder = os.path.realpath(f"/sys/class/block/{name}")
    return os.path.basename(os.path.dirname(folder) if os.path.exists(folder + "/partition") else folder)


def own():
    """The stick Flint is running from. Raises if that isn't completely clear."""
    if Paths.test_own:
        return Disk(Paths.test_own)
    try:
        link = fl.run([fl.Paths.own_disk], timeout=60).stdout.strip()
        boot_efi = fl.run(["findmnt", "-n", "-v", "-o", "SOURCE", "-t", "vfat", "--mountpoint", "/boot/efi"],
                          timeout=60, ok=(0, 1)).stdout.strip()
    except fl.LuksError as e:
        log(f"backup: {e}")
        raise Problem("own-stick", "Flint can't tell for sure which stick it is running from, so it won't "
                      "write to any. Restart Flint and try again.") from None
    disk = Disk(os.path.basename(os.path.realpath(link)))
    if boot_efi and disk_of(os.path.basename(os.path.realpath(boot_efi))) != disk.name:
        raise Problem("own-stick", "Flint is running from parts of two sticks. Shut down, unplug the other "
                      "stick, and start again.")
    if not disk.same_disk() or not disk.layout:
        raise Problem("own-stick", "Flint can't read the layout of the stick it is running from.")
    return disk


def busy_devices():
    """Numbers (8:17) and kernel names of block devices mounted or used as swap."""
    used = set()

    def add(source):
        try:
            st = os.stat(source)
        except OSError:
            return
        used.add(f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}")
    # (Ours and everyone else's: the service has its own list of mounts.)
    for path in ("/proc/self/mountinfo", "/proc/1/mountinfo"):
        for line in read_text(path).splitlines():
            fields = line.split(" ")
            used.add(fields[2])
            with contextlib.suppress(ValueError, IndexError):
                source = fields[fields.index("-") + 2]
                if source.startswith("/dev/"):
                    add(source.encode().decode("unicode_escape"))
    for line in read_text("/proc/swaps").splitlines()[1:]:
        add(line.split()[0])
    return used


def connection_ok(name):
    """USB or an SD card in a card slot (so not FireWire, not the PC's own disks).
    Reads nothing from the disk itself."""
    if name in Paths.test_disks:
        return True
    where = os.path.realpath(f"/sys/class/block/{name}")
    if not re.search(r"/usb\d+/|/mmc_host/", where):
        return False
    return "FLINT_DISK_CLASS=removable" in fl.run([Paths.classify, name], timeout=30).stdout.splitlines()


def refused(disk, mine, free=True, write=True):
    """Why this disk may not be written to: None, or (code, words).

    code "never": don't even show it. "mounted": only because its contents are
    open in Files; close_in_files() helps. code "read-only" comes last: a stick
    that has nothing else against it can still be read from (write=False:
    that's all we want; review finding 10)."""
    if not connection_ok(disk.name):
        return "never", "That isn't a USB stick or SD card."
    if disk.name == mine.name or disk.dev == mine.dev or disk.seq == mine.seq:
        return "never", "That is the stick Flint is running from."
    if not disk.seq or not disk.size:
        return "never", "There is no stick there."
    if not free:
        return None
    nodes = [disk.sys] + [os.path.dirname(p) for p in glob.glob(disk.sys + "/*/partition")]
    used = busy_devices()
    if any(os.listdir(node + "/holders") for node in nodes):
        return "in-use", "Its locked part is open. Unplug it, plug it in again, and don't open it in Files."
    if any(read_text(node + "/dev") in used for node in nodes):
        return "mounted", "Open in Files. Flint closes it there first."
    try:
        # Fails if any part of the stick is in use by anyone.
        os.close(os.open(f"/dev/{disk.name}", os.O_RDONLY | os.O_EXCL | os.O_CLOEXEC))
    except OSError:
        return "in-use", "In use by another program. Close it first."
    if write and read_text(disk.sys + "/ro") != "0":
        return "read-only", READ_ONLY
    return None


READ_ONLY = "It is write-protected. Some sticks and SD cards have a small switch for that."


def candidates():
    """Every disk that may be shown: [(Disk, reason it can't be used or None)]."""
    mine, found = own(), []
    for name in sorted(os.listdir("/sys/block")):
        if name not in Paths.test_disks and re.match(r"(loop|ram|zram|dm-|md|sr|fd|nbd|zd)", name):
            continue
        if re.fullmatch(r"mmcblk\d+(boot\d+|rpmb)", name):
            continue
        try:
            # (First of all: reading from one of the PC's own disks, if only its
            # list of partitions, would wake it up.)
            if not connection_ok(name):
                continue
            disk = Disk(name)
            why = refused(disk, mine)
        except (Problem, OSError, ValueError, fl.LuksError):
            continue            # unplugged just now
        if why is None or why[0] != "never":
            found.append((disk, why))
    return found


def close_in_files(seq):
    """If that stick is only in use because its contents are open in Files, close
    them there, as the eject button does, but without switching the stick off:
    after that many sticks are gone until they are plugged in again. Raises
    Problem if a program still uses a file on it."""
    for disk, why in candidates():
        if disk.seq != seq or not why or why[0] != "mounted":
            continue
        used = busy_devices()
        for name in [disk.name] + [p.name for p in disk.parts.values() if p.name] \
                + [os.path.basename(os.path.dirname(p)) for p in glob.glob(disk.sys + "/*/partition")]:
            if read_text(f"/sys/class/block/{name}/dev") not in used:
                continue
            done = fl.run(["udisksctl", "unmount", "--no-user-interaction", "-b", f"/dev/{name}"], timeout=600,
                          ok=tuple(range(256)))
            if done.returncode != 0:
                log(f"backup: couldn't close {name}: {done.stderr.strip()[:200]}")
                raise Problem("in-use", "A program still uses a file on that stick. Close the file (and any window that "
                              "shows the stick), then try again.")
            used = busy_devices()


def by_seq(seq, write=True):
    """The chosen disk, by its number. It must be there and allowed (write=False:
    only to read from it, so it may be write-protected)."""
    if not re.fullmatch(r"[0-9]{1,19}", seq):
        raise Problem("gone", "That stick isn't plugged in any more.")
    for disk, why in candidates():
        if disk.seq == seq:
            if why and (write or why[0] != "read-only"):
                raise Problem(why[0], why[1])
            return disk
    raise Problem("gone", "That stick isn't plugged in any more.")


def usb_device(disk):
    """The folder of the USB device a disk is part of, or ""."""
    path = disk.sys
    while path.startswith("/sys/devices/"):
        if os.path.exists(path + "/idVendor"):
            return path
        path = os.path.dirname(path)
    return ""


def switch_off(disk):
    """Make it safe to unplug (and impossible to start from by accident).

    Never when the stick Flint runs from hangs on the same USB device (two slots
    of one card reader): that would switch Flint's own stick off as well."""
    if disk.name in Paths.test_disks:
        return False
    device = usb_device(disk)
    if not device or device == usb_device(own()) or not disk.same_disk():
        return False
    done = fl.run(["udisksctl", "power-off", "--no-user-interaction", "-b", f"/dev/{disk.name}"],
                  timeout=60, ok=tuple(range(256)))
    if done.returncode != 0:
        log(f"backup: couldn't switch the stick off: {done.stderr.strip()[:200]}")
    return done.returncode == 0


# --- Work that can be stopped, and that survives sleep -------------------------------------

class Job:
    """One piece of work: progress, Cancel, and what happens around sleep.

    Programs that run for long go through run() or start(); they are stopped at
    Cancel and held still during sleep. Everything else that writes goes through
    step(): it is short, and sleep waits for it."""

    def __init__(self):
        self.stage_name, self.done, self.total, self.eta = "", 0, 0, None
        self.cancelled, self.no_cancel = False, False
        self.failure = None
        self.watch = None               # what to compare after sleep
        self.lock = threading.RLock()
        self.steps = threading.Lock()
        self.awake = threading.Event()
        self.awake.set()
        self.procs = set()
        self.asleep = self.sleep_seconds()
        self.slept = 0                  # how often the PC slept during this job
        self.before_pause = None        # called before sleep (stops a scrub)
        self.samples = [(time.monotonic(), 0)]

    # Progress

    def stage(self, name, total=0):
        self.check()
        self.stage_name, self.done, self.total, self.eta = name, 0, total, None
        self.samples = [(time.monotonic(), 0)]

    def progress(self, done):
        """Also works out the time left, from the last minute or so."""
        self.done = done
        now = time.monotonic()
        if now - self.samples[-1][0] < 1:
            return
        self.samples.append((now, done))
        while len(self.samples) > 2 and now - self.samples[0][0] > 90:
            self.samples.pop(0)
        d0, elapsed = self.samples[0][1], now - self.samples[0][0]
        self.eta = None
        if self.total and elapsed >= 30 and done > d0 and done >= self.total * 0.02:
            self.eta = max(0, (self.total - done) * elapsed / (done - d0))

    # Cancel

    def cancel(self):
        with self.lock:
            if self.no_cancel:
                return False
            self.cancelled = True
            for p in self.procs:
                self.signal(p, signal.SIGCONT)
                self.signal(p, signal.SIGTERM)
            return True

    @contextlib.contextmanager
    def to_the_end(self):
        """From here on it's quicker and safer to finish than to stop."""
        self.check()
        with self.lock:
            if self.cancelled:
                raise Cancelled()
            self.no_cancel = True
        try:
            yield
        finally:
            self.no_cancel = False

    def check(self):
        """Wait while the PC sleeps; stop here if the work was cancelled or the
        stick isn't the same any more."""
        self.awake.wait()
        now = self.sleep_seconds()
        if now - self.asleep > 2 and not self.failure:
            # The PC slept without telling us first.
            self.slept += 1
            if self.watch is not None and not self.watch.same():
                self.failure = Problem("slept", SLEPT)
            self.asleep = now
        if self.failure:
            raise self.failure
        if self.cancelled and not self.no_cancel:
            raise Cancelled()

    @staticmethod
    def sleep_seconds():
        return time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()

    # Work

    @contextlib.contextmanager
    def step(self):
        """Something short that writes. Sleep waits until it's done."""
        while True:
            self.check()
            self.steps.acquire()
            if self.awake.is_set():
                break
            self.steps.release()
        try:
            yield
        finally:
            self.steps.release()

    def quick(self, work, *args, **kwargs):
        with self.step():
            return work(*args, **kwargs)

    @staticmethod
    def signal(p, number):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(p.pid, number)

    def start(self, args, hold=True, **kwargs):
        """Start a long-running program. The caller calls finish()."""
        while True:
            self.check()
            with self.lock:
                if not self.awake.is_set():
                    continue
                p = subprocess.Popen([str(a) for a in args], env=dict(fl.clean_env(), **kwargs.pop("env", {})),
                                     start_new_session=True, **kwargs)
                p.hold = hold           # (stand still during sleep)
                self.procs.add(p)
                return p

    def finish(self, p):
        with self.lock:
            self.procs.discard(p)

    def stop(self, p):
        if p.poll() is None:
            self.signal(p, signal.SIGCONT)
            self.signal(p, signal.SIGTERM)
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                self.signal(p, signal.SIGKILL)
                p.wait()
        self.finish(p)

    def run(self, args, ok=(0,), timeout=None, hold=True, tick=None, env=None, cwd=None):
        """Run a program that may take long. Returns (status, output, errors).
        Raises fl.LuksError if the status isn't in `ok`."""
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            p = self.start(args, hold=hold, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                           env=env or {}, cwd=cwd)
            end = time.monotonic() + timeout if timeout else None
            try:
                while True:
                    try:
                        p.wait(0.3)
                        break
                    except subprocess.TimeoutExpired:
                        pass
                    self.check()
                    if tick:
                        tick()
                    if end and time.monotonic() > end:
                        raise fl.LuksError(f"{args[0]} {args[1] if len(args) > 1 else ''}: took too long")
            finally:
                self.stop(p)
            self.check()
            texts = []
            for f in (out, err):
                f.seek(0)
                texts.append(f.read().decode("utf-8", "replace"))
        if p.returncode not in ok:
            why = (texts[1] or texts[0]).strip().splitlines()
            raise fl.LuksError(f"{os.path.basename(str(args[0]))} {args[1] if len(args) > 1 else ''} failed "
                               f"(status {p.returncode}): {why[-1] if why else 'no reason given'}")
        return p.returncode, texts[0], texts[1]

    # Sleep (called by flint-backupd when the PC is about to sleep, and after)

    def before_sleep(self):
        """Stop writing, and get everything onto the sticks. At most ~15 s."""
        self.awake.clear()
        self.got_steps = self.steps.acquire(timeout=12)
        if self.before_pause:
            self.before_pause()
        with self.lock:
            for p in self.procs:
                if p.hold:
                    self.signal(p, signal.SIGSTOP)
        if self.watch is not None:
            # (If a step didn't finish in time, we can't vouch for the stick.)
            self.watch.freeze(sure=self.got_steps)

    def after_wake(self):
        """Carry on if the stick is the same one, else let go of it."""
        self.slept += 1
        self.asleep = self.sleep_seconds()
        if self.watch is not None and not self.watch.thaw():
            self.failure = Problem("slept", SLEPT)
            with self.lock:
                for p in self.procs:
                    self.signal(p, signal.SIGKILL)
        with self.lock:
            for p in self.procs:
                self.signal(p, signal.SIGCONT)
        if self.got_steps:
            self.steps.release()
        self.awake.set()


SLEPT = ("The PC went to sleep, and when it woke up the stick didn't answer as before. Nothing more was "
         "written to it. Unplug it, plug it in, and try again.")


class Watch:
    """Recognises a stick after sleep by what is on it.

    Before sleep its file systems are frozen, so nothing on it changes. After
    waking, the partition table, the encryption header and the file systems'
    main blocks (which change with every write) must be exactly the same."""

    def __init__(self, disk):
        self.disk = disk
        self.mounts = []                # mount points of file systems we write to
        self.frozen = []
        self.before = None
        self.fixed = self.read(fixed=True)

    def read(self, fixed=False):
        """The telling blocks, read past every cache. None = can't be read."""
        d = self.disk
        places = [(0, 34 * 512)]
        if 4 in d.parts:
            places += [(d.parts[4].start, 4096)]
        if not fixed and d.layout:
            # /boot's main block; and the main block of the encrypted system,
            # which lies 64 KiB behind the 16 MiB header.
            places += [(d.parts[3].start, 4096), (d.parts[4].start + 16 * MiB + 64 * KiB, 4096)]
        try:
            fd = os.open(f"/dev/{d.name}", os.O_RDONLY | os.O_DIRECT | os.O_CLOEXEC)
        except OSError:
            return None
        try:
            return [read_at(fd, *place) for place in places]
        except OSError:
            return None
        finally:
            os.close(fd)

    def renew(self):
        """The partition table or the encryption header was changed by us."""
        self.disk.read_partitions()
        self.fixed = self.read(fixed=True)

    def same(self):
        return self.disk.same_disk() and self.fixed is not None and self.read(fixed=True) == self.fixed

    def freeze(self, sure=True):
        self.frozen, self.before, began = [], None, Job.sleep_seconds()
        for where in self.mounts:
            done = fl.run(["fsfreeze", "--freeze", where], timeout=60, ok=tuple(range(256)))
            if done.returncode == 0:
                self.frozen.append(where)
            else:
                sure = False
        if sure and self.mounts:
            found = self.read()
            # (If the PC fell asleep before this was finished, what was read may
            # already come from another stick.)
            if Job.sleep_seconds() - began < 1:
                self.before = found

    def thaw(self):
        """True: it's the same stick, and writing goes on."""
        good, end = False, time.monotonic() + 25
        while self.before is not None and time.monotonic() < end:
            if not os.path.isdir(self.disk.sys):
                break
            now = self.read() if self.disk.same_disk() else None
            if now is not None:
                good = now == self.before
                break
            time.sleep(1)               # it may need a moment to wake up
        if not good:
            self.let_go()
        for where in self.frozen:
            with contextlib.suppress(fl.LuksError):
                fl.run(["fsfreeze", "--unfreeze", where], timeout=60, ok=tuple(range(256)))
        self.frozen = []
        return good

    def let_go(self):
        """Cut the connection: whatever is plugged in now must get no write that
        was meant for another stick. Plugging it in again brings it back."""
        log(f"backup: {self.disk.name} isn't the same after sleep; letting go of it")
        d = self.disk
        if not os.path.isdir(d.sys) or read_text(d.sys + "/diskseq") != d.seq:
            return
        try:
            if os.path.exists(d.sys + "/device/delete"):
                with open(d.sys + "/device/delete", "w", encoding="ascii") as f:
                    f.write("1")
            else:                       # an SD card in a slot of the PC
                card = os.path.realpath(d.sys + "/device")
                with open("/sys/bus/mmc/drivers/mmcblk/unbind", "w", encoding="ascii") as f:
                    f.write(os.path.basename(card))
        except OSError as e:
            log(f"backup: {e}")


# How everything on another stick is mounted, whoever filled it: its links lead
# nowhere, and nothing on it can be run or is taken for a device.
APART = "nodev,nosuid,noexec,nosymfollow"


# --- Opening a Flint stick -------------------------------------------------------------------

class Stick:
    """A Flint stick opened with a key: its encrypted part and its mounts.

    Everything is under /run/flint/backup, which belongs to the service alone,
    and goes away with it. close() can be called at any time and repeatedly."""

    def __init__(self, disk, job, name="stick", readonly=False):
        self.disk, self.job, self.readonly = disk, job, readonly
        self.mapping = f"flint-backup-{name}-{disk.seq}"
        self.base = os.path.join(Paths.work, name)
        self.top, self.boot, self.esp = (os.path.join(self.base, d) for d in ("top", "boot", "esp"))
        self.mounted = []
        self.open = False

    @property
    def mapper(self):
        return f"/dev/mapper/{self.mapping}"

    def unlock(self, key, slot=None, header=None):
        """False if the key is wrong. Never leaves it half open."""
        args = ["cryptsetup", "open", "--type", "luks2", "--key-file", fl.Secret(key)]
        if slot is not None:
            args += ["--key-slot", str(slot)]
        if header:
            args += ["--header", header]
        args += ["--readonly"] if self.readonly else ["--allow-discards"]
        self.disk.check(write=not self.readonly)
        with self.job.step():
            done = fl.run([*args, self.disk.part(4), self.mapping], timeout=300, ok=(0, 2))
        self.open = done.returncode == 0
        return self.open

    def fsid(self):
        """The ID of the file system inside."""
        return low_probe(self.mapper).get("UUID", "")

    def mount(self, device, where, options, fstype, reuse=False):
        os.makedirs(where, mode=0o700, exist_ok=True)
        self.unmount(where)         # (never two on top of each other: one would stay)
        with self.job.step():
            # nosymfollow: whatever this stick holds, a link on it never leads us
            # out of it, into the system that is running (security review 1, 2).
            fl.run(["mount", "-t", fstype, "-o", f"{options},{APART}", device, where], timeout=300)
        self.mounted.append(where)
        return where

    def mount_top(self, options=None):
        """The whole file system (above @ and @home)."""
        inside = self.fsid()
        if not inside:
            raise Problem("unreadable", "That stick's contents can't be read.")
        # Two sticks with the same ID would be mixed up by btrfs itself.
        if inside in own_filesystems():
            raise Problem("same-stick", "That stick is an exact copy of the one you are using, made outside "
                          "Flint. Flint can't keep the two apart, so it won't open it.")
        if options is None:
            options = "ro" if self.readonly else "rw,noatime,compress=zstd:1"
        self.mount(self.mapper, self.top, f"subvolid=5,{options}", "btrfs")
        return self.top

    def mount_boot(self, readonly=None):
        """Its /boot (kernels, start-up menu)."""
        readonly = self.readonly if readonly is None else readonly
        # (noload: a read-only look must not replay ext4's journal.)
        self.mount(self.disk.part(3), self.boot,
                   "ro,noload" if readonly else "rw,noatime", "ext4")

    def mount_esp(self, readonly=None):
        """Its EFI partition. Only for as long as needed: this kind of file system
        can't be held still for sleep."""
        readonly = self.readonly if readonly is None else readonly
        self.mount(self.disk.part(2), self.esp,
                   ("ro" if readonly else "rw") + ",umask=0077", "vfat")

    def unmount(self, where):
        if where not in self.mounted:
            return
        done = fl.run(["umount", where], timeout=600, ok=tuple(range(256)))
        if done.returncode != 0:
            log(f"backup: {done.stderr.strip()}")
            fl.run(["umount", "--lazy", where], timeout=60, ok=tuple(range(256)))
        self.mounted.remove(where)

    def close(self):
        for where in reversed(list(self.mounted)):
            self.unmount(where)
        if self.open or os.path.exists(self.mapper):
            for how in ([], ["--deferred"]):
                done = fl.run(["cryptsetup", "close", *how, self.mapping], timeout=120, ok=tuple(range(256)))
                if done.returncode == 0:
                    break
                if not how:
                    time.sleep(1)
                    done = fl.run(["cryptsetup", "close", self.mapping], timeout=120, ok=tuple(range(256)))
                    if done.returncode == 0:
                        break
            self.open = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def own_filesystems():
    """IDs of the btrfs file systems that are mounted now."""
    with contextlib.suppress(OSError):
        return {n for n in os.listdir("/sys/fs/btrfs") if len(n) == 36}
    return set()


def clean_up_leftovers():
    """After a crash of the service: close what it had open. Only our own names."""
    for path in glob.glob("/dev/mapper/flint-backup-*"):
        for line in reversed(read_text("/proc/self/mountinfo").splitlines()):
            fields = line.split(" ")
            if path in fields and fields[4].startswith(Paths.work + "/"):
                fl.run(["umount", fields[4]], timeout=300, ok=tuple(range(256)))
        fl.run(["cryptsetup", "close", os.path.basename(path)], timeout=120, ok=tuple(range(256)))


# --- btrfs ---------------------------------------------------------------------------------------

class Subvolume:
    """What `btrfs subvolume show` says. .exists is False if there's none."""

    def __init__(self, path):
        self.path, self.exists = path, False
        self.uuid = self.parent = self.received = ""
        self.generation, self.readonly = 0, False
        if not os.path.isdir(path) or os.lstat(path).st_ino != 256:
            return
        out = fl.run(["btrfs", "subvolume", "show", path], timeout=120).stdout
        found = {}
        for line in out.splitlines():
            name, sep, value = line.partition(":")
            if sep and line.startswith("\t") and name.strip() not in found:
                found[name.strip()] = value.strip()
        self.exists = True

        def ident(name):
            return "" if found.get(name, "-") == "-" else found[name]
        self.uuid, self.parent = ident("UUID"), ident("Parent UUID")
        self.received = ident("Received UUID")
        self.generation = int(found.get("Generation", "0") or 0)
        self.readonly = "readonly" in found.get("Flags", "")
        if not self.uuid:
            raise fl.LuksError(f"btrfs says nothing useful about {path}")

    @property
    def sent_as(self):
        """The ID that `btrfs send` gives a copy of this snapshot."""
        return self.received or self.uuid


def delete_subvolume(job, path):
    """Delete a subvolume and the ones in it. Fine if it's already gone."""
    if not os.path.isdir(path) or os.path.islink(path):
        return
    if os.lstat(path).st_ino != 256:
        raise fl.LuksError(f"{path} is not a subvolume")
    with job.step():
        fl.run(["btrfs", "subvolume", "delete", "--recursive", "--commit-after", path], timeout=1800)


def snapshot(job, source, target, readonly=False):
    with job.step():
        fl.run(["btrfs", "subvolume", "snapshot", *(["-r"] if readonly else []), source, target], timeout=300)


def wait_for_space(job, path, seconds=1800):
    """btrfs gives back the space of deleted copies later, in the background. Until
    then it counts as used. This waits for it (Cancel works)."""
    try:
        job.run(["btrfs", "subvolume", "sync", path], ok=tuple(range(256)), timeout=seconds)
    except fl.LuksError as e:
        log(f"backup: {e}")             # (it took too long: then measure what there is)


def sync_fs(job, path):
    """Everything written so far is on the stick, not just on its way."""
    with job.step():
        fl.run(["btrfs", "filesystem", "sync", path], timeout=3600)


def sync_boot(job, path):
    with job.step():
        fl.run(["sync", "--file-system", path], timeout=3600)


_libc = fl._libc


def exchange(job, a, b):
    """Swap two names in one step (renameat2 with RENAME_EXCHANGE): a power cut
    leaves either both as they were or both swapped."""
    with job.step():
        if _libc.renameat2(-100, os.fsencode(a), -100, os.fsencode(b), 2) != 0:
            import ctypes
            number = ctypes.get_errno()
            raise OSError(number, os.strerror(number), a)
