"""Flint: making and updating a spare stick (docs/design/backup.md, decisions F).

The engine behind Back up Flint. It has no window and no D-Bus: flint-backupd
runs it as root, and the checks (tools/test/checks/47-*) run it on scratch disks.

What a spare looks like inside its encrypted part:

  @  @home  @snapshots       the spare's own system, files and undo copies
  .flint-backup/root-N       read-only copies as they came from the main stick
  .flint-backup/home-N       (number N); @ and @home are made from them
  .flint-backup/home-N       (an older number) the files of earlier backups, kept
                             while there is room; made.json says from when each is
  @.new  @home.new           the next copy while it's being prepared, and the
                             previous one for a moment after the switch
  .flint-backup/arriving     the copy that isn't completely on the stick yet; it
                             is never trusted, however complete it looks
  /boot/.flint-staging-N     copy N's start-up files (kernels, initramfs, menu)

Why the spare always starts ONE whole copy (kernel, system and files of the same
backup), even after a power cut or a pulled stick, and even with no main stick:

  1. Everything new is written next to the old copy. The spare keeps starting
     the old one, untouched, until the switch.
  2. The switch is one step: the spare's start-up menu (/boot/grub/grub.cfg) is
     replaced by one that names copy N (flint.gen=N) and loads N's kernels from
     N's own folder. That menu is the only thing that says which copy is the
     spare's; there is no other note.
  3. When the spare starts, its initramfs (flint-spare-switch, before anything
     is mounted) makes @ and @home the copy the menu names, from @.new and
     @home.new. So the kernel GRUB loaded, the system and the files always
     belong together, whether the main stick got to exchanging them or not.
  4. After the switch the main stick exchanges @home and @ itself (by their
     IDs), moves N's files into /boot and puts the final menu in place. A run
     cut off after the switch is finished by the next run, or by the spare's
     own first start (flint-backup-boot finish); one cut off before it is
     thrown away.

The main stick keeps the read-only snapshots the copy was made from
(/.snapshots/flint-backup). With them, `btrfs send` sends only what changed.
"""
import contextlib
import datetime
import errno
import fcntl
import glob
import hashlib
import json
import os
import re
import select
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import uuid

sys.path.insert(0, "/usr/lib/flint")
import flint_luks as fl
import flint_sticks as fs
import password_change as pc
from flint_luks import log
from flint_sticks import GiB, KiB, MiB, Cancelled, Problem, Stick, Subvolume, nice_size, read_text

# Besides its present copy a spare keeps the files (not the system) of up to this
# many backups before it, while there is room: a file that was deleted here by
# mistake isn't gone from both sticks with one click (audit G7).
KEEP_EARLIER = 3
# More files than this that can't be read, and it isn't a matter of single files.
MOST_UNREADABLE = 1000
PAIRING_SLOT = 31
PASSWORD_SLOTS, RECOVERY_SLOTS = (0, 1), (30, 29)
ANY = tuple(range(256))
DAY = 86400


class Places:
    """The running system. The checks point these at scratch folders."""
    root, home, boot = "/", "/home", "/boot"
    store = "/.snapshots/flint-backup"          # snapshots and pairing keys
    state = "/var/lib/flint"
    run = "/run/flint"
    dpkg_lock = "/var/lib/dpkg/lock-frontend"
    fault = None                                # checks: called with the name of each point


def point(name):
    """A place where the checks can interrupt the run."""
    if Places.fault:
        Places.fault(name)
    elif os.access("/usr/lib/flint/test-point", os.X_OK):
        subprocess.run(["/usr/lib/flint/test-point", name], check=False)


def now_text():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def epoch(text):
    with contextlib.suppress(ValueError, TypeError, AttributeError):
        return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    return 0


def state_file(*parts):
    return os.path.join(Places.state, *parts)


# --- What this stick knows about its spares --------------------------------------------------

class Pair:
    """One spare stick: its key and what happened with it (store/pairs/ID.json)."""

    def __init__(self, ident, values=None):
        self.id = ident
        self.values = values or {}

    @staticmethod
    def folder():
        return os.path.join(Places.store, "pairs")

    @property
    def path(self):
        return os.path.join(self.folder(), self.id + ".json")

    @property
    def key_path(self):
        return os.path.join(self.folder(), self.id + ".key")

    @property
    def snaps(self):
        return os.path.join(Places.store, "snap", self.id)

    @classmethod
    def load(cls, ident):
        """The record, or None if this isn't a spare of this stick. A damaged
        record with a good key still counts (the spare itself tells the rest)."""
        if not re.fullmatch(r"[0-9a-f-]{36}", ident or ""):
            return None
        pair = cls(ident)
        if not os.path.isfile(pair.key_path):
            return None
        pair.values = fl.read_json(pair.path) or {}
        return pair

    @classmethod
    def all(cls):
        names = sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(cls.folder(), "*.key")))
        return [p for p in map(cls.load, names) if p]

    def __getitem__(self, name):
        return self.values.get(name)

    def save(self, **changes):
        self.values.update(changes)
        make_store()
        fl.write_json(self.path, self.values)

    def key(self):
        with open(self.key_path, "rb") as f:
            key = f.read()
        if len(key) != 64:
            raise Problem("failed", "Flint's key for this spare is damaged. Erase the spare and start again.")
        return key

    @property
    def name(self):
        return self["name"] or "your spare stick"

    @property
    def last_ok(self):
        return (self["last_ok"] or {}).get("at", "")

    def forget(self, job):
        """Delete what this stick keeps for that spare. The spare stays as it is."""
        for path in sorted(glob.glob(self.snaps + "/*")):
            fs.delete_subvolume(job, path)
        with contextlib.suppress(OSError):
            os.rmdir(self.snaps)
        fl.remove_file(self.path)
        fl.remove_file(self.key_path)


def make_store():
    for folder in (Places.store, Pair.folder(), os.path.join(Places.store, "snap")):
        os.makedirs(folder, mode=0o700, exist_ok=True)


def origin():
    """If Flint is running from a spare: where that copy came from, else None."""
    found = fl.read_json(state_file("backup", "origin.json"))
    if found and found.get("self"):
        with contextlib.suppress(fl.LuksError):
            if found["self"] == fl.luks_uuid(fl.device()):
                return found
    return None


def nested_subvolumes(home):
    """Folders in Home that are subvolumes of their own (some programs make them).
    A snapshot of Home has them as empty folders, so a backup leaves them out:
    [paths relative to Home] (review finding 15). Those inside them go with them."""
    done = fl.run(["btrfs", "subvolume", "list", "-o", home], timeout=120, ok=ANY)
    own = fl.run(["btrfs", "subvolume", "show", home], timeout=120, ok=ANY)
    if done.returncode or own.returncode:
        log(f"backup: can't list the subvolumes in {home}: {(done.stderr or own.stderr).strip()[-300:]}")
        return []
    base = own.stdout.splitlines()[0].strip().removeprefix("<FS_TREE>/").strip("/") if own.stdout else ""
    found = []
    for line in done.stdout.splitlines():
        path = line.partition(" path ")[2].strip().removeprefix("<FS_TREE>/")
        if base and path.startswith(base + "/"):
            path = path[len(base) + 1:]
        with contextlib.suppress(OSError):
            if path and os.lstat(os.path.join(home, path)).st_ino == 256:
                found.append(path)
    return sorted(found)


def recovery_count(ks):
    """keyslots.json's count of recovery key changes (0: none since it was counted)."""
    count = (ks or {}).get("recovery_generation", 0)
    return count if isinstance(count, int) and not isinstance(count, bool) and count >= 0 else 0


def old_password(pair, ks):
    """Does that spare still open with a password from before the last change?"""
    return bool(ks) and pair["password_generation"] != ks["generation"]


def old_recovery(pair, ks):
    """Hasn't that spare got this stick's recovery key as it is now? (Created,
    replaced or removed since its last whole backup: it still takes the one it had
    then, or none.) Nothing here holds any part of a key (first-use review,
    finding 2)."""
    if not ks:
        return False                # (test images: no list of keys to compare)
    if pair["recovery_stale"]:
        return True                 # changed since; only a whole backup clears it
    synced = pair["recovery_synced"]
    if isinstance(synced, int) and not isinstance(synced, bool):
        return synced != recovery_count(ks)
    # A record from before Flint counted them (December 2026). A change counted
    # since then hasn't reached that spare (or the record would say so).
    if recovery_count(ks):
        return True
    if ks.get("recovery") is None:
        return False    # (a key removed before that may still open it; it can't lock anyone out)
    # The key file is written when the key is made: older than the start of the
    # last backup, and that backup gave it to the spare.
    try:
        made = os.stat(getattr(pc, "RECOVERY_FILE", state_file("recovery-key"))).st_mtime
    except (OSError, TypeError):
        return True
    return not pair.last_ok or made >= epoch(pair.last_ok)


def write_status(**changes):
    """/var/lib/flint/backup-status.json: for flint-health and the window. Anyone
    may read it, so it holds no secrets: about the keys only whether each spare
    still has older ones ("old_password", "old_recovery": the name of the first
    such spare, or ""; per spare true or false)."""
    path = state_file("backup-status.json")
    status = fl.read_json(path) or {}
    before = json.dumps(status, sort_keys=True)
    ks = fl.read_keyslots() or {}
    pairs = [p for p in Pair.all() if p["state"] == "ready"]
    status.update(changes)
    status["spares"] = [{"uuid": p.id, "name": p.name, "last_ok": p.last_ok, "proven": p["proven"] or "",
                         "old_password": old_password(p, ks), "old_recovery": old_recovery(p, ks)} for p in pairs]
    # The last backup that there still is: of the spares that have a whole copy,
    # and no others. (Not kept from the run that made it: that spare may have been
    # erased or forgotten since, and "your backup is still there" would be a lie.)
    status["last_success"] = max((p.last_ok for p in pairs), key=epoch, default="") or None
    status["spare_untried"] = any(not p["proven"] for p in pairs)
    status["old_password"] = next((s["name"] for s in status["spares"] if s["old_password"]), "")
    status["old_recovery"] = next((s["name"] for s in status["spares"] if s["old_recovery"]), "")
    status["spare_errors"] = next((p.name for p in pairs if p["errors"]), "")
    here = origin()
    status["this_is_spare"] = {"made": here.get("made", "")} if here else None
    if json.dumps(status, sort_keys=True) != before:
        fl.write_json(path, status, 0o644)


# --- Looking at a stick -------------------------------------------------------------------------

def space_used(path):
    st = os.statvfs(path)
    return (st.f_blocks - st.f_bfree) * st.f_frsize


def space_to_copy():
    """What a first backup would copy, at most. (Undo copies are counted though
    they aren't copied: how much they hold alone isn't known.)"""
    used = space_used(Places.root)
    with contextlib.suppress(OSError):
        used -= os.lstat(os.path.join(os.path.dirname(Places.store), "flint-space-reserve")).st_size
    return max(used, MiB)


def space_needed():
    """The smallest stick that can be a spare (backup.md §5.1): what is copied, some
    room to grow, and the start-up parts. A stick like this one is enough as long
    as the copy fits on it, however full this one is."""
    st, copied, start = os.statvfs(Places.root), space_to_copy(), 5 * GiB // 2
    like_this_one = int((st.f_blocks * st.f_frsize + start) * 0.97)
    return min(int(copied * 1.1) + 5 * GiB, max(int(copied * 1.03) + start + 3 * GiB // 2, like_this_one))


def locked_part(disk):
    """The ID of a stick's encrypted part, or "" if it has none (or it's damaged)."""
    if not disk.layout:
        return ""

    def path_is_there():
        return os.path.realpath(disk.part(4)) == f"/dev/{disk.parts[4].name}"
    # While udev renews the path to it, it's missing for a moment. That must not look
    # like a damaged spare, which the window offers to erase.
    for _ in range(25):
        there = path_is_there()
        with contextlib.suppress(fl.LuksError):
            found = fs.low_probe(disk.part(4))
            if found.get("TYPE") == "crypto_LUKS":
                return found.get("UUID", "").lower()
        if there and path_is_there():
            break
        time.sleep(0.2)
    return ""


KINDS = {"vfat": "FAT", "exfat": "exFAT", "ntfs": "Windows", "BitLocker": "locked by Windows",
         "crypto_LUKS": "locked", "iso9660": "a disc image", "hfsplus": "Mac", "apfs": "Mac"}


def blank(dev, size):
    """Does nothing at all seem to be stored here? Looks at the first and the last
    MB and at 200 places in between (a locked or unknown file system fills at
    least its beginning). If it can't be read: no."""
    try:
        fd = os.open(dev, os.O_RDONLY | os.O_CLOEXEC)
    except OSError:
        return False
    try:
        size = size or os.lseek(fd, 0, os.SEEK_END)
        spots = [(0, MiB), (max(0, size - MiB), MiB)] + [(size * n // 201 // 4096 * 4096, 4096) for n in range(1, 201)]
        for at, length in spots:
            data = os.pread(fd, length, at)
            # (Memory that was erased reads as zeros on most sticks, as ones on some.)
            if data.strip(b"\0") and data.strip(b"\xff"):
                return False
        return True
    except OSError:
        return False
    finally:
        os.close(fd)


UNKNOWN = "something Flint can't read"


def contents(disk):
    """What's on a stick, for the erase question: [(name, kind, size)]. Also what
    has no name Flint knows (a VeraCrypt stick, for example): that it can't be
    read must never look like an empty stick."""
    done = fl.run(["lsblk", "-J", "-b", "-o", "NAME,FSTYPE,LABEL,SIZE,TYPE", f"/dev/{disk.name}"], timeout=60)
    found = []

    def look(node):
        kind, size = node.get("fstype"), int(node.get("size") or 0)
        parts = [c for c in node.get("children") or [] if c.get("type") == "part"]
        if kind:
            found.append((node.get("label") or "", KINDS.get(kind, "Linux"), size))
        elif not parts and size > MiB and not blank(f"/dev/{node['name']}", size):
            found.append(("", UNKNOWN, size))
        for child in parts:
            look(child)
    for node in json.loads(done.stdout).get("blockdevices", []):
        look(node)
    return found


def mount_to_look(stick):
    """Read-only. A stick that was pulled out may need its last seconds ignored."""
    try:
        return stick.mount_top()
    except fl.LuksError:
        return stick.mount_top("ro,rescue=nologreplay")


def boots(system):
    """When Flint was started from that system: the lines of its boots.log."""
    return [line.split() for line in read_text(os.path.join(system, "var/lib/flint/boots.log")).splitlines()
            if line.strip()]


def live_copy(top):
    """The copy a spare starts with: (its number, when it was made), or (0, "")."""
    found = fl.read_json(os.path.join(top, "@/var/lib/flint/backup/origin.json")) or {}
    try:
        return int(found.get("gen", 0)), str(found.get("made", ""))
    except (TypeError, ValueError):
        return 0, ""


def earlier(top):
    """The earlier states of Home that a spare keeps: {number: when it was made}.
    What isn't in its list never was a finished backup, and isn't counted. Nor is
    a copy newer than the one in use: numbers only go up, so it's of a run that was
    cut off before the switch. (Until 2026-12-14 such a run was in the list.)"""
    live, kept = live_copy(top)[0], {}
    if not live and not os.path.isdir(os.path.join(top, "@")):
        return {}                   # the first backup was never finished
    folder = inside(top, ".flint-backup")
    dates = (fl.read_json(os.path.join(folder, "made.json")) if folder else None) or {}
    for number, made in dates.items() if isinstance(dates, dict) else ():
        path = inside(folder, f"home-{number}") if re.fullmatch(r"\d{1,9}", str(number)) else None
        if path and (not live or int(number) < live) and epoch(made) \
                and os.path.isdir(path) and os.lstat(path).st_ino == 256:
            kept[int(number)] = made
    return dict(sorted(kept.items(), reverse=True))


def used_since(pair, top):
    """Was the spare started, or changed, since the copy was made?"""
    if os.path.exists(top + "/@/var/lib/flint/boots.log"):
        return True
    known, (number, _) = pair["generations"] or {}, live_copy(top)
    if not number:
        return True         # it became a main stick of its own
    if known.get("n") != number:
        return False        # the last run was interrupted at its very end
    later = [int(m.group(1)) for n in os.listdir(top + "/.flint-backup")
             if (m := re.fullmatch(r"home-(\d+)", n)) and int(m.group(1)) > number] \
        if os.path.isdir(top + "/.flint-backup") else []
    for live, kind in (("@", "root"), ("@home", "home")):
        now = Subvolume(f"{top}/{live}")
        if now.generation <= known.get(kind, 0):
            continue
        # (A run cut off during the switch: this one is already the next copy, unused.)
        if now.parent and any(now.parent == Subvolume(f"{top}/.flint-backup/{kind}-{k}").uuid for k in later):
            continue
        return True
    return False


def need_new_password(pair, top):
    """Must the password be typed to bring the spare's up to date? (Changed here,
    or on the spare while it was used on its own.)"""
    ks, there = fl.read_keyslots(), fl.read_json(top + "/@/var/lib/flint/keyslots.json") or {}
    return (bool(ks) and pair["password_generation"] != ks["generation"]) \
        or not isinstance(there.get("password"), int) \
        or pair["password_generation"] not in (None, there.get("generation"))


def proven_on(top):
    """When the spare started well for the first time ("" = never yet)."""
    return read_text(top + "/@/var/lib/flint/spare-proven").removeprefix("proven=")


def note_proven(pair, proven):
    """The spare says it started well (read while looking at it): this stick's
    record and status say so now, not only after the next backup, which may never
    come (first-use review, finding 15). Nothing is written to the spare. Skipped
    while a backup runs: that one notes it itself (recover)."""
    proven = (proven or "").strip()
    if not proven or not epoch(proven) or proven == pair["proven"]:
        return
    try:
        with fl.no_backup_running():
            fresh = Pair.load(pair.id)         # (what changed meanwhile stays)
            if fresh and fresh["state"] == "ready" and fresh["proven"] != proven:
                fresh.save(proven=proven)
                write_status()
            pair.values["proven"] = proven
    except fl.Busy:
        pass
    except (OSError, fl.LuksError) as e:
        log(f"backup: can't note that {pair.name} started: {e}")


def inspect(job, disk, password=None):
    """What is this stick, and what would backing up to it do? Changes nothing.

    Returns a dictionary: "plan" is what run() would do with it:
      update    our spare, nobody used it since: no question needed
      replace   our spare, but it was used on its own: ask, and the password
      resume    our spare, the first copy never got finished: no question needed
      format    anything else: everything on it would be erased: ask"""
    ident = locked_part(disk)
    here = origin()
    facts = {"title": disk.title, "plan": "format", "kind": "empty", "password": True, "contents": [],
             "made": "", "used": [], "here_made": (here or {}).get("made", "")}
    try:
        own_id = fl.luks_uuid(fl.device())
    except fl.LuksError:
        raise Problem("own-stick", "Flint can't read the lock of the stick it is running from.") from None
    pair = Pair.load(ident) if ident != own_id else None
    if pair:
        facts["name"] = pair.name
        with Stick(disk, job, "look", readonly=True) as stick:
            if stick.unlock(pair.key(), PAIRING_SLOT):
                if pair["state"] in ("formatting", "erasing"):
                    return dict(facts, plan="format", kind="unfinished")
                try:
                    top = mount_to_look(stick)
                    if not Subvolume(top + "/@").exists:
                        return dict(facts, plan="resume", kind="unfinished")
                    facts["password"] = need_new_password(pair, top)
                    facts["made"] = live_copy(top)[1] or pair.last_ok
                    facts["earlier"] = list(earlier(top).values())
                    facts["proven"] = proven_on(top) or pair["proven"] or ""
                    note_proven(pair, proven_on(top))
                    if used_since(pair, top):
                        facts["used"] = boots(top + "/@")[-5:]
                        # What was done on it would be gone: the password, always.
                        return dict(facts, plan="replace", kind="used", password=True)
                    return dict(facts, plan="update", kind="spare")
                except (fl.LuksError, Problem) as e:
                    log(f"backup: {pair.name} can't be read: {e}")
                    return dict(facts, plan="format", kind="damaged", password=True)
    if not disk.layout or not ident:
        facts["contents"] = contents(disk)
        facts["kind"] = "files" if facts["contents"] else "empty"
        if disk.layout:
            facts["kind"] = "damaged"
        return facts
    # Another Flint stick. Is it ours? Our password may tell.
    facts["kind"] = "foreign"
    if ident == own_id:
        return dict(facts, kind="clone")
    if here and here.get("copy_of") == ident:
        facts["kind"] = "source"
    if not password:
        return facts
    with Stick(disk, job, "look", readonly=True) as stick:
        if not stick.unlock(password):
            return facts
        with contextlib.suppress(fl.LuksError, Problem):
            top = mount_to_look(stick)
            other = fl.read_json(top + "/@/var/lib/flint/backup/origin.json") or {}
            facts["made"], facts["used"] = other.get("made", ""), boots(top + "/@")[-5:]
            if facts["kind"] != "source":
                family = {own_id, (here or {}).get("copy_of")}
                facts["kind"] = "copy" if other.get("copy_of") in family else "mine"
                if here and facts["kind"] == "copy" and epoch(facts["made"]) > epoch(here.get("made")):
                    facts["kind"] = "newer"
    return facts


# --- Before a run ----------------------------------------------------------------------------------

def on_test_image():
    return "FLINT_DEV=1" in read_text("/etc/flint/build-info").replace('"', "").splitlines()


def check_password(password):
    """Is this the password of the stick Flint is running from?"""
    dev, ks = fl.device(), fl.read_keyslots()
    if ks:
        return fl.opens(dev, ks["password"], password)
    done = fl.run(["cryptsetup", "open", "--test-passphrase", "--key-file", fl.Secret(password), dev],
                  timeout=300, ok=(0, 2))
    return done.returncode == 0


def ready_to_back_up():
    """Raises Problem if Flint itself isn't in a state worth copying."""
    phase = ""
    for line in read_text(state_file("handover", "state")).splitlines():
        if line.startswith("phase="):
            phase = line[6:]
    if os.path.exists(state_file("handover", "active")) or (phase != "done" and not on_test_image()):
        raise Problem("setup", "Finish setting up Flint first.")
    ks = fl.read_keyslots()
    if ks is None and not on_test_image():
        raise Problem("keys", "Flint can't tell how this stick is locked, so it can't make a spare that opens "
                      "with your password.")
    if (ks and ks["pending"]) or pc.read_journal():
        raise Problem("password-pending", "You changed your password. Restart Flint and type the new one first, "
                      "so your spare stick gets the right one.")


def installing_apps():
    """Is Flint itself installing the makers' apps (the first time online)?"""
    status = fl.read_json(os.path.join(Places.run, "first-apps/status.json")) or {}
    return status.get("phase") in ("working", "downloading", "installing")


@contextlib.contextmanager
def packages_held_still(job, boot=True):
    """No update, and no change of the start-up files, while this lasts. Waits
    for one that is going on, however long: on a slow stick the first
    installation of the makers' apps alone can take a good while, and Cancel
    works. boot=False: no update only (the programs that make
    start-up files then take the other two locks themselves)."""
    locks = []

    def take(path, lock):
        fd = (os.open(path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o640) if path == Places.dpkg_lock
              else fl.open_lock(path))
        locks.append(fd)
        end = time.monotonic() + 600
        while True:
            try:
                lock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except OSError as e:
                if e.errno not in (errno.EAGAIN, errno.EACCES):
                    raise
            if path != Places.dpkg_lock and time.monotonic() > end:
                raise Problem("busy", "Flint is still preparing its start-up files. Try again in a few minutes.")
            stage = "waiting-apps" if installing_apps() else "waiting"
            if job.stage_name != stage:
                job.stage(stage)
            job.check()
            time.sleep(1)
    try:
        take(Places.dpkg_lock, fcntl.lockf)
        if fl.run(["dpkg", "--audit"], timeout=120, ok=ANY).stdout.strip():
            raise Problem("busy", "Finish installing your updates first, then try again.")
        # (In this order, as everyone else takes them.)
        if boot:
            take(os.path.join(Places.run, "locks/initramfs"), fcntl.flock)
            take(os.path.join(Places.run, "locks/boot"), fcntl.flock)
        yield
    finally:
        for fd in reversed(locks):
            os.close(fd)


# --- The IDs of a stick -------------------------------------------------------------------------------

def ids_of(disk, luks, filesystem):
    """Everything that names one particular stick."""
    found = {"luks": luks, "filesystem": filesystem,
             "boot": fs.low_probe(disk.part(3)).get("UUID", ""),
             "esp": fs.low_probe(disk.part(2)).get("UUID", ""), "disk": disk.guid}
    for n in (1, 2, 3, 4):
        found[f"part{n}"] = disk.parts[n].guid
    for name, value in found.items():
        if not re.fullmatch(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", value or "") \
                and not (name == "esp" and re.fullmatch(r"[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}", value or "")):
            raise Problem("failed", f"Flint couldn't read the {name} ID of a stick.")
    return found


def shown(name):
    """A file's name that can be written to the log and to the window, whatever
    bytes are in it."""
    return name.encode("utf-8", "surrogateescape").decode("utf-8", "replace")


def swap_ids(text, old, new):
    """The text with every ID of one stick replaced by the other's, in one pass."""
    table = {old[name].lower(): new[name] for name in old}
    found = re.compile("|".join(sorted(map(re.escape, table), key=len, reverse=True)), re.IGNORECASE)
    return found.sub(lambda m: table[m.group(0).lower()], text)


def has_ids(text, ids, names=None):
    """Which of these IDs appear in the text?"""
    low = text.lower()
    return [n for n, v in ids.items() if v.lower() in low and (names is None or n in names)]


def inside(top, name):
    """A path in a copied system, or on another stick. None if any part of it is
    a link, or "..": that could lead out of the copy, into the system that's
    running."""
    path = top
    for piece in name.split("/"):
        if piece in ("", ".", ".."):
            return None
        path = os.path.join(path, piece)
        if os.path.islink(path):
            return None
    return path


# --- The check for sticks that lie about their size ---------------------------------------------------

def capacity_probe(job, disk, before_writing=lambda: None):
    """Does the stick hold as much as it says? DESTROYS what is on it.

    Counterfeit sticks take everything, but keep only part of it: what is written
    behind their real end is lost, or lands on top of the beginning. So: write a
    block at every whole GB and at the very end; write a 16 MB area near the start
    where no two blocks are alike; then read a block every 16 MB over the whole
    stick. If the stick wraps around, one of those must come from that area, and
    its number gives the real size. Returns the real size, or None if all is well.
    before_writing is called when the stick is open and nothing was written yet."""
    window, window_at, step = 16 * MiB, MiB, 16 * MiB
    seed = os.urandom(16)

    def block(kind, number):
        return hashlib.shake_128(seed + kind + number.to_bytes(8, "big")).digest(512)
    last = disk.size // 4096 * 4096 - 4096
    marks = [n for n in range(GiB, last, GiB)] + [last]
    pattern = [block(b"w", n) for n in range(window // 512)]
    where = {data: n for n, data in enumerate(pattern)}
    import mmap
    fd = os.open(disk.path, os.O_RDWR | os.O_DIRECT | os.O_EXCL | os.O_CLOEXEC)
    buf = mmap.mmap(-1, MiB)
    try:
        def put(offset, data):
            buf.seek(0)
            buf.write(data)
            with job.step():
                if os.pwritev(fd, [memoryview(buf)[:len(data)]], offset) != len(data):
                    raise OSError(errno.EIO, "short write")
        before_writing()
        job.total = len(marks) + last // step + 1
        for i, offset in enumerate(marks):
            put(offset, b"".join(block(b"m", offset + n) for n in range(8)))
            job.progress(i + 1)
        for i in range(0, window, MiB):
            put(window_at + i, b"".join(pattern[i // 512:(i + MiB) // 512]))
        with job.step():
            os.fdatasync(fd)

        def get(offset, size=4096):
            for attempt in range(3):        # (one slip of the stick or the port says nothing)
                job.check()
                try:
                    if os.preadv(fd, [memoryview(buf)[:size]], offset) == size:
                        return bytes(buf[:size])
                except OSError as e:
                    if e.errno in (errno.ENODEV, errno.ENXIO):
                        raise
                time.sleep(attempt)
            return None
        real = []
        for i, offset in enumerate(range(2 * step, last, step)):
            data = get(offset)
            job.progress(len(marks) + i + 1)
            number = where.get(data[:512]) if data else None
            if number is not None:
                real.append(offset - window_at - number * 512)
                break
        if real:
            return min(real)
        for i in range(0, window, MiB):
            if get(window_at + i, MiB) != b"".join(pattern[i // 512:(i + MiB) // 512]):
                raise Problem("spare-errors", "This stick gave back something else than Flint wrote to it. It is "
                              "faulty. Please use a different stick.")
        bad = [offset for offset in marks if get(offset) != b"".join(block(b"m", offset + n) for n in range(8))]
        return max(GiB // 2, bad[0] - GiB // 2) if bad else None
    except OSError as e:
        log(f"backup: capacity probe: {e}")
        if not disk.same_disk():
            raise Problem("gone", "The stick was unplugged.") from None
        raise Problem("spare-errors", "This stick can't be written to properly. It may be faulty. Please use a "
                      "different stick.") from None
    finally:
        os.close(fd)


# --- /boot --------------------------------------------------------------------------------------------------

# Not copied with /boot: it has its own copy on each stick, or a program that
# writes it (install-bootloader writes GRUB's files).
BOOT_OWN = ("lost+found", "efi", "grub/grubenv", "grub/i386-pc", "grub/x86_64-efi", "grub/fonts",
            "grub/flint-bios.version")
STAGING = ".flint-staging-"
# In copy N's folder: the menu that switches the spare to N. It loads N's kernels
# from that folder, so it is right before they are in /boot itself.
SWITCH_MENU = "grub/grub.cfg.flint-switch"
MENU_COPY = re.compile(r"[ \t]+flint\.gen=\S*")


def boot_own(name):
    return (name.startswith(STAGING) or name.endswith((".flint-new", ".new", ".flint-switch"))
            or any(name == own or name.startswith(own + "/") for own in BOOT_OWN))


def mark_menu(text, n, folder=None):
    """A copied start-up menu that names copy n (flint.gen=n on each kernel's line;
    flint-spare-switch reads it). folder: its kernels and initramfs files are
    loaded from that folder of /boot."""
    changed = []

    def line(m):
        lead, command, rest = m.groups()
        rest = MENU_COPY.sub("", rest).rstrip()
        if folder:
            if command.startswith("linux"):
                rest, k = re.subn(r"^(\s+)/(?=\S)", rf"\1/{folder}/", rest, count=1)
            else:
                rest, k = re.subn(r"(\s)/(?=\S)", rf"\1/{folder}/", rest)
            changed.append(k)
        if command.startswith("linux"):
            rest += f" flint.gen={n}"
        return lead + command + rest
    text = re.sub(r"^([ \t]*)((?:linux|initrd)(?:efi|16)?)([ \t][^\n]*)$", line, text, flags=re.MULTILINE)
    if folder and not all(changed):
        raise Problem("failed", "The copy's start-up menu couldn't be prepared.")
    return text


def menu_copy(boot):
    """The copy that a spare's start-up menu names (flint.gen), or 0: a menu the
    spare made itself, or none."""
    found = re.search(r"[ \t]flint\.gen=(\d+)\b", read_text(os.path.join(boot, "grub/grub.cfg")))
    return int(found.group(1)) if found else 0


def settle_boot(job, path):
    """Everything written to an ext4 /boot is in its final place on the stick.
    (GRUB reads it without its journal: after a mere sync, a power cut could
    leave GRUB seeing older files than Linux does. Freezing it empties the
    journal.)"""
    fs.sync_boot(job, path)
    with job.step():
        try:
            fl.run(["fsfreeze", "--freeze", path], timeout=600)
        finally:
            fl.run(["fsfreeze", "--unfreeze", path], timeout=120, ok=ANY)


def tree(top):
    """(folders, files and links) under `top`, as names relative to it."""
    folders, files = [], []
    for folder, names, plain in os.walk(top):
        at = os.path.relpath(folder, top)
        at = "" if at == "." else at + "/"
        for n in list(names):
            if boot_own(at + n):
                names.remove(n)
            elif os.path.islink(os.path.join(folder, n)):
                names.remove(n)
                files.append(at + n)
            else:
                folders.append(at + n)
        files += [at + n for n in plain if not boot_own(at + n)]
    return folders, files


def digest(path, fresh=False):
    """SHA-256 of a file. fresh: read it from the stick, not from memory."""
    total = hashlib.sha256()
    fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        if fresh:
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        while data := os.read(fd, MiB):
            total.update(data)
    finally:
        os.close(fd)
    return total.hexdigest()


def same_file(a, b):
    with contextlib.suppress(OSError):
        x, y = os.lstat(a), os.lstat(b)
        return (x.st_dev, x.st_ino) == (y.st_dev, y.st_ino)
    return False


def put_link(source, target):
    """Let `target` be the same file as `source`, replacing it in one step."""
    tmp = target + ".flint-new"
    with contextlib.suppress(FileNotFoundError):
        os.unlink(tmp)
    os.link(source, tmp, follow_symlinks=False)
    os.replace(tmp, target)


# --- The run -------------------------------------------------------------------------------------------------

def parse_length(line):
    found = re.search(rb"\blen=(\d+)", line)
    return int(found.group(1)) if found and line.startswith(b"update_extent") else 0


class SpareFull(fl.LuksError):
    """The spare has no room left for what is being written to it."""


def is_full(error):
    return getattr(error, "errno", 0) == errno.ENOSPC or "No space left" in str(error)


@contextlib.contextmanager
def filling_the_spare():
    """Around what writes to the spare alone: no room is a SpareFull. (The same
    words about Flint's own stick must never cost the spare its earlier states.)"""
    try:
        yield
    except (OSError, fl.LuksError) as e:
        if is_full(e):
            raise SpareFull(str(e)) from e
        raise


class Backup:
    """One backup. Make it, then call run(); it raises Problem or Cancelled, or
    returns {"first", "bytes", "slow", "switched_off", "covers", "left_out"}.

    covers: when the copy began (just before the snapshots). The spare has what
    was saved up to then; nothing saved later. That time, not the end of the
    run, is what the window shows and what is recorded (review finding 14).
    left_out: folders in Home the copy doesn't have (nested_subvolumes).
    unreadable: files this stick couldn't read any more (audit G4): {"gone": not on
    the spare, "older": the spare keeps the version it had}; names in Home as in
    /home, Flint's own with a leading "/"."""

    def __init__(self, job, disk, plan, password=None):
        self.job, self.disk, self.plan, self.password = job, disk, plan, password
        self.pair = None
        self.stick = None
        self.number = 0
        self.added_slots = []
        self.recovery_count = None  # this stick's recovery key, as sync_keys() gave it to the spare
        self.parents = set()       # copies on the spare that this run builds on ("home-3")
        self.committed = False
        self.sent = 0
        self.seconds = 0.0
        self.cutoff = ""
        self.left_out = []
        self.bad = {"root": [], "home": []}     # files that can't be read here
        self.unreadable = {"gone": [], "older": []}

    # Small names for the folders on the spare

    @property
    def top(self):
        return self.stick.top

    @property
    def received(self):
        return self.stick.top + "/.flint-backup"

    @property
    def arriving(self):
        return self.received + "/arriving"

    def staging(self, number=None):
        return f"{self.stick.boot}/{STAGING}{number or self.number}"

    def run(self):
        """The whole thing. The lock keeps a password change from starting."""
        job = self.job
        try:
            with fl.no_backup_running():
                fs.clean_up_leftovers()
                ready_to_back_up()
                if self.password is not None and not check_password(self.password):
                    raise Problem("wrong-password", "That's not your Flint password. Try again.")
                # (Never this spare's own snapshots: without them the backup that
                # is about to start would have to be a complete copy.)
                release_space(job, keep=locked_part(self.disk))
                return self.run_locked()
        except fl.Busy:
            raise Problem("busy", "Flint is changing your password or making another backup. Try again in a "
                          "moment.") from None

    def run_locked(self):
        job = self.job
        facts = inspect(job, self.disk, None)
        # The answer the user gave was about this plan. Anything else: ask again.
        if facts["plan"] != self.plan and not (self.plan == "format"):
            raise Problem("changed", "Something about the stick changed in the meantime. Please choose it again.")
        if self.password is None and (self.plan in ("format", "replace") or facts["password"]):
            raise Problem("need-password", "Type your Flint password.")
        first = self.plan in ("format", "resume")
        make_store()
        running = os.path.join(Places.run, "backup", "running")
        os.makedirs(os.path.dirname(running), mode=0o755, exist_ok=True)
        notes = os.path.join(Places.store, "run.json")
        fl.write_json(notes, {"started": now_text(), "name": facts.get("name") or self.disk.model})
        fl.write_file(running, "", 0o644)
        try:
            with Stick(self.disk, job, "spare") as stick:
                self.stick = stick
                job.watch = fs.Watch(self.disk)
                try:
                    self.prepare_stick()
                    self.copy_everything()
                except BaseException as e:
                    problem = self.explain(e)
                    if isinstance(e, Exception):
                        self.undo()
                    raise problem from e
                finally:
                    job.before_pause = None
            job.watch = None
            off = fs.switch_off(self.disk)
        except BaseException as e:
            self.note_failure(e)
            raise
        finally:
            job.watch = None
            with contextlib.suppress(OSError):
                os.unlink(running)
            with contextlib.suppress(OSError, fl.LuksError):
                fl.remove_file(notes)
        write_status(last_failure=None)
        self.become_a_main_stick()
        speed = self.sent / self.seconds if self.seconds > 5 else 0
        return {"first": first, "bytes": self.sent, "switched_off": off, "name": self.pair.name, "covers": self.cutoff,
                "left_out": self.left_out, "unreadable": self.unreadable,
                "slow": round(speed / 1e6, 1) if self.sent > 200e6 and 0 < speed < 5e6 else 0}

    def explain(self, error):
        """Turn whatever went wrong into something to show."""
        if isinstance(error, (Problem, Cancelled)) and not (
                isinstance(error, Problem) and error.code in ("failed", "spare-errors")):
            return error
        if not isinstance(error, (Problem, fl.LuksError, OSError, subprocess.SubprocessError)):
            log(f"backup: {type(error).__name__}: {error}")
            return error if not isinstance(error, Exception) else Problem(
                "failed", "Something went wrong in Back up Flint.")
        log(f"backup: {error}")
        if self.job.failure:
            return self.job.failure
        if not self.disk.same_disk():
            return Problem("gone", "The stick was unplugged before the backup was finished.")
        if isinstance(error, Problem):
            return error
        if is_full(error):
            return Problem("too-full", TOO_FULL)
        if getattr(error, "errno", 0) in (errno.EIO, errno.EROFS) or "Input/output error" in str(error):
            return Problem("spare-errors", SPARE_ERRORS)
        return Problem("failed", "The backup couldn't be finished.")

    def note_failure(self, error):
        """For the notice at the next sign-in. Cancelling isn't a failure."""
        if isinstance(error, Cancelled) or not isinstance(error, Exception):
            return
        with contextlib.suppress(OSError, fl.LuksError):
            code = getattr(error, "code", "failed")
            if self.pair and self.pair["state"]:
                self.pair.save(last_error={"at": now_text(), "code": code},
                               errors=bool(self.pair["errors"]) or code == "spare-errors")
            write_status(last_failure=now_text())

    # ---- Getting the stick ready -----------------------------------------------------------

    def prepare_stick(self):
        if self.plan == "format":
            self.format()
        else:
            self.pair = Pair.load(locked_part(self.disk))
            if not self.pair or not self.stick.unlock(self.pair.key(), PAIRING_SLOT):
                raise Problem("changed", "Something about the stick changed in the meantime. Please choose it again.")
            self.mount()
        stats = self.job.run(["btrfs", "device", "stats", "--check", self.top], ok=ANY)
        if stats[0]:
            # Old slips (a stick pulled out while writing) shouldn't count for
            # ever. The check after copying reads everything anyway.
            log("backup: earlier errors on the spare: " + " ".join(stats[1].split()))
            self.job.run(["btrfs", "device", "stats", "--reset", self.top], ok=ANY)
        self.recover()

    def mount(self):
        self.disk.check(free=False)
        # An unclean /boot (stick pulled out) is put right before it's written to.
        done = self.job.run(["e2fsck", "-p", self.disk.part(3)], ok=ANY)
        if done[0] & ~3:
            log(f"backup: e2fsck: {done[1]} {done[2]}")
            raise Problem("damaged", "The start-up part of your spare stick is damaged. Erase the spare and start "
                          "again.")
        self.job.run(["fsck.fat", "-a", self.disk.part(2)], ok=ANY)
        self.stick.mount_top()
        self.stick.mount_boot()
        # What waits in memory to be written to this (slow) stick may only take part
        # of the room there is for that (60-flint-writeback.conf). Otherwise every
        # program that saves something to Flint's own stick waits behind it.
        with contextlib.suppress(OSError), open(f"/sys/fs/btrfs/{self.stick.fsid()}/bdi/max_ratio", "w",
                                                encoding="ascii") as f:
            f.write("40")
        self.job.watch.mounts = [self.stick.top, self.stick.boot]
        self.job.watch.renew()

    def format(self):
        """Everything on the stick goes, and it gets Flint's layout with new IDs and
        its own new encryption key (backup.md §8.2)."""
        job, disk, mine = self.job, self.disk, fs.own()
        if disk.size < space_needed():
            raise Problem("too-small", f"Your Flint needs a stick of at least {nice_size(space_needed())}; this one "
                          f"holds {nice_size(disk.size)}.")
        # Records of earlier attempts, and of the spare this stick was until now.
        was = locked_part(disk)
        outdated = [p for p in Pair.all() if p["state"] in ("formatting", "erasing") or p.id == was]
        ident = str(uuid.uuid4())
        pair = self.pair = Pair(ident)
        make_store()
        fl.write_file(pair.key_path, os.urandom(64), 0o400)
        pair.save(spare=ident, name=disk.model, serial=disk.serial, size=disk.size, created=now_text(),
                  state="formatting")
        job.stage("probe")
        disk.check()

        def gone():
            """The copy on this stick is lost from here on, whatever happens next:
            noted before the first block is written, so that nothing (this window,
            the notices) ever says it's still there."""
            for old in outdated:
                if old["state"] != "formatting":
                    old.save(state="erasing")
            write_status()
            point("old-copy-gone")
        real = capacity_probe(job, disk, gone)
        if real is not None:
            raise Problem("fake", f"This stick isn't as big as it says (it really holds about {nice_size(real)}). It "
                          "would lose your files. Please use a different stick.")
        for old in outdated:
            old.forget(job)
        point("probed")
        job.stage("format")
        disk.check()
        whole = disk.path
        lock = ["udevadm", "lock", "--timeout=60", f"--device={whole}", "--"]
        job.run([*lock, "wipefs", "--all", "--force", whole], timeout=300)
        job.run([*lock, "sgdisk", "--zap-all", whole], timeout=300, ok=ANY)
        disk.check()
        job.run([*lock, "sgdisk", "--clear", "--align-end",
                 "--new=1:1MiB:+1MiB", "--typecode=1:EF02", "--change-name=1:BIOS boot",
                 f"--new=2:0:+{mine.parts[2].size // KiB}K", "--typecode=2:EF00", "--change-name=2:EFI system",
                 f"--new=3:0:+{mine.parts[3].size // KiB}K", "--typecode=3:8300", "--change-name=3:Flint boot",
                 "--new=4:0:0", "--typecode=4:8309", "--change-name=4:Flint", whole], timeout=300)
        job.run([*lock, "sgdisk", "--randomize-guids", whole], timeout=300)
        job.run(["udevadm", "settle", "--timeout=30"], ok=ANY)
        disk.wait_for_links()
        if not disk.layout:
            raise Problem("spare-errors", "This stick can't be prepared. It may be faulty. Please use a different "
                          "stick.")
        point("partitioned")
        disk.check()
        for n in (1, 2, 3, 4):
            job.run([*lock, "wipefs", "--all", "--force", disk.part(n)], timeout=300)
        job.run([*lock, "mkfs.vfat", "-F", "32", "-n", "FLINT-EFI", "-i", os.urandom(4).hex(), disk.part(2)],
                timeout=600)
        job.run([*lock, "mkfs.ext4", "-q", "-F", "-L", "flint-boot", disk.part(3)], timeout=900)
        disk.check()
        job.quick(fl.run, ["cryptsetup", "luksFormat", "--batch-mode", "--type", "luks2", "--uuid", ident,
                           "--label", "flint-root", "--sector-size", "4096",
                           *fl.params("FLINT_RANDOM_KEY_PBKDF_ARGS"), "--key-slot", PAIRING_SLOT,
                           "--key-file", fl.Secret(pair.key()), disk.part(4)], timeout=600)
        point("locked")
        if not self.stick.unlock(pair.key(), PAIRING_SLOT):
            raise Problem("spare-errors", SPARE_ERRORS)
        job.run(["mkfs.btrfs", "-q", "-f", "-L", "flint", self.stick.mapper], timeout=900)
        job.run(["udevadm", "settle", "--timeout=30"], ok=ANY)
        self.mount()
        job.quick(fl.run, ["btrfs", "subvolume", "create", self.top + "/@snapshots"], timeout=120)
        os.mkdir(self.received, 0o700)
        fs.sync_fs(job, self.top)
        # From here on an interrupted first backup carries on where it stopped.
        pair.save(state="ready-empty", partition=disk.parts[4].guid)
        point("formatted")

    # ---- After an interruption -----------------------------------------------------------------

    def numbers(self, folder):
        """The copies in a folder: {number}."""
        return {int(m.group(1)) for n in (os.listdir(folder) if os.path.isdir(folder) else [])
                if (m := re.fullmatch(r"(?:root|home)-(\d+)", n))}

    def recover(self):
        """Finish or undo what an earlier, interrupted run left on the spare."""
        job = self.job
        os.makedirs(self.received, mode=0o700, exist_ok=True)
        # The menu says which copy is the spare's (see the top of this file).
        n = menu_copy(self.stick.boot)
        old = fl.read_json(self.received + "/commit")       # (the note of Flint before 2026-12-12)
        if not n and old and isinstance(old.get("gen"), int):
            n = old["gen"]
        if n and self.unfinished(n):
            log(f"backup: finishing the switch to copy {n}, which was interrupted")
            self.roll_forward(n)
        else:
            self.throw_away_new()
        fl.remove_file(self.received + "/commit")
        live = fl.read_json(self.top + "/@/var/lib/flint/keyslots.json") or {}
        if self.pair["adding"] and (isinstance(live.get("password"), int) or not Subvolume(self.top + "/@").exists):
            self.drop_slots([s for s in self.pair["adding"]
                             if s not in (live.get("password"), live.get("recovery"), PAIRING_SLOT)])
            self.pair.save(adding=[])
        # The copy that was on its way may look complete without being it.
        if os.path.exists(self.arriving):
            name = (fl.read_json(self.arriving) or {}).get("name")
            for k in self.numbers(self.received):
                for kind in ("root", "home"):
                    if name in (None, f"{kind}-{k}"):       # (None: can't be read, so none is trusted)
                        fs.delete_subvolume(job, f"{self.received}/{kind}-{k}")
            fs.sync_fs(job, self.top)
            fl.remove_file(self.arriving)
        # Copies that never arrived completely are writable and have no ID yet.
        for n in self.numbers(self.received):
            for kind in ("root", "home"):
                path = f"{self.received}/{kind}-{n}"
                found = Subvolume(path)
                if found.exists and not (found.readonly and found.received):
                    fs.delete_subvolume(job, path)
        # Snapshots here that the spare has no copy of are of no use.
        for path in glob.glob(self.pair.snaps + "/*"):
            mine, there = Subvolume(path), Subvolume(os.path.join(self.received, os.path.basename(path)))
            if not there.exists or there.received != mine.sent_as:
                fs.delete_subvolume(job, path)
        proven = proven_on(self.top)
        if proven:
            self.pair.save(proven=proven)

    def kept(self):
        """The earlier states of Home on the spare: {number: when it was made}. (Not
        the two that this run needs: the copy it has now, and the new one.)"""
        return {k: made for k, made in earlier(self.top).items() if k != self.number}

    def note_dates(self):
        """made.json: from when each copy of Home on the spare is. Only of finished
        backups: the copy in use, and those before it. So it is written twice: just
        before the switch (the copy in use is about to become an earlier one, and a
        run cut off after the switch must not lose its date), and after it."""
        number, made = live_copy(self.top)
        dates = {str(k): m for k, m in earlier(self.top).items()}
        if number and made:
            dates[str(number)] = made
        with self.job.step():
            fl.write_json(self.received + "/made.json", dates)

    def unfinished(self, n):
        """The spare was switched to copy n (its menu says so): is anything of that
        switch still to do?"""
        if os.path.isdir(self.staging(n)):
            return True
        for live, kind in (("@home", "home"), ("@", "root")):
            want = Subvolume(f"{self.received}/{kind}-{n}").uuid
            if want and Subvolume(f"{self.top}/{live}").parent != want \
                    and Subvolume(f"{self.top}/{live}.new").parent == want:
                return True
        return False

    def throw_away_new(self):
        for name in ("@.new", "@home.new", "@snapshots.new"):
            fs.delete_subvolume(self.job, f"{self.top}/{name}")
        for path in glob.glob(f"{glob.escape(self.stick.boot)}/{STAGING}*"):
            with self.job.step():
                shutil.rmtree(path)

    def undo(self):
        """After a failure: put the spare back to its old copy now, if it can still
        be written to. If not, the next run does it (recover)."""
        job = self.job
        if self.committed or job.failure or not self.stick.mounted or not self.disk.same_disk():
            return              # (committed: the next run finishes it)
        was, job.cancelled = job.cancelled, False
        try:
            if menu_copy(self.stick.boot) == self.number:
                return          # (switched over already: the next run finishes it)
            self.throw_away_new()
            self.drop_slots(self.added_slots)
            fs.sync_fs(job, self.top)
        except (OSError, fl.LuksError, Problem, Cancelled) as e:
            log(f"backup: cleaning up after the failure: {e}")
        finally:
            job.cancelled = was

    # ---- Copying -------------------------------------------------------------------------------------

    def copy_everything(self):
        job, pair = self.job, self.pair
        known = self.numbers(pair.snaps) | self.numbers(self.received) | {live_copy(self.top)[0],
                                                                         (pair["last_ok"] or {}).get("gen", 0)}
        n = self.number = max(known) + 1
        os.makedirs(pair.snaps, mode=0o700, exist_ok=True)
        job.stage("snapshot")
        # Brave's profile is in memory while the person is signed in: the copy
        # gets what it holds now, not its last save (up to 5 minutes old).
        # Nothing to save, or no such service: go on.
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run(["systemctl", "reload", "flint-brave-profile@*.service"], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
        with packages_held_still(job):
            job.stage("snapshot")
            # What is saved from now on may miss this copy: (a little before) here
            # is what it covers.
            self.cutoff = now_text()
            self.left_out = nested_subvolumes(Places.home)
            if self.left_out:
                log(f"backup: left out, subvolumes of their own: {' '.join(self.left_out)[:2000]}")
            fs.snapshot(job, Places.root, f"{pair.snaps}/root-{n}", readonly=True)
            fs.snapshot(job, Places.home, f"{pair.snaps}/home-{n}", readonly=True)
            fs.sync_fs(job, Places.store)
            point("snapshotted")
            self.stage_boot()
            point("staged")
        parents = {kind: self.parent(kind) for kind in ("root", "home")}
        self.parents = {os.path.basename(path) for path in parents.values() if path}
        job.stage("estimate")
        expected, raw = self.estimate(parents)
        full = not any(parents.values())
        self.room_for(expected, full)
        job.stage("copy", total=expected or 0)
        for kind in ("root", "home"):
            self.copy(kind, parents[kind], expected, full)
        if raw and raw > 50 * MiB:
            pair.save(ratio=round(min(1.1, max(0.05, self.sent / raw)), 3))
        self.verify()
        point("verified")
        job.stage("boot")
        self.prepare_copy()
        point("prepared")
        with job.to_the_end():
            job.stage("finish")
            self.commit()
            self.tidy()

    def copy(self, kind, parent, expected, full):
        """Send one of the two snapshots. One unreadable file must not be the end of
        it: a failing stick is just when a backup is needed most. So the files that
        can't be read are found and left out, and it is sent once more.

        Nor must a wrong estimate, or none: if the spare fills up, what arrived goes,
        the oldest earlier state makes room, and it is sent once more. Each time
        something else must go (but for one time, see more_room), so this ends."""
        job, n, before = self.job, self.number, self.sent
        unread, full_ups, need = 0, 0, 0
        while True:
            free, begin, full_up = self.free(), time.monotonic(), False
            try:
                # "btrfs receive" calls a copy complete while the contents of its files
                # may still be on their way to the stick. Without this note, a stick
                # pulled out at that moment would keep a copy with empty files that
                # looks complete, and the next backups would build on it (recover).
                with filling_the_spare(), job.step():
                    fl.write_json(self.arriving, {"name": f"{kind}-{n}"})
                self.send(kind, parent)
                point(f"received-{kind}")
                with filling_the_spare():
                    fs.sync_fs(job, self.top)
                break
            except SpareFull as e:
                log(f"backup: the spare is full: {e}")
                full_up = True
                full_ups += 1
            except Problem as e:
                unread += 1
                if e.code != "main-errors" or unread == 3:
                    raise
            if not full_up:
                self.leave_out(kind, parent)
            # What has arrived isn't complete, and its room is needed.
            fs.delete_subvolume(job, f"{self.received}/{kind}-{n}")
            fs.sync_fs(job, self.top)
            arrived, self.sent = self.sent - before, before
            rest = None if expected is None else max(0, expected - before)
            if full_up:
                need = max(need, arrived, rest or 0)
                if rest is not None and arrived > rest:
                    expected = None         # (the estimate was wrong: show no share of it)
                self.more_room(need, free, full_ups == 1, full)
            else:
                self.room_for(rest, full)
            job.stage("copy", total=expected or 0)
        self.seconds += time.monotonic() - begin
        fl.remove_file(self.arriving)

    def leave_out(self, kind, parent):
        """Make the snapshot anew without the files that can't be read."""
        job, snap = self.job, f"{self.pair.snaps}/{kind}-{self.number}"
        bad = self.find_unreadable(snap, parent)
        log(f"backup: {len(bad)} files of {kind} can't be read")
        if not bad:
            return                      # (a slip of the stick or the port: try again)
        if len(bad) > MOST_UNREADABLE:
            raise Problem("main-errors", MAIN_ERRORS)
        work = snap + ".without"
        fs.delete_subvolume(job, work)
        fs.snapshot(job, snap, work)
        try:
            with job.step():
                for name in bad:
                    log(f"backup: left out, it can't be read: {shown(name)}")
                    os.unlink(os.path.join(work, name))
            fs.delete_subvolume(job, snap)
            fs.snapshot(job, work, snap, readonly=True)
        except OSError as e:
            raise Problem("main-errors", MAIN_ERRORS) from e
        finally:
            fs.delete_subvolume(job, work)
        fs.sync_fs(job, Places.store)
        self.bad[kind] += bad
        point("left-out")

    def find_unreadable(self, snap, parent):
        """Read every file that has to be sent, and note those that can't be:
        [names in the snapshot]. Not those the spare has already."""
        job, bad, seen, done = self.job, [], {}, 0
        job.stage("unreadable", total=space_to_copy() if not parent else 0)

        def lost(error):                # a folder: nothing in it can be copied or left out
            raise Problem("main-errors", MAIN_ERRORS) from error
        for folder, _, names in os.walk(snap, onerror=lost):
            for name in names:
                path = os.path.join(folder, name)
                rel = os.path.relpath(path, snap)
                try:
                    st = os.lstat(path)
                    if not stat.S_ISREG(st.st_mode):
                        continue
                    if parent:
                        with contextlib.suppress(OSError):
                            old = os.lstat(os.path.join(parent, rel))
                            if (old.st_ino, old.st_ctime_ns, old.st_size) == (st.st_ino, st.st_ctime_ns, st.st_size):
                                continue
                    if st.st_ino not in seen:
                        seen[st.st_ino] = True
                        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NOATIME | os.O_CLOEXEC)
                        try:
                            while data := os.read(fd, MiB):
                                done += len(data)
                                job.check()
                                job.progress(done)
                            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
                        except OSError:
                            seen[st.st_ino] = False
                            raise
                        finally:
                            os.close(fd)
                    elif not seen[st.st_ino]:
                        bad.append(rel)         # another name of the same file
                except OSError as e:
                    job.check()
                    if e.errno != errno.EIO:
                        log(f"backup: {shown(rel)}: {e.strerror}")
                    bad.append(rel)
                    if len(bad) > MOST_UNREADABLE:
                        return bad
        return bad

    def older_versions(self):
        """Of a file that can't be read here any more, the spare keeps the version it
        has. (Taken from its present copy into the new one; nothing is sent.)"""
        for kind, live, lead in (("home", "@home", ""), ("root", "@", "/")):
            for name in self.bad[kind]:
                old, folder = inside(f"{self.top}/{live}", name), inside(f"{self.top}/{live}.new",
                                                                        os.path.dirname(name) or ".")
                if not os.path.dirname(name):
                    folder = f"{self.top}/{live}.new"
                kept = False
                with contextlib.suppress(OSError, fl.LuksError):
                    if old and folder and stat.S_ISREG(os.lstat(old).st_mode):
                        with self.job.step():
                            fl.run(["cp", "--reflink=auto", "--preserve=all", "--no-dereference", "--", old,
                                    os.path.join(folder, os.path.basename(name))], timeout=1800)
                        kept = True
                self.unreadable["older" if kept else "gone"].append(lead + shown(name))

    def parent(self, kind):
        """The newest snapshot that both sticks have: only what changed since then
        must be sent. Found from the file systems' own IDs, so a wrong note can
        cost time, never a wrong copy."""
        for k in sorted(self.numbers(self.pair.snaps) & self.numbers(self.received), reverse=True):
            mine, there = Subvolume(f"{self.pair.snaps}/{kind}-{k}"), Subvolume(f"{self.received}/{kind}-{k}")
            if mine.exists and there.exists and mine.readonly and there.readonly \
                    and there.received and there.received == mine.sent_as:
                return mine.path
        return None

    def estimate(self, parents):
        """(bytes that will be sent, the same before compression), about."""
        used = space_to_copy()
        if not any(parents.values()):
            return used, 0
        raw = 0
        for kind, parent in parents.items():
            more = self.measure(f"{self.pair.snaps}/{kind}-{self.number}", parent)
            if more is None:
                return None, 0
            raw += more
        return min(used, int(raw * (self.pair["ratio"] or 0.6)) + MiB), raw

    def measure(self, source, parent):
        """How much changed since `parent`, from the list of changes alone."""
        job, total, rest = self.job, 0, b""
        with tempfile.TemporaryFile() as errors:
            send = job.start(["btrfs", "send", "--quiet", "--no-data", *(["-p", parent] if parent else []), source],
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors)
            dump = None
            try:
                dump = job.start(["btrfs", "receive", "--dump"], stdin=send.stdout, stdout=subprocess.PIPE,
                                 stderr=errors)
                send.stdout.close()
                end = time.monotonic() + 300
                while True:
                    job.check()
                    if time.monotonic() > end:
                        log("backup: measuring the changes took too long")
                        return None
                    if not select.select([dump.stdout], [], [], 0.5)[0]:
                        continue
                    data = os.read(dump.stdout.fileno(), MiB)
                    if not data:
                        break
                    *lines, rest = (rest + data).split(b"\n")
                    total += sum(map(parse_length, lines))
                return total if send.wait(60) == 0 and dump.wait(60) == 0 else None
            except subprocess.TimeoutExpired:
                return None
            finally:
                for p in (send, dump):
                    if p:
                        job.stop(p)

    def free(self):
        st = os.statvfs(self.top)
        return st.f_bavail * st.f_frsize

    def can_go(self):
        """What the spare can do without, in the order in which it goes: copies that
        interrupted runs left and nothing builds on, then the earlier states of
        Home, the oldest first. Never the copy in use, the new one, or one that the
        new one is made from (it may be older than the copy in use, or newer)."""
        live, kept = live_copy(self.top)[0], self.kept()
        stay = self.parents | {f"{kind}-{k}" for kind in ("root", "home") for k in (live, self.number)}
        names = [f"home-{k}" for k in sorted(kept)]
        if live or not os.path.isdir(self.top + "/@"):      # (else: which one is in use isn't known)
            names = [f"{kind}-{k}" for k in sorted(self.numbers(self.received)) for kind in ("root", "home")
                     if kind == "root" or k not in kept] + names
        return [n for n in names if n not in stay and os.path.isdir(f"{self.received}/{n}")]

    def let_one_go(self):
        """Make some room on the spare. False if nothing is left that can go."""
        names = self.can_go()
        if not names:
            return False
        log(f"backup: making room on the spare: {names[0]} goes")
        self.job.stage("tidying")
        fs.delete_subvolume(self.job, f"{self.received}/{names[0]}")
        fs.sync_fs(self.job, self.top)
        fs.wait_for_space(self.job, self.top)
        return True

    def too_full(self, needed, full):
        log(f"backup: {self.free()} bytes free on the spare, {needed} needed")
        if full and Subvolume(self.top + "/@").exists:
            return Problem("too-full-erase", "Your spare stick has no room for a complete new copy next to the old "
                           "one. You can erase the spare and make a new copy, or use a bigger stick.")
        return Problem("too-full", TOO_FULL)

    def room_for(self, expected, full):
        """Before something is sent: is there room for it, by the estimate?"""
        if expected is None or self.free() >= expected + GiB:
            return
        # What an interrupted run left was deleted a moment ago and may still count.
        log(f"backup: {self.free()} bytes free on the spare, {expected} needed; waiting for deleted copies")
        self.job.stage("tidying")
        fs.wait_for_space(self.job, self.top)
        # Earlier states are only kept while there is room. The oldest goes first.
        while self.free() < expected + GiB:
            if not self.let_one_go():
                raise self.too_full(expected, full)

    def more_room(self, need, before, first, full):
        """The spare was full before everything had arrived, whatever the estimate
        said. The byte count in the send stream doesn't tell us how much space
        the spare actually needs. Try again after dropping just one state.
        Once per copy, space from pending deletions alone can justify a retry."""
        self.job.stage("tidying")
        fs.wait_for_space(self.job, self.top)
        if not (first and self.free() >= before + GiB // 4) and not self.let_one_go():
            raise self.too_full(need, full)

    def send(self, kind, parent):
        """btrfs send | btrfs receive, with us in between to count."""
        job, source = self.job, f"{self.pair.snaps}/{kind}-{self.number}"
        log(f"backup: sending {kind}-{self.number}" + (f" (changes since {os.path.basename(parent)})" if parent else ""))
        with tempfile.TemporaryFile() as send_says, tempfile.TemporaryFile() as receive_says:
            send = job.start(["btrfs", "send", "--quiet", "--proto", "2", "--compressed-data",
                              *(["-p", parent] if parent else []), source],
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=send_says)
            receive = None
            try:
                receive = job.start(["btrfs", "receive", "--quiet", self.received], stdin=subprocess.PIPE,
                                    stdout=subprocess.DEVNULL, stderr=receive_says)
                for pipe in (send.stdout, receive.stdin):
                    with contextlib.suppress(OSError):
                        fcntl.fcntl(pipe, fcntl.F_SETPIPE_SZ, MiB)
                broken = False
                while True:
                    job.check()
                    if not select.select([send.stdout], [], [], 0.5)[0]:
                        continue
                    data = os.read(send.stdout.fileno(), MiB)
                    if not data:
                        break
                    view = memoryview(data)
                    try:
                        while view:
                            view = view[os.write(receive.stdin.fileno(), view):]
                    except BrokenPipeError:
                        broken = True
                        break
                    self.sent += len(data)
                    job.progress(self.sent)
                receive.stdin.close()
                if broken:
                    job.stop(send)
                # (It still has to write what's in its hands.)
                while receive.poll() is None or send.poll() is None:
                    job.check()
                    time.sleep(0.2)
            finally:
                for p in (send, receive):
                    if p:
                        job.stop(p)
            job.check()

            def says(f):
                f.seek(0)
                return f.read().decode("utf-8", "replace").strip()[-600:]
            words, other = says(send_says), says(receive_says)
        if send.returncode != 0 and not broken:
            log(f"backup: send: {words}")
            if "Input/output error" in words or "rror -5" in words:
                raise Problem("main-errors", MAIN_ERRORS)
            raise fl.LuksError(f"btrfs send failed (status {send.returncode}): {words}")
        if receive.returncode != 0:
            with filling_the_spare():
                raise fl.LuksError(f"btrfs receive failed (status {receive.returncode}): {other}")
        mine, there = Subvolume(source), Subvolume(f"{self.received}/{kind}-{self.number}")
        if not (there.exists and there.readonly and there.received == mine.sent_as):
            raise fl.LuksError(f"{kind}-{self.number} did not arrive completely")

    # ---- Checking the copy ----------------------------------------------------------------------------

    def verify(self):
        """Read the whole spare back and compare every checksum."""
        job, top = self.job, self.top
        job.stage("verify", total=1000)
        last = [time.monotonic()]

        def cancel_scrub():
            fl.run(["btrfs", "scrub", "cancel", top], timeout=120, ok=ANY)

        def tick():
            if time.monotonic() - last[0] < 3:
                return
            last[0] = time.monotonic()
            text = fl.run(["btrfs", "scrub", "status", "--raw", top], timeout=60, ok=ANY).stdout
            found = re.search(r"Bytes scrubbed:\s+\d+\s+\((\d+(?:\.\d+)?)%\)", text)
            if found:
                job.progress(int(float(found.group(1)) * 10))
        what = "start"
        for _ in range(50):
            slept = job.slept
            job.before_pause = cancel_scrub
            with tempfile.TemporaryFile() as says:
                p = job.start(["btrfs", "scrub", what, "-B", top], hold=False, stdin=subprocess.DEVNULL,
                              stdout=says, stderr=subprocess.STDOUT)
                try:
                    while True:
                        try:
                            p.wait(0.5)
                            break
                        except subprocess.TimeoutExpired:
                            job.check()
                            tick()
                except BaseException:
                    cancel_scrub()      # (the program ends only when the kernel has stopped)
                    raise
                finally:
                    job.stop(p)
                    job.before_pause = None
                says.seek(0)
                words = says.read().decode("utf-8", "replace").strip()
            job.check()
            if p.returncode == 0:
                break
            if job.slept != slept:
                what = "resume"         # stopped for sleep: carry on from there
                continue
            if what == "resume" and p.returncode == 2:
                what = "start"          # nothing to resume: to be sure, from the beginning
                continue
            log(f"backup: scrub ended with status {p.returncode}: {words}")
            raise Problem("spare-errors", SPARE_ERRORS)
        else:
            raise Problem("failed", "The copy couldn't be checked, because the PC kept going to sleep.")
        status, out, _ = job.run(["btrfs", "device", "stats", "--check", top], ok=ANY)
        if status:
            log("backup: the spare made errors: " + " ".join(out.split()))
            raise Problem("spare-errors", SPARE_ERRORS)

    # ---- Making the copy a system of its own -------------------------------------------------------------

    def stage_boot(self):
        """Copy /boot into a folder of its own on the spare's /boot. Files that the
        spare already has take no extra room."""
        job, target = self.job, self.staging()
        with job.step():
            os.makedirs(target, mode=0o755, exist_ok=True)
        rules = [f"--exclude=/{n}" for n in BOOT_OWN] + [f"--exclude=/{STAGING}*", "--exclude=*.flint-new",
                                                        "--exclude=*.new", "--exclude=*.flint-switch"]
        # A file that neither Flint nor a package put there isn't copied: the spare
        # must not get what someone left on this stick's unencrypted part.
        for name in fl.run(["/usr/lib/flint/boot-files", "strangers"], timeout=600).stdout.splitlines():
            log(f"backup: not copied to the spare: {name}")
            rules.append("--exclude=/" + re.sub(r"([*?\[\\])", r"\\\1", name.removeprefix("boot/")))
        try:
            job.run(["rsync", "-aHx", "--delete", "--numeric-ids", *rules, f"--link-dest={self.stick.boot}/",
                     f"{Places.boot}/", f"{target}/"], timeout=3600)
        except fl.LuksError as e:
            if "No space left" in str(e) or "(28)" in str(e):
                raise Problem("too-full", "The start-up part of your spare stick is full. Erase the spare and start "
                              "again.") from e
            raise
        fs.sync_boot(job, self.stick.boot)
        # Read it back from the stick. (Nothing else would notice a bad block here:
        # this file system has no checksums for files.)
        for name in tree(target)[1]:
            job.check()
            mine, there = os.path.join(Places.boot, name), os.path.join(target, name)
            if os.path.islink(mine):
                continue
            try:
                right = digest(mine)
            except OSError as e:
                raise Problem("main-errors", MAIN_ERRORS) from e
            if digest(there, fresh=True) == right:
                continue
            log(f"backup: {name} on the spare's /boot is damaged; copying it again")
            with job.step():
                os.unlink(there)
                shutil.copy2(mine, there)
                fl.run(["sync", there], timeout=600)
            if digest(there, fresh=True) != right:
                raise Problem("spare-errors", SPARE_ERRORS)

    def prepare_copy(self):
        """@.new and @home.new, with the spare's own IDs, keys and start-up files.
        The spare still starts with its old copy."""
        job, n, stick = self.job, self.number, self.stick
        for new in ("@.new", "@home.new"):
            fs.delete_subvolume(job, f"{self.top}/{new}")
        fs.snapshot(job, f"{self.received}/home-{n}", f"{self.top}/@home.new")
        fs.snapshot(job, f"{self.received}/root-{n}", f"{self.top}/@.new")
        new = f"{self.top}/@.new"
        self.older_versions()
        mine, disk = fs.own(), self.disk
        own_fs = fl.run(["findmnt", "-n", "-o", "UUID", "--target", Places.root], timeout=60).stdout.strip()
        old_ids = ids_of(mine, fl.luks_uuid(fl.device()), own_fs)
        new_ids = ids_of(disk, self.pair.id, stick.fsid())
        if set(old_ids.values()) & set(new_ids.values()):
            raise Problem("same-stick", "The two sticks have the same IDs. Erase the spare and start again.")
        self.give_ids(new, old_ids, new_ids)
        self.write_menus()
        self.forget_this_stick(new)
        self.sync_keys(new)
        self.note_dates()
        self.keep_header(mine, fl.device(), old_ids["luks"], f"{new}/var/lib/flint/sticks", own_fs,
                         fl.read_keyslots(), read_text(os.path.join(Places.root, "etc/flint/boot-keyboard")))
        folder = f"{new}/var/lib/flint/backup"
        with job.step():
            os.makedirs(folder, mode=0o755, exist_ok=True)
            fl.write_json(folder + "/origin.json", {"self": self.pair.id, "copy_of": old_ids["luks"], "gen": n,
                                                    "made": self.cutoff or now_text()}, 0o644)
            # The spare makes its own start-up menu when it starts for the first time.
            fl.write_file(folder + "/boot-pending", "")
        disk.check(free=False)
        stick.mount_esp()
        job.watch.mounts.append(stick.esp)
        try:
            # Later runs only put right what is old or damaged (--check): writing the
            # start-up code anew each time would be one more moment to go wrong.
            job.run(["/usr/lib/flint/install-bootloader", "--disk", disk.path, "--boot", stick.boot,
                     "--esp", stick.esp, "--check" if self.pair.last_ok else "--force", "--quiet"], timeout=1800)
            self.clear_strangers()
            self.list_boot_files(new)
            job.run(["sync", "--file-system", stick.esp], timeout=600)
        finally:
            job.watch.mounts.remove(stick.esp)
            stick.unmount(stick.esp)
        job.watch.renew()
        point("bootloader")

    def give_ids(self, new, old_ids, new_ids):
        """Replace this stick's IDs by the spare's, and check the result."""
        job = self.job
        changed = []
        # All settings files: whatever names this stick must name the spare there.
        # (The short EFI ID could be in a text by chance; only /etc/fstab has it.)
        names = [n for n in old_ids if n != "esp"]
        for folder, _, files in os.walk(new + "/etc"):
            for name in files:
                path = os.path.join(folder, name)
                job.check()
                found = os.lstat(path)
                if not stat.S_ISREG(found.st_mode) or found.st_size > 4 * MiB:
                    continue
                with open(path, "rb") as f:
                    data = f.read()
                with contextlib.suppress(UnicodeDecodeError):
                    text = data.decode("utf-8")
                    fstab = os.path.relpath(path, new) == "etc/fstab"
                    if has_ids(text, old_ids, None if fstab else names):
                        self.rewrite(path, text, old_ids, new_ids)
                        changed.append(os.path.relpath(path, new))
        state = inside(new, "var/lib/flint/handover/state")
        if state and os.path.isfile(state):
            self.rewrite(state, open(state, encoding="utf-8").read(), old_ids, new_ids)
        menu = self.staging() + "/grub/grub.cfg"
        with open(menu, encoding="utf-8") as f:
            text = f.read()
        # "Undo the last update" isn't copied, so the spare has none to offer.
        text = re.sub(r"^menuentry [^\n]*--id flint-undo\b.*?^}\n", "", text, flags=re.MULTILINE | re.DOTALL)
        self.rewrite(menu, text, old_ids, new_ids)

        def must(path, *ids):
            with open(path, encoding="utf-8") as f:
                content = f.read()
            if has_ids(content, old_ids) or any(i not in has_ids(content, new_ids) for i in ids):
                raise Problem("failed", f"The copy's {os.path.basename(path)} couldn't be prepared.")
        log(f"backup: IDs changed in {', '.join(sorted(changed))}")
        must(new + "/etc/fstab", "filesystem")
        with open(new + "/etc/fstab", encoding="utf-8") as f:
            table = f.read()
        if not has_ids(table, new_ids, ("boot", "part3")):
            raise Problem("failed", "The copy's list of drives couldn't be prepared.")
        must(new + "/etc/default/grub.d/20-flint-root.cfg", "luks")
        must(menu, "luks", "filesystem", "boot")
        job.run(["/usr/lib/flint/check-grub-cfg", menu], env={"FLINT_BOOT": self.staging()})

    def write_menus(self):
        """Copy N's two menus. Both name N (flint.gen=N). The switch puts the first
        in place: it loads N's kernels from N's folder, where they are already. The
        second is the final one, for when they are in /boot itself."""
        staging, n = self.staging(), self.number
        menu = staging + "/grub/grub.cfg"
        found = os.lstat(menu)
        with open(menu, encoding="utf-8") as f:
            text = f.read()
        for path, folder in ((staging + "/" + SWITCH_MENU, os.path.basename(staging)), (menu, None)):
            with self.job.step():
                fl.write_file(path, mark_menu(text, n, folder), stat.S_IMODE(found.st_mode), found.st_uid,
                              found.st_gid)
            self.job.run(["/usr/lib/flint/check-grub-cfg", path], env={"FLINT_BOOT": staging})

    def rewrite(self, path, text, old_ids, new_ids):
        found = os.lstat(path)
        text = swap_ids(text, old_ids, new_ids)
        if path.endswith(("/20-flint-root.cfg", "/grub.cfg")):
            # (Test images only: their public key file doesn't open a spare.)
            text = re.sub(r"[ \t]*\brd\.luks\.key=[^\s\"']+", "", text)
        with self.job.step():
            fl.write_file(path, text, stat.S_IMODE(found.st_mode), found.st_uid, found.st_gid)

    def forget_this_stick(self, new):
        """Remove from the copy what is only true for this stick or this moment."""
        job = self.job
        names = [
            # updates that were waiting or under way (as in flint-undo-swap)
            "system-update", "var/lib/PackageKit/prepared-update", "var/lib/PackageKit/offline-update-action",
            "var/lib/PackageKit/offline-update-competed", "etc/apt/apt.conf.d/95flint-fast",
            *(f"var/lib/flint/updates/{n}" for n in ("prepared-update", "after", "rearm", "dpkg-running", "fast",
                                                     "repair-online", "need-start", "undone")),
            "usr/local/share/applications/org.flint.undo.desktop",
            # about this stick and how it was started
            *(f"var/lib/flint/{n}" for n in (
                "password-change.json", "recovery-tries", "boot-files.sha256", "boot-files.busy", "boot-files.found", "backup-status.json",
                "backup/last-success", "backup/origin.previous.json", "boots.log", "spare-proven",
                "session-running", "last-unclean", "health/scrub.json", "health/usb-resets.json",
                "health/reserve-released")),
            "var/lib/systemd/random-seed",
        ]
        for pattern in ("var/lib/flint/updates/notices/*.json", "var/lib/btrfs/*"):
            names += [os.path.relpath(p, new) for p in glob.glob(os.path.join(glob.escape(new), pattern))]
        with job.step():
            for name in names:
                folder = inside(new, os.path.dirname(name)) if os.path.dirname(name) else new
                if not folder:
                    continue
                path = os.path.join(folder, os.path.basename(name))
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path)
                else:
                    with contextlib.suppress(FileNotFoundError, NotADirectoryError):
                        os.unlink(path)
            # Downloaded packages live in a part of their own, which isn't copied.
            cache = inside(new, "var/cache/apt/archives")
            if cache and os.path.isdir(os.path.dirname(cache)):
                if os.path.isdir(cache) and os.lstat(cache).st_ino != 256:
                    shutil.rmtree(cache)
                if not os.path.exists(cache):
                    fl.run(["btrfs", "subvolume", "create", cache], timeout=120)
                    os.mkdir(cache + "/partial", 0o700)
                    with contextlib.suppress(LookupError):
                        shutil.chown(cache + "/partial", "_apt", "root")

    def sync_keys(self, new):
        """The spare opens with today's password (and recovery key). New keys are
        added now, each in a keyslot that is free; no key the spare has now is
        touched before the new copy is in place (tidy removes the old ones). So a
        run cut off at any point leaves the spare opening with all its present
        keys, a recovery key made on the spare itself included."""
        job, dev, key = self.job, self.disk.part(4), self.pair.key()
        here = fl.read_keyslots()
        there = fl.read_json(self.top + "/@/var/lib/flint/keyslots.json") or {}
        present = fl.slots(fl.header(dev))
        taken = {int(n) for n in fl.header(dev).get("keyslots", {})}

        def settle(secret, now, choice):
            """The slot that holds `secret`: the present one, or a new one."""
            if now in present and fl.opens(dev, now, secret):
                return now
            spare = [s for s in range(32) if s not in (PAIRING_SLOT, *PASSWORD_SLOTS, *RECOVERY_SLOTS)]
            slot = next((s for s in (*choice, *spare) if s not in taken), None)
            if slot is None:
                raise Problem("spare-errors", "Your spare stick's lock has no room for another key. Erase the spare "
                              "and start again.")
            taken.add(slot)
            self.added_slots.append(slot)
            self.pair.save(adding=self.added_slots)
            job.quick(fl.add_slot, dev, slot, secret, key, PAIRING_SLOT)
            return slot
        slot = there.get("password")
        if self.password is not None:
            slot = settle(self.password, slot, PASSWORD_SLOTS)
            job.quick(fl.set_priority, dev, slot, "prefer")
        if slot not in fl.slots(fl.header(dev)):
            raise Problem("need-password", "Type your Flint password, so your spare stick can be opened with it.")
        recovery, text = None, pc.recovery_key(here) if here else None
        if text:
            recovery = settle(text, there.get("recovery"), RECOVERY_SLOTS)
        # Which of this stick's recovery keys (by its count, never the key) the
        # spare has once this run is complete; tidy() notes it. None: not today's,
        # because Flint has lost its copy of the key's text.
        self.recovery_count = recovery_count(here) if here and (here["recovery"] is None or text) else None
        if here and here["recovery"] is not None and not text:
            log("backup: no copy of the recovery key here, so the spare can't get it")
        keep = {slot, recovery, PAIRING_SLOT}
        self.old_slots = [s for s in fl.slots(fl.header(dev)) if s not in keep]
        record = fl.new_keyslots(self.pair.id, slot)
        record.update(recovery=recovery, pairing=[PAIRING_SLOT], discard=list(self.old_slots),
                      generation=here["generation"] if here else 1,
                      recovery_confirmed=here["recovery_confirmed"] if here else True,
                      recovery_generation=recovery_count(here))
        self.keyslots = record
        with job.step():
            fl.write_json(new + "/var/lib/flint/keyslots.json", record)
        point("keys")

    def drop_slots(self, numbers):
        for slot in numbers:
            self.job.quick(fl.kill_slot, self.disk.part(4), slot, PAIRING_SLOT, self.pair.key())

    def keep_header(self, disk, dev, ident, folder, filesystem, keyslots, keyboard):
        """A copy of one stick's encryption header inside the other one's encrypted
        space, for "Repair the lock" (backup.md §14.1). With what that stick's
        own records said about it then (its keyslots.json and start-up keyboard),
        so that a repair can tell a damaged lock from a later password change,
        and put those records right."""
        hdr = fl.header(dev)
        wanted = hdr.get("config", {}).get("requirements", {}).get("mandatory", [])
        if wanted or len(hdr.get("segments", {})) != 1:
            return                      # in the middle of being encrypted anew
        job = self.job
        with job.step():
            os.makedirs(folder, mode=0o700, exist_ok=True)
            path = f"{folder}/{ident}.luksheader"
            tmp = path + ".new"
            with contextlib.suppress(FileNotFoundError):
                os.unlink(tmp)
            fl.run(["cryptsetup", "luksHeaderBackup", "--header-backup-file", tmp, dev], timeout=600)
            os.chmod(tmp, 0o600)
            if os.path.exists(path) and digest(path) == digest(tmp):
                os.unlink(tmp)          # spare the stick 16 MB of writing
            else:
                fl.run(["sync", tmp], timeout=600)
                fl.rename_file(tmp, path)
            part = disk.parts[4]
            fl.write_json(f"{folder}/{ident}.geometry", {
                "start": part.start, "size": part.size, "sector": disk.sector, "luks": ident, "partition": part.guid,
                "disk": disk.guid, "serial": disk.serial, "name": disk.model, "filesystem": filesystem,
                "generation": (keyslots or {}).get("generation", 0), "keyslots": keyslots,
                "keyboard": keyboard, "made": now_text()})

    def clear_strangers(self):
        """Of the folders that aren't copied (GRUB's own, and the EFI partition): what
        isn't Flint's goes, so that it doesn't get onto the spare's list."""
        stick = self.stick
        names = fl.run(["/usr/lib/flint/boot-files", "strangers", "--list", "/dev/null", "--boot", stick.boot,
                        "--esp", stick.esp], timeout=600).stdout.splitlines()
        for name in names:
            place, _, rest = name.partition("/")
            path = inside(stick.boot if place == "boot" else stick.esp, rest)
            if re.match(r"boot/grub/(i386-pc|x86_64-efi|fonts)/|esp/", name) and path and os.path.isfile(path):
                log(f"backup: on the spare, not put there by Flint: {name}; removed")
                with self.job.step():
                    os.unlink(path)

    def list_boot_files(self, new):
        """The spare's own list of right start-up files (boot-files compare)."""
        stick, disk = self.stick, self.disk
        names = fl.run(["/usr/lib/flint/boot-files", "names", "--boot", stick.boot, "--esp", stick.esp,
                        "--disk", disk.path], timeout=120).stdout.split("\n")
        names = {n for n in names if re.match(r"boot/grub/(i386-pc|x86_64-efi|fonts)/|boot/grub/flint-bios\.version$|esp/|disk/", n)}
        staged = [n for n in tree(self.staging())[1] if not n.startswith("grub/flint-graphics/")]
        lines = [f"{digest(os.path.join(self.staging(), n))}  boot/{n}" for n in staged
                 if not os.path.islink(os.path.join(self.staging(), n))]
        for name in sorted(names):
            if name == "disk/mbr":
                with open(disk.path, "rb") as f:
                    total = hashlib.sha256(f.read(440)).hexdigest()
            elif name == "disk/bios-boot":
                total = digest(os.path.realpath(disk.part(1)))
            else:
                place, rest = name.split("/", 1)
                total = digest(os.path.join(stick.boot if place == "boot" else stick.esp, rest))
            lines.append(f"{total}  {name}")
        with self.job.step():
            fl.write_file(new + "/var/lib/flint/boot-files.sha256", "\n".join(lines) + "\n")

    # ---- Changing over ----------------------------------------------------------------------------------

    def commit(self):
        """The switch: from here on the spare starts copy N, whatever happens."""
        job, boot = self.job, self.stick.boot
        fs.sync_fs(job, self.top)
        # No start to remember, no failed starts: they were the old copy's. (Fine
        # for the old copy too, if the switch doesn't happen.)
        with job.step():
            empty = boot + "/grub/grubenv.flint-new"
            with contextlib.suppress(FileNotFoundError):
                os.unlink(empty)
            fl.run(["grub-editenv", empty, "create"], timeout=60)
            os.replace(empty, boot + "/grub/grubenv")
        # GRUB must find everything the new menu names before it can find the menu.
        settle_boot(job, boot)
        self.committed = True           # from here on nothing may be undone
        with job.step():
            put_link(f"{self.staging()}/{SWITCH_MENU}", boot + "/grub/grub.cfg")
        point("menu-written")
        settle_boot(job, boot)
        point("switched")
        self.roll_forward(self.number)

    def roll_forward(self, n):
        """Put copy N in place, after the switch. Every step can be repeated; after
        a power cut the next run comes here again. At every moment the spare
        starts copy N as a whole: until the final menu is in place it starts N's
        kernels from N's folder, and its initramfs puts N's @ and @home in place
        if this didn't get to it."""
        job, top = self.job, self.top
        staging = self.staging(n)
        for live, new, kind in (("@home", "@home.new", "home"), ("@", "@.new", "root")):
            want = Subvolume(f"{self.received}/{kind}-{n}").uuid
            now, ready = Subvolume(f"{top}/{live}"), Subvolume(f"{top}/{new}")
            if want and now.exists and now.parent == want:
                continue                # already in place
            if not want or not ready.exists or ready.parent != want:
                raise Problem("damaged", "Your spare stick was left in a state Flint doesn't recognise. Erase the "
                              "spare and start again.")
            if now.exists:
                fs.exchange(job, ready.path, now.path)
            else:
                with job.step():
                    os.rename(ready.path, now.path)
            fs.sync_fs(job, top)
            point(f"switched-{kind}")
        if os.path.isfile(staging + "/grub/grub.cfg"):
            self.boot_settle(staging)
        with job.step():
            for path in glob.glob(f"{glob.escape(self.stick.boot)}/{STAGING}*"):
                shutil.rmtree(path)
        for new in ("@.new", "@home.new"):      # now the previous copy
            fs.delete_subvolume(job, f"{top}/{new}")
        point("cleaned")

    def boot_settle(self, staging):
        """Copy N's start-up files from its folder into /boot itself; then its final
        menu; then what belonged to the previous copy goes."""
        job, boot = self.job, self.stick.boot
        folders, files = tree(staging)
        with job.step():
            for name in folders:
                os.makedirs(os.path.join(boot, name), mode=0o755, exist_ok=True)
            for name in files:
                a, b = os.path.join(staging, name), os.path.join(boot, name)
                if name != "grub/grub.cfg" and not same_file(a, b):
                    put_link(a, b)
        settle_boot(job, boot)
        point("boot-filled")
        with job.step():
            if not same_file(staging + "/grub/grub.cfg", boot + "/grub/grub.cfg"):
                put_link(staging + "/grub/grub.cfg", boot + "/grub/grub.cfg")
        settle_boot(job, boot)
        point("boot-replaced")
        with job.step():
            for name in set(tree(boot)[1]) - set(files):
                os.unlink(os.path.join(boot, name))
            for name in sorted(set(tree(boot)[0]) - set(folders), reverse=True):
                with contextlib.suppress(OSError):
                    os.rmdir(os.path.join(boot, name))
            # Out of the way in one step first: a half-deleted folder must never be
            # taken for the list of what belongs into /boot.
            os.rename(staging, staging + "-done")
        fs.sync_boot(job, boot)
        point("boot-done")

    # ---- Afterwards ------------------------------------------------------------------------------------------

    def tidy(self):
        """The new copy is in place. Remove what's left of the old one, and note
        what the next run needs to know."""
        job, pair, top, n = self.job, self.pair, self.top, self.number
        self.drop_slots(self.old_slots)
        self.keyslots["discard"] = []
        with job.step():
            fl.write_json(top + "/@/var/lib/flint/keyslots.json", self.keyslots)
        # Of the copies before it only the files stay, of the last few, while there is
        # room: at most one state goes here for lack of it, because its room is free
        # only later. (Where the next backup needs more, room_for() makes it.)
        kept, st = list(self.kept()), os.statvfs(top)
        stay = kept[:KEEP_EARLIER]
        if len(stay) == len(kept) and stay and st.f_bavail < st.f_blocks // 7:
            stay.pop()
        for k in self.numbers(self.received) - {n}:
            fs.delete_subvolume(job, f"{self.received}/root-{k}")
            if k not in stay:
                fs.delete_subvolume(job, f"{self.received}/home-{k}")
        self.note_dates()
        # The spare's own undo copies belong to the system that was just replaced.
        if not os.path.isdir(top + "/@snapshots") or os.listdir(top + "/@snapshots"):
            fs.delete_subvolume(job, top + "/@snapshots.new")
            with job.step():
                fl.run(["btrfs", "subvolume", "create", top + "/@snapshots.new"], timeout=120)
            if os.path.isdir(top + "/@snapshots"):
                fs.exchange(job, top + "/@snapshots.new", top + "/@snapshots")
                fs.delete_subvolume(job, top + "/@snapshots.new")
            else:
                os.rename(top + "/@snapshots.new", top + "/@snapshots")
        fs.sync_fs(job, top)
        point("tidied")
        ks = fl.read_keyslots()
        pair.save(state="ready", name=self.disk.model, serial=self.disk.serial, adding=[],
                  partition=self.disk.parts[4].guid, errors=False, last_error=None,
                  last_ok={"gen": n, "at": self.cutoff or now_text(), "bytes": self.sent},
                  password_generation=ks["generation"] if ks else None,
                  generations={"n": n, "root": Subvolume(top + "/@").generation,
                               "home": Subvolume(top + "/@home").generation},
                  **self.recovery_record(ks))
        fs.sync_fs(job, Places.store)
        point("recorded")
        for path in glob.glob(pair.snaps + "/*"):
            if not path.endswith(f"-{n}"):
                fs.delete_subvolume(job, path)
        try:
            self.keep_header(self.disk, self.disk.part(4), pair.id, state_file("sticks"), self.stick.fsid(),
                             self.keyslots, read_text(os.path.join(Places.root, "etc/flint/boot-keyboard")))
            pair.save(header_stale=False)
        except (fl.LuksError, OSError) as e:
            log(f"backup: no copy of the spare's lock this time: {e}")      # the backup itself is complete
            pair.save(header_stale=True)

    def recovery_record(self, ks):
        """For the spare's record, once its new copy and keys are in place (the
        keys were tested as they were added, and the old ones are gone): the
        count of this stick's recovery key that the spare has now. Only a run
        that got here clears the warning; one cut off before keeps it."""
        synced = getattr(self, "recovery_count", None)
        if not ks:
            return {}
        if synced is not None and synced == recovery_count(ks):
            return {"recovery_synced": synced, "recovery_stale": False}
        return {"recovery_stale": True}

    def become_a_main_stick(self):
        """Flint runs from a spare and just made a spare of its own: from now on it's
        a main stick. What it kept for its old main stick isn't needed."""
        here = origin()
        if not here:
            return
        folder = state_file("backup")
        try:
            fl.rename_file(folder + "/origin.json", folder + "/origin.previous.json")
            with own_top() as top:
                for path in glob.glob(top + "/.flint-backup/*-*"):
                    fs.delete_subvolume(self.job, path)
            write_status()
        except (fl.LuksError, OSError, Problem, Cancelled) as e:
            log(f"backup: {e}")


TOO_FULL = "Your spare stick is too full to make a new backup while keeping the old one. Use a bigger stick."
SPARE_ERRORS = ("The spare stick made errors while Flint was writing or checking the copy. It may be worn out or "
                "faulty. Please use a different stick.")
MAIN_ERRORS = ("Parts of the Flint stick you are using can't be read any more: it is failing. Copy your most important "
               "files to another drive now. If you have a spare stick with an older backup, start your PC from that one, "
               "plug this stick in there, and choose \"Check or repair another Flint stick\".")


# --- Looking after the main stick (daily, and before each run) ----------------------------------------------

# Less than this free on the main stick, and the snapshots kept for the next
# backups go. (No share of the stick's size: "a tenth" was 12 GB of a 128 GB stick,
# and made every backup of a well-filled one a complete copy.)
NEARLY_FULL = 3 * GiB


@contextlib.contextmanager
def own_top():
    """The top of the file system that Flint is running from."""
    where = os.path.join(fs.Paths.work, "own")
    source = fl.run(["findmnt", "-n", "-v", "-o", "SOURCE", "--target", Places.root], timeout=60).stdout.strip()
    os.makedirs(where, mode=0o700, exist_ok=True)
    fl.run(["mount", "-t", "btrfs", "-o", "subvolid=5,noatime,nodev,nosuid,noexec", source, where], timeout=120)
    try:
        yield where
    finally:
        fl.run(["umount", where], timeout=300)


def release_earlier(job):
    """Flint runs from a spare, whose earlier states of Home hold on to deleted
    files too: when it gets full they go, the oldest first."""
    def full():
        st = os.statvfs(Places.store if os.path.isdir(Places.store) else Places.root)
        return st.f_bavail * st.f_frsize < NEARLY_FULL
    if not origin() or not full():
        return
    with own_top() as top:
        for k in sorted(earlier(top)):
            log(f"backup: nearly full: the files of backup {k} go")
            fs.delete_subvolume(job, f"{top}/.flint-backup/home-{k}")
            fs.sync_fs(job, top)
            fs.wait_for_space(job, top)
            if not full():
                break


def release_space(job, keep=""):
    """The snapshots kept for the next backup hold on to deleted files. Let go of
    them when this stick gets full, the longest unused spare's first. The next
    backup to that spare is then a complete copy, and where that doesn't fit next
    to the old one, the old one has to be erased first. So never just because a
    spare hasn't been seen for a while (decisions F14), and never those of the
    spare that is about to be updated (keep: its ID)."""
    pairs = sorted(Pair.all(), key=lambda p: epoch(p.last_ok))
    for pair in pairs:
        paths = sorted(glob.glob(pair.snaps + "/*"))
        if not paths or pair.id == keep:
            continue
        st = os.statvfs(Places.store)
        if st.f_bavail * st.f_frsize < NEARLY_FULL:
            log(f"backup: freeing the space kept for {pair.name}")
            for path in paths:
                fs.delete_subvolume(job, path)
            fs.sync_fs(job, Places.store)
            # (Or the next spare's would go as well, for nothing.)
            job.stage("tidying")
            fs.wait_for_space(job, Places.store)


def daily():
    """Once a day, and after each start: what doesn't need a spare."""
    try:
        with fl.no_backup_running():
            notes = os.path.join(Places.store, "run.json")
            left = fl.read_json(notes)
            if left is not None or os.path.exists(notes):
                # A backup was going on when the power went off.
                write_status(last_failure=(left or {}).get("started") or now_text())
                fl.remove_file(notes)
            if os.path.isdir(Places.store):
                release_space(fs.Job())
            try:
                release_earlier(fs.Job())
            except (fl.LuksError, OSError, Problem) as e:
                log(f"backup: {e}")
            write_status()
    except fl.Busy:
        pass


def keys_changed(event=None):
    """The password or recovery key changed (keyslots-changed.d; event as there,
    None: not known). The copies of the lock on the spares are old now, and so
    are the spares' keys. A changed recovery key is noted for each spare until a
    whole backup gives it the new one (first-use review, finding 2)."""
    recovery = event in (None, "recovery-key")
    for pair in Pair.all():
        changes = {}
        if not pair["header_stale"]:
            changes["header_stale"] = True
        if recovery and not pair["recovery_stale"]:
            changes["recovery_stale"] = True
        if changes:
            pair.save(**changes)
    if Pair.all():
        write_status()
