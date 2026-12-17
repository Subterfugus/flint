"""Flint: "Check or repair another Flint stick" (docs/design/updates-and-recovery.md
§16.4, backup.md §14.1 and its last section; decisions N6).

Meant for this moment: your main stick doesn't start any more, so you started
from your spare and plugged the main stick in. Four things, all for the OTHER
stick, never for the one Flint is running from:

  check         compares its start-up files with the list it keeps of them inside
                its encrypted part. Reads only.
  repair        makes its start-up files again. Only for a stick that belongs with
                this one (its spare, or the one it was copied from), and with
                THIS stick's programs: nothing on the other stick is ever run.
                Its own files and programs aren't touched.
  repair_lock   puts the encryption header back from the copy that Back up Flint
                keeps on the other stick of the pair, if it was damaged. If the
                password was changed after that copy was made, it says so, and
                goes back to the password from then only when asked to.
  copy_files    copies what can still be read of its files to this stick, for a
                stick that is dying. Reads only (from that stick).

Nobody knows who prepared the other stick, so everything on it is data from a
stranger: it is mounted with nosymfollow (flint_sticks.APART), every path on it
goes through inside() or at(), and a text is read with read_there().
"""
import contextlib
import ctypes
import datetime
import errno
import glob
import json
import os
import pwd
import re
import shutil
import stat
import sys
import time

sys.path.insert(0, "/usr/lib/flint")
import flint_backup as fb
import flint_luks as fl
import flint_sticks as fs
import password_change as pc
import password_rules as rules
from flint_luks import log
from flint_sticks import GiB, MiB, Problem, Stick, read_text

ANY = fb.ANY
LIST = "var/lib/flint/boot-files.sha256"
WRONG = "That password doesn't open this stick. Try again, or try the password you used before."
HEADER = 16 * MiB
VERSION = re.compile(r"[0-9][A-Za-z0-9.+~_-]{0,100}")      # of a kernel
NOT_FAMILY = ("This stick doesn't belong with the one you are using: it isn't its spare, or the stick it was copied from. "
              "Flint repairs only sticks that belong together, because a stick prepared by someone else could harm "
              "this one. You can copy its files. To repair it, start your PC from its own spare.")


# --- What is on it: data from a stranger ------------------------------------------------------

def at(top, name):
    """A path on the other stick, certainly on it: see flint_backup.inside()."""
    path = fb.inside(top, name)
    if not path:
        raise Problem("failed", "That stick's system isn't laid out as expected.")
    return path


def read_there(top, name, most=4 * MiB):
    """A text file on the other stick, or "". Never through a link, never from
    something that isn't an ordinary file, and never without end."""
    path = fb.inside(top, name)
    try:
        fd = os.open(path or "", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError:
        return ""
    with os.fdopen(fd, "rb") as f, contextlib.suppress(OSError):
        if stat.S_ISREG(os.fstat(fd).st_mode):
            return f.read(most).decode("utf-8", "replace")
    return ""


def json_there(top, name):
    """The same for JSON: a dictionary, empty if there is none."""
    with contextlib.suppress(ValueError, RecursionError):
        value = json.loads(read_there(top, name))
        return value if isinstance(value, dict) else {}
    return {}


def is_file(path, empty=False):
    """An ordinary file (not a link to one) that has something in it?"""
    with contextlib.suppress(OSError):
        st = os.lstat(path)
        return stat.S_ISREG(st.st_mode) and (empty or st.st_size > 0)
    return False


def start_files(boot, kind):
    """{kernel version: path} of the files KIND-VERSION ("vmlinuz", "initrd.img")."""
    found = {}
    with contextlib.suppress(OSError):
        for name in os.listdir(boot):
            version = name.removeprefix(kind + "-")
            if (version != name and VERSION.fullmatch(version) and is_file(f"{boot}/{name}")
                    and not re.search(r"\.(flint-new|dpkg-\w+)$", version)):
                found[version] = f"{boot}/{name}"
    return found


def with_drivers(system):
    """The kernel versions a system has modules for."""
    folder = fb.inside(system, "usr/lib/modules")
    with contextlib.suppress(OSError):
        return sorted(v for v in (os.listdir(folder) if folder else []) if VERSION.fullmatch(v)
                      and fb.inside(folder, v + "/kernel") and os.path.isdir(f"{folder}/{v}/kernel"))
    return []


# --- Opening it ------------------------------------------------------------------------------

def other_stick(disk):
    """Is it a Flint stick, and not the one we run from? Returns its ID, or "" if
    its lock can't be read. Raises Problem if it isn't a Flint stick."""
    if not disk.layout:
        raise Problem("not-flint", "That isn't a Flint stick, or the list of its parts is damaged.")
    ident = fb.locked_part(disk)
    if ident and ident == fl.luks_uuid(fl.device()):
        raise Problem("same-stick", "That stick is an exact copy of the one you are using, made outside Flint. "
                      "Flint can't keep the two apart, so it won't open it.")
    return ident


def open_stick(stick, ident, password, old_lock=False):
    """With the key this stick has for it, or else with a password. old_lock (only
    to read): if the password doesn't open its lock but opens our copy of the
    lock, and the copy fits what is on it, open it with that copy. That is the
    password from before a change, so the stick itself isn't touched. True if
    this stick's own key for its spare opened it."""
    pair = fb.Pair.load(ident)
    if pair and stick.unlock(pair.key(), fb.PAIRING_SLOT):
        return True
    if password is None:
        raise Problem("need-password", "Type the password of that stick.")
    if stick.unlock(password):
        return False
    found = find_header(stick.disk) if old_lock and stick.readonly else None
    if found and stick.unlock(password, header=found[0]):
        if stick.fsid() == found[1]["filesystem"]:
            log("rescue: opened with the copy of its lock (a password from before a change)")
            return False
        stick.close()
    raise Problem("wrong-password", WRONG)


LOOKS = ("ro", "ro,rescue=nologreplay", "ro,rescue=usebackuproot:nologreplay",
         "ro,rescue=usebackuproot:nologreplay:ignorebadroots")


def look_inside(stick, ways=LOOKS):
    """Mount its system read-only, more and more forgiving."""
    last = None
    for way in ways:
        try:
            top = stick.mount_top(way)
            stick.looked = way
            return top
        except fl.LuksError as e:
            log(f"rescue: {e}")
            last = e
    raise Problem("unreadable", "That stick's contents can't be read any more.") from last


def home_on(top):
    """Make sure that the stick's Home (@home) is what Flint makes: a subvolume of
    its own. A link or an ordinary folder there was put there by someone."""
    try:
        st = os.lstat(top + "/@home")
    except OSError as e:
        raise Problem("unreadable", "The files on that stick can't be read any more.") from e
    if not stat.S_ISDIR(st.st_mode) or st.st_ino != 256:
        raise Problem("changed", "The files on that stick aren't where Flint keeps them. Someone changed that stick "
                      "outside Flint, so Flint didn't open them.")


def look_at_home(stick):
    """Mount only its Home, read-only: nothing else of the stick can be reached
    from the folder this returns."""
    home_on(look_inside(stick))
    where = stick.mount(stick.mapper, os.path.join(stick.base, "home"), f"subvol=@home,{stick.looked}", "btrfs")
    stick.unmount(stick.top)
    return where


def system_on(top):
    """The folder with the stick's system (@), or None if there is none that
    Flint made."""
    path = fb.inside(top, "@")
    with contextlib.suppress(OSError):
        if path and os.path.isdir(path) and os.lstat(path).st_ino == 256 and all(
                is_file(fb.inside(path, n) or "") for n in ("etc/fstab", "etc/default/grub.d/20-flint-root.cfg")):
            return path
    return None


def same_key(copy, dev):
    """Is a stick encrypted with the very key that our copy of its lock is for?
    Both describe that key with a checksum nobody can make without having it."""
    def key(source):
        for d in fl.header(source).get("digests", {}).values():
            if "0" in d.get("segments", []):
                return [d.get(n) for n in ("type", "hash", "iterations", "salt", "digest")]
        return None
    with contextlib.suppress(fl.LuksError, AttributeError, TypeError):
        ours = key(copy)
        return ours is not None and ours == key(dev)
    return False


def family(disk, ident, system, by_key):
    """Does the other stick certainly belong with this one? Its spare (our own key
    for it opened it), a stick whose lock we keep a copy of, or one whose notes
    on where it was copied from agree with ours. A stick's ID alone proves
    nothing: it isn't secret, and anyone can give it to another stick."""
    if by_key:
        return True
    copy = find_header(disk)
    if copy and copy[1]["luks"] == ident:
        return same_key(copy[0], disk.part(4))
    here = fb.origin() or {}
    there = json_there(system, "var/lib/flint/backup/origin.json")
    if there.get("self") == ident:
        return there.get("copy_of") in {here.get("copy_of"), fl.luks_uuid(fl.device())} - {None, ""}
    return here.get("copy_of") == ident


# --- Check -------------------------------------------------------------------------------------------

def compare(boot, esp, disk, record):
    """Its start-up files against its own list: {"changed": [], "missing": []}, or
    None if it has no list. "new": files that aren't on it, and that no package
    explains."""
    if not is_file(record, empty=True):
        return None
    done = fl.run(["/usr/lib/flint/boot-files", "compare", "--list", record, "--boot", boot, "--esp", esp,
                   "--disk", disk.path], timeout=900, ok=(0, 1, 2))
    if done.returncode == 2:
        return None
    found = {"changed": [], "missing": [], "new": []}
    for line in done.stdout.splitlines():
        kind, _, name = line.partition(" ")
        if kind in found:
            found[kind].append(name)
    return found


def look_at_boot(job, stick, system):
    """What's wrong with the start-up files: [(code, words, names)]."""
    problems, disk = [], stick.disk
    for part, mount, words in ((3, stick.mount_boot, "The part with Flint's start-up files can't be read."),
                               (2, stick.mount_esp, "The part your PC starts from can't be read.")):
        try:
            mount(readonly=True)
        except fl.LuksError as e:
            log(f"rescue: partition {part}: {e}")
            problems.append((f"part{part}", words, []))
    if problems:
        return problems
    job.check()
    boot, esp = stick.boot, stick.esp
    kernels, images = set(start_files(boot, "vmlinuz")), set(start_files(boot, "initrd.img"))
    lacking = sorted(f"boot/initrd.img-{k}" for k in kernels - images)
    found = compare(boot, esp, disk, fb.inside(system, LIST) or "") or {"changed": [], "missing": [], "new": []}
    missing = sorted({*found["missing"], *lacking,
                      *(f"esp/EFI/BOOT/{n}" for n in ("BOOTX64.EFI", "grubx64.efi", "grub.cfg")
                        if not os.path.isfile(f"{esp}/EFI/BOOT/{n}"))})
    if not kernels:
        missing.append("boot/vmlinuz")
    if missing:
        problems.append(("missing", "Some of the files it starts with are missing.", missing))
    changed = [n for n in found["changed"] if n not in missing]
    if changed:
        problems.append(("changed", "Some of the files it starts with are damaged, or were changed outside Flint.",
                         changed))
    if found["new"]:
        problems.append(("new", "There are files in its start-up parts that Flint didn't put there.", found["new"]))
    menu = boot + "/grub/grub.cfg"
    try:
        if not is_file(menu):
            raise fl.LuksError("there is no grub.cfg")
        job.run(["/usr/lib/flint/check-grub-cfg", menu], env={"FLINT_BOOT": boot})
    except fl.LuksError as e:
        log(f"rescue: {e}")
        problems.append(("menu", "Its start-up menu is damaged.", ["boot/grub/grub.cfg"]))
    return problems


def check(job, disk, password):
    """Look at another Flint stick. Writes nothing to it.

    Returns {"result": "ok" / "repair" / "lock" / "files", "found": [words],
    "bad_reads": bool}. "lock": its lock is damaged and we have a copy of it.
    "files": its system can't be repaired here, but files may be saved."""
    job.stage("rescue-check")
    ident = other_stick(disk)
    if not ident:
        if find_header(disk):
            return {"result": "lock", "bad_reads": False, "found": [
                "The lock of this stick is damaged, so no password opens it. Flint has a copy of the lock and can "
                "put it back."]}
        raise Problem("lock-lost", "The lock of this stick is damaged, and there is no copy of it here. Nothing on "
                      "it can be opened.")
    with Stick(disk, job, "rescue", readonly=True) as stick:
        try:
            by_key = open_stick(stick, ident, password)
        except Problem as e:
            # The header can be readable while the key in it is damaged. Or the
            # password was changed on that stick after our copy was made.
            copy = find_header(disk)
            if e.code == "wrong-password" and copy and header_opens(disk, copy[0], password):
                story = lock_story(job, disk, password, *copy)
                if story["older"]:
                    return {"result": "older", "bad_reads": False, "made": story["made"], "found": [older_words(story)]}
                return {"result": "lock", "bad_reads": False, "found": [
                    "The lock of this stick is damaged. Flint has a copy of it that opens with this password, and can "
                    "put it back. Your password stays the same."]}
            if e.code == "wrong-password" and copy:
                raise Problem("wrong-password", WRONG + f" If you changed your password after {day(copy[1])}, the "
                              "one from before may work too.") from None
            raise
        try:
            top = look_inside(stick)
        except Problem:
            return {"result": "files", "bad_reads": True, "found": [
                "What's on this stick can't be read properly any more. Flint can try to save your files."]}
        system = system_on(top)
        if not system:
            return {"result": "files", "bad_reads": False, "found": [
                "There is no complete Flint system on this stick."]}
        problems = look_at_boot(job, stick, system)
        for code, words, names in problems:
            log(f"rescue: {code}: {' '.join(names)[:2000]}")
        bad = fl.run(["btrfs", "device", "stats", "--check", top], timeout=60, ok=ANY)
        if bad.returncode:
            log("rescue: " + " ".join(bad.stdout.split()))
        found = [words for _, words, _ in problems]
        if bad.returncode:
            found.append("This stick has made mistakes reading or writing. Copy your files from it before anything "
                         "else, and stop using it soon.")
        result = "repair" if problems else "ok"
        if problems and not family(disk, ident, system, by_key):
            result = "files"
            found.append(NOT_FAMILY)
        return {"result": result, "found": found, "bad_reads": bool(bad.returncode)}


# --- Repair the start-up files ---------------------------------------------------------------------------

PACKAGES = ("shim-signed", "shim-helpers-amd64-signed", "grub-efi-amd64-signed", "grub-efi-amd64-bin", "grub-pc-bin")


def has_newer_packages(system):
    """Has the other stick newer packages of shim and GRUB than this one? Then
    their files are what belongs on its start-up parts: an older shim or GRUB is
    something PCs can refuse. (Only read: the list of its packages is data.)"""
    def versions(*where):
        done = fl.run(["dpkg-query", *where, "--show", "--showformat", "${Package} ${db:Status-Abbrev} ${Version}\n",
                       *PACKAGES], timeout=120, ok=ANY)
        words = [line.split() for line in done.stdout.splitlines()]
        return {w[0]: w[2] for w in words if len(w) == 3 and w[1] == "ii" and re.fullmatch(r"[0-9][\w.+:~-]*", w[2])}

    def compare_versions(p, how):
        return fl.run(["dpkg", "--compare-versions", theirs[p], how, ours[p]], timeout=60, ok=ANY).returncode == 0
    folder = fb.inside(system, "var/lib/dpkg")
    ours, theirs = versions(), versions(f"--admindir={folder}") if folder else {}
    if not set(PACKAGES) <= set(ours) or not set(PACKAGES) <= set(theirs):
        return False
    return (all(compare_versions(p, "ge") for p in PACKAGES) and any(compare_versions(p, "gt") for p in PACKAGES)
            and all(os.path.isdir(fb.inside(system, n) or "") for n in (
                "usr/lib/shim", "usr/lib/grub/x86_64-efi", "usr/lib/grub/x86_64-efi-signed", "usr/lib/grub/i386-pc"))
            and is_file(fb.inside(system, "usr/share/grub/unicode.pf2") or ""))


class View:
    """How this stick's own programs make the other stick's start-up files.

    Nothing on the other stick is run: not its dracut, not its GRUB, no script of
    it, not even in a chroot (which holds root back from nothing). /usr/lib/flint/
    rescue-view starts this stick's program in a private list of mounts, where
      /boot, /usr/lib/modules      are the other stick's start-up part, and the
                                   drivers of its kernels
      /var/lib/flint               is a scratch folder: its list of right start-up
                                   files, and which kernel started well last
      /etc/flint, /etc/default/grub.d   are this stick's, with the other one's IDs
                                   and start-up keyboard
    The two sticks are copies of each other, so everything else is the same. At
    its next start the repaired stick makes its own menu again (see finish())."""

    def __init__(self, job, stick, system, ident, kernels):
        self.job, self.stick, self.system = job, stick, system
        self.dir = os.path.join(stick.base, "view")
        shutil.rmtree(self.dir, ignore_errors=True)
        os.makedirs(self.dir, mode=0o700)
        self.state, self.flint, self.grub = (os.path.join(self.dir, n) for n in ("state", "flint", "grub.d"))
        fl.write_file(self.dir + "/kernels", "".join(k + "\n" for k in kernels))
        os.makedirs(self.state + "/handover")
        fl.write_file(self.state + "/handover/state", "phase=done\n")
        right = listed(read_there(system, LIST, 16 * MiB))
        self.has_list = bool(right)
        if right:
            fl.write_file(self.state + "/boot-files.sha256",
                          "".join(f"{total}  {name}\n" for name, totals in right.items() for total in sorted(totals)))
        good = read_there(system, "var/lib/flint/kernel-ok").strip()
        if good in kernels:
            fl.write_file(self.state + "/kernel-ok", good + "\n")

        # This stick's settings, without its public key (test images).
        for source, target in (("/etc/flint", self.flint), ("/etc/default/grub.d", self.grub)):
            shutil.copytree(source, target, symlinks=True,
                            ignore=shutil.ignore_patterns("factory.key", "boot-keyboard.pending"))
        own_fs = fl.run(["findmnt", "-n", "-o", "UUID", "--mountpoint", "/"], timeout=60).stdout.strip()
        own, self.ids = fl.luks_uuid(fl.device()), (own_fs, stick.fsid())
        if not all(re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", i) for i in (*self.ids, own, ident)):
            raise Problem("failed", "Flint couldn't read the IDs of the sticks.")
        path = self.grub + "/20-flint-root.cfg"
        with open(path, encoding="utf-8") as f:
            text = f.read()
        if own not in text:
            raise Problem("failed", "Flint's own start-up settings aren't as expected.")
        text = re.sub(r"[ \t]*\brd\.luks\.key=[^\s\"']+", "", text.replace(own, ident))
        fl.write_file(path, text + f"GRUB_DEVICE_UUID={self.ids[1]}\n")
        self.keyboard()

    def keyboard(self):
        """The other stick's password was chosen on this start-up keyboard."""
        def of(text):
            found = dict(re.findall(r'^(XKBLAYOUT|XKBVARIANT)="?([A-Za-z0-9_-]*)"?[ \t]*$', text, re.MULTILINE))
            return found.get("XKBLAYOUT", ""), found.get("XKBVARIANT", "")
        ours, theirs = of(read_text(self.flint + "/boot-keyboard")), of(read_there(self.system, "etc/flint/boot-keyboard"))
        if theirs == ours or not rules.valid_name(*theirs):
            return
        layout, variant = theirs
        keymap = fl.run(["ckbcomp", "-model", "pc105", "-layout", layout, "-variant", variant], timeout=120, ok=ANY)
        if keymap.returncode or keymap.stdout.count("keycode") < 50:
            log(f"rescue: no keymap for its keyboard {layout}:{variant}; its start-up gets this stick's")
            return
        shutil.rmtree(self.flint + "/kmaps", ignore_errors=True)
        os.makedirs(self.flint + "/kmaps", mode=0o755)
        fl.write_file(f"{self.flint}/kmaps/{layout}{'-' + variant if variant else ''}.kmap", keymap.stdout)
        fl.write_file(self.flint + "/boot-keyboard",
                      f'XKBMODEL="pc105"\nXKBLAYOUT="{layout}"\nXKBVARIANT="{variant}"\nXKBOPTIONS=""\n')
        kbd = layout + (":" + variant if variant else "")
        fl.write_file(self.grub + "/30-flint-keyboard.cfg", f'GRUB_CMDLINE_LINUX="$GRUB_CMDLINE_LINUX flint.kbd={kbd}"\n')
        hints = re.sub(r"^HINT_FOREIGN=.*\n", "", read_text(self.flint + "/boot-hints") + "\n", flags=re.MULTILINE)
        fl.write_file(self.flint + "/boot-hints", hints)

    def run(self, args, its_packages=False, ok=(0,), timeout=3600):
        """(FLINT_SWAP_IDS: update-grub names the menu's entries after the other
        stick.)"""
        return self.job.run(["/usr/lib/flint/rescue-view", self.dir, self.system, self.stick.boot,
                             *(["--its-packages"] if its_packages else []), *args], ok=ok, timeout=timeout,
                            env={"FLINT_SWAP_IDS": " ".join(self.ids), "FLINT_STRICT": "1"})

    def finish(self):
        """What the other stick must know: its new list of right start-up files;
        that the notice "start-up files changed outside Flint" was dealt with; and
        that it should make its own menu again (flint-backup-boot finish)."""
        state, text = at(self.system, "var/lib/flint"), read_text(self.state + "/boot-files.sha256")
        with self.job.step():
            if self.has_list and text:
                fl.write_file(at(state, "boot-files.sha256"), text + "\n")
            fl.remove_file(at(state, "boot-files.busy"))
            notice = at(state, "updates/notices/U-17.json")
            if os.path.lexists(notice):
                fl.remove_file(notice)
            os.makedirs(at(state, "backup"), mode=0o755, exist_ok=True)
            fl.write_file(at(state, "backup/boot-pending"), "repaired\n")


UNSURE = ("Flint couldn't read the start-up part of that stick properly, so it changed nothing. Unplug the stick, "
          "plug it in again and try once more. If this keeps happening, copy your files from it.")


def probe(job, disk, number, kind):
    """Is there a file system of this kind on the partition? False only if the
    partition can be read and twice holds something else, or nothing: beyond
    repair. A read that fails, or an unclear answer (blkid 8: two kinds at
    once), is no answer: it is tried again, and in the end Problem("unsure"),
    so nothing is made anew on a doubt."""
    part, other = disk.part(number), 0
    for attempt in range(4):
        if attempt:
            time.sleep(3)
        disk.check()
        try:
            fd = os.open(part, os.O_RDONLY | os.O_CLOEXEC)
            try:
                os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
                for at in range(0, 4 * MiB, MiB):           # where its main blocks are
                    os.pread(fd, MiB, at)
            finally:
                os.close(fd)
            done = fl.run(["blkid", "-p", "-o", "export", part], timeout=60, ok=ANY)
        except (OSError, fl.LuksError) as e:
            log(f"rescue: partition {number} can't be read (try {attempt + 1}): {e}")
            continue
        found = dict(line.split("=", 1) for line in done.stdout.splitlines() if "=" in line).get("TYPE")
        log(f"rescue: partition {number}: blkid status {done.returncode}, {found or 'nothing'}")
        if done.returncode == 0 and found == kind:
            return True
        if done.returncode in (0, 2):
            other += 1
            if other == 2:
                return False
    raise Problem("unsure", UNSURE)


def check_filesystem(job, disk, number, kind):
    """Its checker: True = usable (perhaps after putting things right), False =
    beyond repair. A checker that can't do its work (e2fsck 8 and up, or no
    answer) is tried again, then Problem("unsure")."""
    part = disk.part(number)
    for attempt in range(3):
        if attempt:
            time.sleep(3)
        disk.check()
        args = ["e2fsck", "-f", "-y", part] if kind == "ext4" else ["fsck.fat", "-a", part]
        try:
            status, _, _ = job.run(args, ok=ANY, timeout=3600)
        except fl.LuksError as e:
            log(f"rescue: checking partition {number}: {e}")
            continue
        log(f"rescue: checked partition {number}: status {status}")
        if kind == "ext4":
            if status & ~7:             # 8: it couldn't do its work; 16, 32, 128: no answer
                continue
            return not status & 4       # 4: errors it couldn't put right
        return status in (0, 1)
    raise Problem("unsure", UNSURE)


def installed(system):
    """The kernel versions a system has modules for, and its list of right
    start-up files: read while it is open read-only, for kernels_to_restore."""
    return with_drivers(system), listed(read_there(system, LIST, 16 * MiB))


def kernels_to_restore(job, disk, wanted, keep):
    """Before the part with the start-up files is made anew: save what can still
    be read of its kernels (to `keep`, on this stick), and make sure that at least
    one kernel the system there has modules for can be put back, from there or
    from this stick. `wanted`: installed(its system). Raises Problem("no-kernel")
    if not; nothing is changed then."""
    (versions, theirs), ours = wanted, listed(read_text("/" + LIST))
    os.makedirs(keep, mode=0o700, exist_ok=True)
    where = os.path.join(fs.Paths.work, "old-boot")
    os.makedirs(where, mode=0o700, exist_ok=True)
    if fl.run(["mount", "-t", "ext4", "-o", "ro,noload," + fs.APART, disk.part(3), where], timeout=120,
              ok=ANY).returncode == 0:
        try:
            for version in versions:
                job.check()
                path, right = f"{where}/vmlinuz-{version}", theirs.get(f"boot/vmlinuz-{version}", set())
                with contextlib.suppress(OSError):
                    if is_file(path) and (not right or fb.digest(path) in right):
                        shutil.copyfile(path, f"{keep}/vmlinuz-{version}")
                        log(f"rescue: kept vmlinuz-{version} from the damaged start-up part")
        finally:
            fl.run(["umount", where], timeout=120, ok=ANY)
    back = [v for v in versions if os.path.isfile(f"{keep}/vmlinuz-{v}")
            or (os.path.isfile(f"/boot/vmlinuz-{v}") and fb.digest(f"/boot/vmlinuz-{v}") in (
                theirs.get(f"boot/vmlinuz-{v}") or ours.get(f"boot/vmlinuz-{v}") or set()))]
    if not back:
        raise Problem("no-kernel", "The part with that stick's start-up files is damaged beyond repair, and the version "
                      "of Flint's core it needs can't be put back: this stick doesn't have it. Flint changed nothing. "
                      "Copy your files from that stick, and then make a new spare on it.")
    return back


def repair_filesystems(job, disk, wanted, keep):
    """The two unencrypted parts. One that is beyond repair is made anew: all
    that belongs on it can be made again. But never on a doubt (a read or a
    check that failed), and the start-up part only once a kernel for the
    system there is sure to be put back (`wanted`: installed(its system))."""
    for number, kind in ((3, "ext4"), (2, "vfat")):
        if probe(job, disk, number, kind) and check_filesystem(job, disk, number, kind):
            continue
        if number == 3:
            kernels_to_restore(job, disk, wanted, keep)
        log(f"rescue: partition {number} is beyond repair; making it anew")
        disk.check()
        part = disk.part(number)
        if number == 3:
            job.run(["mkfs.ext4", "-q", "-F", "-L", "flint-boot", part], timeout=900)
        else:
            job.run(["mkfs.vfat", "-F", "32", "-n", "FLINT-EFI", "-i", os.urandom(4).hex(), part], timeout=600)
        job.run(["udevadm", "settle", "--timeout=30"], ok=ANY)


def listed(text):
    """A list of start-up files: {name: {right checksums}}."""
    names = {}
    for line in text.splitlines():
        found = re.fullmatch(r"([0-9a-f]{64})  ((?:boot|esp|disk)/[^\x00-\x1f]+)", line)
        if found and ".." not in found.group(2).split("/"):
            names.setdefault(found.group(2), set()).add(found.group(1))
    return names


def restore_kernels(job, system, boot, keep=None):
    """A kernel that is missing or damaged: this stick, a copy of the other one (or
    the other way round), often has the very same file; or it was saved to `keep`
    before its part was made anew. Returns what's still missing."""
    theirs, ours, lost = listed(read_there(system, LIST, 16 * MiB)), listed(read_text("/" + LIST)), []
    for version in with_drivers(system):
        job.check()
        name = f"vmlinuz-{version}"
        path, mine = at(boot, name), f"/boot/{name}"
        there = fb.digest(path) if is_file(path) else ""
        right = theirs.get("boot/" + name) or ours.get("boot/" + name) or set()
        if there and (there in right or not right):
            continue
        kept = f"{keep}/{name}" if keep else ""
        if kept and os.path.isfile(kept) and (not right or fb.digest(kept) in right):
            mine = kept
        if os.path.isfile(mine) and (mine == kept or fb.digest(mine) in right):
            with job.step():
                put_there(mine, boot, name)
            log(f"rescue: put back {name}")
        else:
            log(f"rescue: {name} is {'damaged' if there else 'missing'}, and this stick doesn't have it")
            lost.append(version)
    return lost


def put_there(source, top, name):
    """Copy a file to the other stick, in one step, and never through a link that
    waits there under its new or its temporary name."""
    path = at(top, name)
    tmp = path + ".flint-new"
    fl.remove_file(tmp)
    with open(source, "rb") as f, os.fdopen(os.open(
            tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600), "wb") as new:
        shutil.copyfileobj(f, new, MiB)
        new.flush()
        os.fsync(new.fileno())
    fl.rename_file(tmp, path)


def repair(job, disk, password):
    """Make the other stick start again. Every step can be repeated. This stick's
    programs do the work (View); nothing on the other stick is run."""
    with fl.no_backup_running():
        fs.clean_up_leftovers()
        job.stage("rescue-open")
        ident = other_stick(disk)
        if not ident:
            raise Problem("lock", "The lock of this stick has to be repaired first.")
        keep = os.path.join(fs.Paths.work, "kept-kernels")
        shutil.rmtree(keep, ignore_errors=True)
        with Stick(disk, job, "rescue") as stick:
            # Read-only first: is this really a Flint system that can be repaired,
            # and does it belong with this stick?
            with Stick(disk, job, "look", readonly=True) as look:
                by_key = open_stick(look, ident, password)
                system = system_on(look_inside(look))
                if not system:
                    raise Problem("no-system", "There is no complete Flint system on this stick, so it can't be "
                                  "repaired. You can copy your files from it, and then use it as a new spare.")
                if not family(disk, ident, system, by_key):
                    raise Problem("not-family", NOT_FAMILY)
                wanted = installed(system)
            job.stage("rescue-disks")
            disk.check()
            repair_filesystems(job, disk, wanted, keep)
            open_stick(stick, ident, password)
            job.watch = fs.Watch(disk)
            try:
                system = system_on(stick.mount_top())
                if not system:
                    raise Problem("failed", "That stick's system isn't laid out as expected.")
                stick.mount_boot()
                job.watch.mounts = [stick.top, stick.boot]
                # No update of this stick meanwhile: its programs make the files.
                with fb.packages_held_still(job, boot=False):
                    lost, kept, retired = rebuild(job, disk, stick, system, ident, keep)
                fs.sync_boot(job, stick.boot)
                fs.sync_fs(job, stick.top)
                # A last look, at what's really on the stick now.
                job.stage("rescue-check")
                stick.unmount(stick.boot)
                job.watch.mounts = [stick.top]
                fl.run(["sysctl", "-q", "vm.drop_caches=1"], timeout=60, ok=ANY)
                left = look_at_boot(job, stick, system)
            finally:
                job.watch = None
        for code, _, names in left:
            log(f"rescue: after the repair: {code}: {' '.join(names)[:2000]}")
        if still_wrong(left, retired):
            raise Problem("not-repaired", "The repair didn't work: some start-up files are still wrong. The stick may be "
                          "worn out. Copy your files from it, and use a new stick.")
        return {"lost": lost, "kept": kept}


def still_wrong(left, retired):
    """What the last look found that the repair should have put right. Only the
    kernel and image files of versions taken out on purpose (`retired`) may be
    missing; anything else, of any kind, is wrong (review finding 9)."""
    gone = {f"boot/{name}-{v}" for v in retired for name in ("vmlinuz", "initrd.img")}
    wrong = []
    for code, words, names in left:
        if code == "missing":
            names = [n for n in names if n not in gone]
            if not names:
                continue
        wrong.append((code, words, names))
    return wrong


def move_away(job, stick, system, name):
    """A file in the start-up parts that isn't Flint's: into the encrypted part of
    the same stick (/var/lib/flint/boot-files.found), where nothing starts from it."""
    place, _, rest = name.partition("/")
    top = stick.boot if place == "boot" else stick.esp
    folder = fb.inside(top, os.path.dirname(rest)) if os.path.dirname(rest) else top
    if not folder or not os.path.lexists(os.path.join(folder, os.path.basename(rest))):
        log(f"rescue: {name} can't be moved away")
        return
    path = os.path.join(folder, os.path.basename(rest))
    log(f"rescue: not put there by Flint, moved away: {name}")
    if is_file(path, empty=True) and os.path.getsize(path) < GiB:
        found = at(system, "var/lib/flint/boot-files.found")
        with job.step():
            os.makedirs(found, mode=0o700, exist_ok=True)
        with contextlib.suppress(OSError):      # (no room: then it only goes)
            put_there(path, found, name.replace("/", "_"))
    with job.step():
        os.unlink(path)


def rebuild(job, disk, stick, system, ident, keep=None):
    boot = stick.boot
    for folder in (boot, at(boot, "grub")):
        for path in glob.glob(glob.escape(folder) + "/*.flint-new"):
            with job.step():
                os.unlink(path)
    lost = restore_kernels(job, system, boot, keep)
    kernels, drivers = sorted(start_files(boot, "vmlinuz")), with_drivers(system)
    good = [k for k in kernels if k not in lost and k in drivers]
    if not good:
        raise Problem("no-kernel", "The main part of Flint's start-up files is gone, and this stick doesn't have the "
                      "same version. Copy your files from that stick, and then make a new spare on it.")
    # A kernel that can't be put back would make the menu useless.
    for k in set(kernels) - set(good):
        log(f"rescue: taking kernel {k} out of /boot")
        for name in (f"vmlinuz-{k}", f"initrd.img-{k}"):
            with contextlib.suppress(FileNotFoundError), job.step():
                os.unlink(at(boot, name))
    view = View(job, stick, system, ident, good)
    record = listed(read_there(system, LIST, 16 * MiB))
    for i, k in enumerate(good):
        image = at(boot, f"initrd.img-{k}")
        if is_file(image) and fb.digest(image, fresh=True) in record.get(f"boot/initrd.img-{k}", set()):
            continue
        job.stage("rescue-image", total=len(good))
        job.done = i
        with contextlib.suppress(FileNotFoundError), job.step():
            os.unlink(image)            # (it's damaged; and its size misleads the wrapper)
        view.run(["/usr/bin/dracut", "--force", "--quiet", "--kver", k, f"/boot/initrd.img-{k}"])
        fb.point("rescued-image")
    job.stage("rescue-menu")
    with job.step():
        os.makedirs(at(boot, "grub"), mode=0o755, exist_ok=True)
    disk.check(free=False)
    stick.mount_esp()
    job.watch.mounts.append(stick.esp)
    try:
        # The note there says which versions the files are. If someone changed it, it
        # could keep wrong files in place.
        note = "EFI/BOOT/flint-bootloader.txt"
        path = at(stick.esp, note)
        if is_file(path) and record and fb.digest(path) not in record.get("esp/" + note, set()):
            with job.step():
                os.unlink(path)
        # First GRUB's own files (the menu needs its folders), then the menu.
        view.run(["/usr/lib/flint/install-bootloader", "--disk", disk.path, "--boot", "/boot", "--esp", stick.esp,
                  "--force"], its_packages=has_newer_packages(system))
        view.run(["/usr/lib/flint/boot-files", "bootloader", "--esp", stick.esp, "--disk", disk.path])
        fb.point("rescued-bootloader")
        if os.access("/usr/lib/flint/update-boot-menu", os.X_OK):       # the menu's look
            status, out, err = view.run(["/usr/lib/flint/update-boot-menu"], ok=ANY)
            if status:
                log(f"rescue: the look of the menu: status {status}: {(err or out).strip()[-500:]}")
            view.run(["/usr/lib/flint/boot-files", "bootloader", "theme"])
        status, out, err = view.run(["/usr/sbin/update-grub"], ok=ANY)
        log(f"rescue: update-grub: status {status}: {(err or out).strip()[-500:]}")
        if status:
            raise Problem("not-repaired", "The start-up menu of that stick couldn't be made again.")
        # What was lost for good is no longer expected, and what was put back is.
        names = {n for n in record if n.startswith(("boot/vmlinuz-", "boot/initrd.img-"))
                 and not os.path.lexists(f"{boot}/{n[5:]}")}
        names |= {f"boot/{kind}-{k}" for k in good for kind in ("vmlinuz", "initrd.img")} | {"boot/grub/grub.cfg"}
        view.run(["/usr/lib/flint/boot-files", "record", *sorted(names)])
        # What nobody explains doesn't stay where the PC starts from.
        strangers = view.run(["/usr/lib/flint/boot-files", "strangers", "--esp", stick.esp])[1].splitlines()
        for name in strangers:
            move_away(job, stick, system, name)
        view.finish()
        job.run(["sync", "--file-system", stick.esp], timeout=600)
    finally:
        job.watch.mounts.remove(stick.esp)
        stick.unmount(stick.esp)
    return lost, good, sorted({*lost, *kernels} - set(good))


# --- Repair the lock -----------------------------------------------------------------------------------------

def find_header(disk):
    """The copy of this stick's encryption header, if we have one: (file, what is
    known about it). Only if it's certainly about this stick: the same partition
    ID, at the same place, of the same size."""
    if not disk.layout:
        return None
    part = disk.parts[4]
    for path in sorted(glob.glob(fb.state_file("sticks", "*.geometry"))):
        g = fl.read_json(path)
        copy = path[:-len(".geometry")] + ".luksheader"
        if g and os.path.isfile(copy) and g.get("luks") and g.get("filesystem") and (
                g.get("partition"), g.get("start"), g.get("size"), g.get("sector")) == (
                part.guid, part.start, part.size, disk.sector):
            return copy, g
    return None


def header_opens(disk, copy, password):
    done = fl.run(["cryptsetup", "open", "--type", "luks2", "--test-passphrase", "--header", copy,
                   "--key-file", fl.Secret(password), disk.part(4)], timeout=300, ok=ANY)
    return done.returncode == 0


RECOVERY_NOT_FOR_LOCK = ("That is a recovery key. It can open that stick to check it or copy its files, but its lock can "
                         "only be put back with its password. Type the password of that stick.")


def opens_recovery_slot(disk, copy, known, password):
    """Does what was typed open the recovery key's keyslot in our copy of that
    stick's lock (as its records said then)?"""
    slot = (known.get("keyslots") or {}).get("recovery")
    if not isinstance(slot, int) or isinstance(slot, bool):
        return False
    return fl.run(["cryptsetup", "open", "--type", "luks2", "--test-passphrase", "--header", copy, "--key-slot",
                   str(slot), "--key-file", fl.Secret(password), disk.part(4)], timeout=300, ok=ANY).returncode == 0


def day(known):
    """When the copy of a lock was made, in words ("10 December 2026")."""
    with contextlib.suppress(ValueError, TypeError, AttributeError):
        made = datetime.datetime.fromisoformat(known.get("made").replace("Z", "+00:00")).astimezone()
        return f"{made.day} {made:%B %Y}"
    return "the day this spare was made"


def older_words(story):
    words = (f"The password of that stick was changed after {story['made']}, when this spare was made. The password "
             "you typed is the one from before, and it doesn't open that stick any more.")
    if story["lock_fine"]:
        words += " Its lock itself looks fine: if you know its newer password, type that one."
    return words


def lock_story(job, disk, password, copy, known):
    """The password opens our copy of this stick's lock, but not the lock on it.
    Was the lock damaged, or was the password changed there after the copy was
    made? Looks with the copy, read-only. Returns {"older": the copy has an
    older password (putting it back goes back to that one), "lock_fine": the
    lock on the stick can be read, "made", "keyboard": the start-up keyboard
    was changed since, "recovery_lost": a recovery key made since would stop
    working}."""
    saved = fl.header(copy)
    try:
        there = fl.header(disk.part(4))
    except fl.LuksError:
        there = None
    story = {"older": False, "lock_fine": bool(there and fl.slots(there)), "made": day(known),
             "keyboard": False, "recovery_lost": False}
    if there and fl.slots(there):
        # The same keyslots, but the password that opens one of the copy's doesn't
        # open the stick's: what's damaged is the key in it. Other keyslots: the
        # keys were changed there since.
        story["older"] = there.get("keyslots") != saved.get("keyslots")
    with Stick(disk, job, "look", readonly=True) as look:
        if not look.unlock(password, header=copy) or look.fsid() != known["filesystem"]:
            raise Problem("lock-lost", "The copy of the lock doesn't fit what is on this stick, so Flint left it alone.")
        try:
            state = fb.inside(look_inside(look), "@/var/lib/flint")
        except Problem:
            state = None
        ks = json_there(state, "keyslots.json") if state else None
        if ks:
            if isinstance(known.get("generation"), int) and ks.get("generation") != known["generation"]:
                story["older"] = True
            if ks.get("password") not in fl.slots(saved):
                story["older"] = True
            recovery = ks.get("recovery")
            if isinstance(recovery, int):
                text = read_there(state, "recovery-key", 8000).strip().encode()
                story["recovery_lost"] = recovery not in fl.slots(saved) or not text or fl.run(
                    ["cryptsetup", "open", "--test-passphrase", "--header", copy, "--key-slot", str(recovery),
                     "--key-file", fl.Secret(text), disk.part(4)], timeout=300, ok=ANY).returncode != 0
        if state and "keyboard" in known:
            there = read_there(look.top, "@/etc/flint/boot-keyboard").strip()
            story["keyboard"] = bool(there) and there != known["keyboard"].strip()
    return story


def records_in_line(job, disk, password, known, older):
    """After the lock was put back: the stick's own list of keyslots, its recovery
    key and its password change must describe that lock, or its start-up and the
    Password app would find a lock they don't know. Its account password follows
    at its next start (unlock-sync gives it the password typed there). Returns
    True if it had a recovery key that this lock doesn't know."""
    dev = disk.part(4)
    present = fl.slots(fl.header(dev))
    with Stick(disk, job, "lock-records") as stick:
        if not stick.unlock(password):
            raise Problem("not-repaired", "The lock couldn't be put back. The stick may be worn out.")
        state = fb.inside(stick.mount_top(), "@/var/lib/flint")
        if not state or not os.path.isdir(state):
            return False    # no system on it to put right
        path, key_file = at(state, "keyslots.json"), at(state, "recovery-key")
        ks, saved = json_there(state, "keyslots.json"), known.get("keyslots") or {}
        password_slot = fl.which_slot(dev, password, present)
        if password_slot is None:
            raise Problem("not-repaired", "The lock couldn't be put back. The stick may be worn out.")
        # The recovery key: one whose text we have and that opens its keyslot.
        recovery, text = None, b""
        texts = [read_there(state, "recovery-key", 8000).strip().encode(), fs.read_text(pc.RECOVERY_FILE).strip().encode()]
        for slot in dict.fromkeys(s for s in (ks.get("recovery"), saved.get("recovery")) if isinstance(s, int)):
            found = next((t for t in texts if t and slot in present and slot != password_slot
                          and fl.opens(dev, slot, t)), None)
            if found:
                recovery, text = slot, found
                break
        pairing = [s for s in present if s not in (password_slot, recovery)
                   and (s == fb.PAIRING_SLOT or s in (ks.get("pairing") or []) or s in (saved.get("pairing") or []))]
        record = fl.new_keyslots(known["luks"], password_slot)
        generation = max(int(ks.get("generation") or 1), int(known.get("generation") or 1))
        record.update(recovery=recovery, pairing=pairing,
                      discard=[s for s in present if s not in (password_slot, recovery, *pairing)],
                      generation=generation + 1 if older else int(ks.get("generation") or generation),
                      recovery_confirmed=bool(ks.get("recovery_confirmed", True)) if recovery is not None else True,
                      # (A recovery key this lock doesn't know is a change its spares must hear of.)
                      recovery_generation=fb.recovery_count(ks) + (recovery != ks.get("recovery")))
        with job.step():
            if record != {k: ks.get(k) for k in record}:
                fl.write_json(path, record)
                log(f"rescue: keyslots.json now describes the lock that was put back: {record}")
            if recovery is None:
                fl.remove_file(key_file)
            elif texts[0] != text:
                fl.write_file(key_file, text, 0o600)
            # A password change that was going on belongs to the lock that is gone.
            fl.remove_file(at(state, os.path.basename(pc.JOURNAL)))
        fs.sync_fs(job, stick.top)
        return isinstance(ks.get("recovery"), int) and recovery is None


def repair_lock(job, disk, password, older=False):
    """Put a damaged encryption header back from its copy. Only after the password
    opens the copy AND the data behind it turns out to be this stick's. If the
    copy is from before a password change on that stick, only with older=True
    (the person chose to go back to the password from then)."""
    with fl.no_backup_running(), fl.luks_lock():
        job.stage("rescue-lock")
        other_stick(disk)
        found = find_header(disk)
        if not found:
            raise Problem("lock-lost", "There is no copy of this stick's lock here.")
        copy, known = found
        ident = fb.locked_part(disk)
        if ident and ident != known["luks"]:
            raise Problem("changed", "This stick was set up again since the copy of its lock was made, so the copy "
                          "doesn't fit any more.")
        if password is None:
            raise Problem("need-password", "Type the password of that stick.")
        if not header_opens(disk, copy, password):
            raise Problem("wrong-password", "That password doesn't open this stick. If you changed your password after "
                          f"{day(known)}, type the one from before.")
        if opens_recovery_slot(disk, copy, known, password):
            # Its records would then name the recovery key's keyslot as the
            # password's (records_in_line), and that stick's start-up and Password
            # app would find a lock they don't know.
            raise Problem("wrong-password", RECOVERY_NOT_FOR_LOCK)
        if ident and fl.run(["cryptsetup", "open", "--test-passphrase", "--key-file", fl.Secret(password),
                             disk.part(4)], timeout=300, ok=ANY).returncode == 0:
            return {"needed": False}    # it opens already: nothing to repair
        story = lock_story(job, disk, password, copy, known)
        if story["older"] and not older:
            raise Problem("older-password", older_words(story))
        # Keep what is there now: this can be undone.
        part, kept = disk.parts[4], fb.state_file("sticks", known["luks"] + ".damaged-header")
        with job.step():
            fd = os.open(disk.part(4), os.O_RDONLY | os.O_CLOEXEC)
            try:
                data, at = bytearray(), 0
                while at < min(HEADER, part.size):
                    try:
                        piece = os.pread(fd, 4096, at)
                    except OSError:     # a bad spot: that's why we are here
                        piece = b"\0" * 4096
                    data += piece
                    at += 4096
            finally:
                os.close(fd)
            fl.write_file(kept, bytes(data), 0o600)
        fb.point("lock-saved")
        disk.check()
        with job.to_the_end(), job.step():
            fl.run(["cryptsetup", "luksHeaderRestore", "--batch-mode", "--header-backup-file", copy, disk.part(4)],
                   timeout=900)
            fl.run(["blockdev", "--flushbufs", disk.part(4)], timeout=600, ok=ANY)
        if fl.run(["cryptsetup", "open", "--test-passphrase", "--key-file", fl.Secret(password), disk.part(4)],
                  timeout=300, ok=ANY).returncode != 0:
            raise Problem("not-repaired", "The lock couldn't be put back. The stick may be worn out.")
        log(f"rescue: put back the encryption header of {known['luks']}" + (" (an older password)" if story["older"]
                                                                            else ""))
        fb.point("lock-restored")
        lost = records_in_line(job, disk, password, known, story["older"])
        return {"needed": True, "older": story["older"], "made": story["made"], "keyboard": story["keyboard"],
                "recovery_lost": story["recovery_lost"] or lost}


# --- Copy my files ----------------------------------------------------------------------------------------------

_libc = fl._libc


@contextlib.contextmanager
def as_person(who):
    """Files are made as this person, with no more rights than they have (root's
    rights while writing into someone's folder could be led astray by a link).
    Only for this thread."""
    _libc.setfsgid(ctypes.c_uint(who.pw_gid))
    _libc.setfsuid(ctypes.c_uint(who.pw_uid))
    try:
        if _libc.setfsuid(ctypes.c_uint(who.pw_uid)) != who.pw_uid:
            raise Problem("failed", "The files couldn't be copied.")
        yield
    finally:
        _libc.setfsuid(ctypes.c_uint(0))
        _libc.setfsgid(ctypes.c_uint(0))


# Not worth saving: can be made again, or was thrown away.
SKIP = re.compile(r"(^|/)(\.cache|\.local/share/(Trash|baloo)|\.var/app/[^/]+/cache)$")


class Rescue:
    """Copies a folder tree, leaving out what can't be read. Never replaces a file
    that is already there: one that is exactly what this run copied before (it
    was interrupted) is left as it is; anything else stays too, and the stick's
    file goes next to it. Unfinished files are in `work`, outside the tree.

    Started from a spare, nearly everything on the main stick is in this Home
    already, from the last backup. Those files (same place, size and time) are
    neither counted nor copied: two half-full sticks would otherwise leave no
    room to save the few that are new."""

    def __init__(self, job, disk, who, work=None):
        self.job, self.disk, self.who, self.work = job, disk, who, work
        self.skipped, self.copied, self.bytes, self.done, self.beside, self.had = [], 0, 0, 0, 0, 0

    def here_already(self, name, st, mine):
        """Is this file in the person's own Home (`mine`, or None), unchanged?"""
        if not mine:
            return False
        with as_person(self.who):
            try:
                there = os.lstat(os.path.join(mine, name))
            except OSError:
                return False
        return stat.S_ISREG(there.st_mode) and there.st_size == st.st_size and there.st_mtime_ns == st.st_mtime_ns

    def place_for(self, path, st):
        """Where a file goes: the first free name, or None if an earlier, interrupted
        run has copied it already."""
        with as_person(self.who):
            for place in self.names(path):
                try:
                    there = os.lstat(place)
                except (FileNotFoundError, NotADirectoryError):
                    return place
                if stat.S_ISREG(there.st_mode) and there.st_size == st.st_size \
                        and there.st_mtime_ns == st.st_mtime_ns:
                    return None
                # Something else is there (changed since, or not ours): it stays.
        return None

    def unreadable(self, name, error):
        """Skip one file, unless the whole stick is gone."""
        if not self.disk.same_disk():
            raise Problem("gone", "The stick was unplugged. What was copied so far is in your Home folder.")
        log(f"rescue: can't read a file: {error.strerror}")     # (no names in the journal)
        self.skipped.append(name)

    def walk(self, top):
        """(name, what lstat says) of everything below `top`, folders first."""
        waiting = [""]
        while waiting:
            at = waiting.pop()
            try:
                entries = sorted(os.listdir(os.path.join(top, at)))
            except OSError as e:
                self.unreadable(at + "/", e)
                continue
            for entry in entries:
                name = f"{at}/{entry}" if at else entry
                try:
                    st = os.lstat(os.path.join(top, name))
                except OSError as e:
                    self.unreadable(name, e)
                    continue
                if stat.S_ISDIR(st.st_mode):
                    if SKIP.search(name):
                        continue
                    waiting.append(name)
                yield name, st

    def count(self, top, target, mine):
        """How much is still to be copied."""
        total, before = 0, len(self.skipped)
        for name, st in self.walk(top):
            self.job.check()
            if stat.S_ISREG(st.st_mode) and not self.here_already(name, st, mine) \
                    and self.place_for(os.path.join(target, name), st):
                total += st.st_blocks * 512
        del self.skipped[before:]       # (they'll come up again when copying)
        return total

    def copy(self, top, target, mine=None):
        """mine: the same person's Home on this stick, or None."""
        def there(name):        # (folders and links that this Home has too aren't made again)
            with as_person(self.who):
                return bool(mine) and os.path.lexists(os.path.join(mine, name))

        for name, st in self.walk(top):
            self.job.check()
            source, path = os.path.join(top, name), os.path.join(target, name)
            if stat.S_ISDIR(st.st_mode):
                if not there(name):
                    self.make_folder(path)
            elif stat.S_ISLNK(st.st_mode):
                if there(name):
                    continue
                self.make_folder(os.path.dirname(path))
                with contextlib.suppress(OSError):
                    where = os.readlink(source)
                    with as_person(self.who):
                        os.symlink(where, path)
            elif stat.S_ISREG(st.st_mode):
                if self.here_already(name, st, mine):
                    self.had += 1
                    continue
                self.make_folder(os.path.dirname(path))
                self.copy_file(name, source, path, st)
                self.done += st.st_blocks * 512
                self.job.progress(self.done)

    def make_folder(self, path):
        with as_person(self.who), contextlib.suppress(FileExistsError):
            os.makedirs(path, 0o700)

    def copy_file(self, name, source, path, st):
        place = self.place_for(path, st)
        if place is None:
            return
        if place != path:
            self.beside += 1
        path = place
        part = os.path.join(self.work, "part")
        try:
            fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except OSError as e:
            self.unreadable(name, e)
            return
        try:
            with as_person(self.who):
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(part)
                out = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
            good = True
            try:
                while True:
                    self.job.check()
                    try:
                        data = os.read(fd, MiB)
                    except OSError as e:
                        self.unreadable(name, e)
                        good = False
                        break
                    if not data:
                        break
                    view = memoryview(data)
                    while view:
                        view = view[os.write(out, view):]
                if good:
                    os.fchmod(out, (stat.S_IMODE(st.st_mode) & 0o777) | 0o600)
                    os.utime(out, ns=(st.st_atime_ns, st.st_mtime_ns))
            except BaseException:
                good = False
                raise
            finally:
                os.close(out)
                with as_person(self.who):
                    if good:
                        os.link(part, path)         # (never over anything)
                    os.unlink(part)
            if good:
                self.copied += 1
                self.bytes += st.st_size
        finally:
            os.close(fd)
        if self.copied % 50 == 0 and good:
            free = os.statvfs(os.path.dirname(path))
            if free.f_bavail * free.f_frsize < GiB:
                raise Problem("no-room", "This stick is almost full, so Flint stopped. What was copied so far is in your "
                              "Home folder.")


    @staticmethod
    def names(path):
        """The name, then "name (from the stick).txt", "name (from the stick 2).txt"..."""
        yield path
        folder, base = os.path.split(path)
        stem, dot, ext = base.rpartition(".")
        if not stem or not dot:
            stem, ext = base, ""
        for n in range(1, 1000):
            mark = " (from the stick)" if n == 1 else f" (from the stick {n})"
            yield os.path.join(folder, stem + mark + (f".{ext}" if ext else ""))
        raise Problem("failed", "The files couldn't be copied.")


def save_notes(path, source, finished):
    """(As the person.) Which stick a folder of rescued files is from, and whether
    that run got to its end."""
    tmp = path + ".new"
    with contextlib.suppress(FileNotFoundError):
        os.unlink(tmp)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"source": source, "finished": finished}, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


NOTES = re.compile(r"\.(.+)\.flint-rescue")


def unfinished_of(folder, source, name):
    """Is the folder `name` in "Rescued files" the copy of `source` that a run left
    unfinished? Its notes must be an ordinary file and the folder a real folder:
    a link in either place is never followed (as the person)."""
    target, notes = os.path.join(folder, name), os.path.join(folder, f".{name}.flint-rescue")
    if not is_file(notes) or os.path.islink(target) or not os.path.isdir(target):
        return False
    found = fl.read_json(notes)
    return bool(found) and found.get("source") == source and not found.get("finished")


def rescue_folder(who, title, source):
    """Where this run's files go: (folder, its notes, its work folder). A new
    folder for each run; only an interrupted run of the same stick (`source`: its
    lock's and its file system's IDs, not its name) goes on in its own, whatever
    day it began, so that what it copied isn't copied, or counted, again
    (first-use review, finding 5). The notes and unfinished files are next to it,
    never inside."""
    folder = os.path.join(who.pw_dir, "Rescued files")
    day = datetime.date.today().isoformat()
    base = re.sub(r"[^\w .-]", "", f"{title} {day}").strip() or day
    with as_person(who):
        with contextlib.suppress(FileExistsError):
            os.mkdir(folder, 0o700)
        if os.path.islink(folder) or not os.path.isdir(folder):
            raise Problem("failed", "The folder \"Rescued files\" can't be used.")
        # First an unfinished copy of the same stick, of any day (the newest if
        # there are several), then a new folder named after today.
        def begun(name):
            with contextlib.suppress(OSError):
                return os.lstat(os.path.join(folder, f".{name}.flint-rescue")).st_mtime_ns
            return 0
        try:
            names = [m.group(1) for m in map(NOTES.fullmatch, os.listdir(folder)) if m]
        except OSError:
            names = []
        names = sorted((n for n in names if n not in (".", "..")), key=begun, reverse=True)
        found = next((n for n in names if unfinished_of(folder, source, n)), None)
        for n in range(1, 1000):
            if found is not None:
                break
            name = base if n == 1 else f"{base} ({n})"
            notes = os.path.join(folder, f".{name}.flint-rescue")
            if not os.path.lexists(os.path.join(folder, name)) and not os.path.lexists(notes):
                os.mkdir(os.path.join(folder, name), 0o700)
                save_notes(notes, source, False)
                found = name
        if found is None:
            raise Problem("failed", "The folder \"Rescued files\" can't be used.")
        target, notes = os.path.join(folder, found), os.path.join(folder, f".{found}.flint-rescue")
        work = os.path.join(folder, f".{found}.flint-unfinished")
        with contextlib.suppress(FileExistsError):
            os.mkdir(work, 0o700)
        if os.path.islink(work) or not os.path.isdir(work):
            raise Problem("failed", "The folder \"Rescued files\" can't be used.")
        return target, notes, work


def own_home(who, name):
    """The Home on this stick that belongs to the folder `name` in /home on the
    other one: only the person's own (nobody may look into another's)."""
    return who.pw_dir if name == who.pw_name else None


def copy_files(job, disk, password, uid):
    """Copy the other stick's Home to "Rescued files" in this person's Home."""
    try:
        who = pwd.getpwuid(uid)
    except KeyError:
        raise Problem("failed", "Flint doesn't know whose files these will be.") from None
    with fl.no_backup_running():
        fs.clean_up_leftovers()
        job.stage("rescue-open")
        ident = other_stick(disk)
        if not ident:
            raise Problem("lock", "The lock of this stick has to be repaired first.")
        with Stick(disk, job, "rescue", readonly=True) as stick:
            open_stick(stick, ident, password, old_lock=True)
            homes = look_at_home(stick)
            try:
                people = sorted(n for n in os.listdir(homes)
                                if os.path.isdir(os.path.join(homes, n)) and not os.path.islink(os.path.join(homes, n)))
            except OSError as e:
                raise Problem("unreadable", "The files on that stick can't be read any more.") from e
            job.stage("rescue-count")
            rescue = Rescue(job, disk, who)
            target, notes, work = rescue_folder(who, disk.model, f"{ident}:{stick.fsid()}")
            # Usually there's one person: their files go right into the folder.
            places = {n: os.path.join(target, n) if len(people) > 1 else target for n in people}
            total = sum(rescue.count(os.path.join(homes, n), places[n], own_home(who, n)) for n in people)
            free = os.statvfs(who.pw_dir)
            room = free.f_bavail * free.f_frsize
            log(f"rescue: {total} bytes to copy, {room} bytes free")
            if total + 2 * GiB > room:
                with as_person(who), contextlib.suppress(OSError):
                    os.rmdir(work)
                    os.rmdir(target)        # (only if it's a new, empty one)
                    os.unlink(notes)
                raise Problem("no-room", f"{fs.nice_size(total)} of files are only on that stick, but this one has room "
                              f"for {fs.nice_size(max(0, room - 2 * GiB))}. Make room here, or open its files and copy "
                              "the ones you need most to another drive.")
            rescue.work = work
            job.stage("rescue-copy", total=total)
            try:
                for name in people:
                    if len(people) > 1:
                        rescue.make_folder(places[name])
                    rescue.copy(os.path.join(homes, name), places[name], own_home(who, name))
            except OSError as e:
                if e.errno in (errno.ENOSPC, errno.EDQUOT):
                    raise Problem("no-room", "This stick is full. What was copied so far is in your Home folder.") from e
                raise
            finally:
                report = write_skipped(target, who, rescue.skipped)
            with as_person(who):
                save_notes(notes, f"{ident}:{stick.fsid()}", True)
                with contextlib.suppress(OSError):
                    os.rmdir(work)
            fl.run(["sync", "--file-system", target], timeout=3600)
            return {"folder": target, "copied": rescue.copied, "skipped": len(rescue.skipped), "bytes": rescue.bytes,
                    "beside": rescue.beside, "had": rescue.had, "report": report}


def write_skipped(target, who, names):
    """The list of what couldn't be read, next to the folder (never inside it,
    where it could meet a file of the same name). Returns its path, or ""."""
    path = target + " - files that could not be read.txt"
    with contextlib.suppress(OSError), as_person(who):
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)
        if not names:
            return ""
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", errors="replace") as f:
            f.write("These files couldn't be read from the damaged stick:\n\n" + "\n".join(names) + "\n")
        return path
    return ""


# --- Open its files (to look at them, before replacing a spare that was used) ---------------------------------------

class OpenFiles:
    """The other stick's Home, read-only, at /run/flint/other-stick, where the
    file manager can see it. (The service itself has its own list of mounts.)
    And the files of the backups before it that a spare keeps (audit G7), each in
    /run/flint/other-stick-DATE; earlier() lists them."""
    where = "/run/flint/other-stick"

    def __init__(self, job, disk, password):
        self.before = []                    # [(when it was made, folder)], newest first
        self.stick = Stick(disk, job, "files", readonly=True)
        try:
            open_stick(self.stick, other_stick(disk), password, old_lock=True)
            inside = self.stick.fsid()
            if not inside or inside in fs.own_filesystems():
                raise Problem("unreadable", "That stick's contents can't be read.")
            home_on(look_inside(self.stick, LOOKS[:2]))
            self.made = fb.live_copy(self.stick.top)[1]
            self.show("@home", self.where)
            # (If one of these can't be shown, the stick's files are open all the same.)
            for number, made in fb.earlier(self.stick.top).items():
                where = f"{self.where}-{made[:10]}-{number}"
                with contextlib.suppress(Problem, OSError):
                    self.show(f".flint-backup/home-{number}", where)
                    self.before.append((made, where))
            self.stick.unmount(self.stick.top)
        except BaseException:
            self.close()
            raise

    @staticmethod
    def outside(*args, ok=(0,)):
        return fl.run(["nsenter", "--mount=/proc/1/ns/mnt", "--", *args], timeout=120, ok=ok)

    def show(self, subvolume, where):
        os.makedirs(where, mode=0o755, exist_ok=True)
        last = None
        for way in ("ro", "ro,rescue=nologreplay"):
            try:
                self.outside("mount", "-t", "btrfs", "-o", f"{way},subvol={subvolume},{fs.APART}", self.stick.mapper,
                             where)
                return
            except fl.LuksError as e:
                last = e
        raise Problem("unreadable", "That stick's contents can't be read.") from last

    def folder(self, where=None):
        """The person's own folder, if there is only one."""
        where = where or self.where
        try:
            names = [n for n in os.listdir(where) if not n.startswith(".")]
        except OSError:
            names = []
        return os.path.join(where, names[0]) if len(names) == 1 else where

    def earlier(self):
        return [{"made": made, "folder": self.folder(where)} for made, where in self.before]

    def close(self):
        """Raises Problem if a program still has one of the files open."""
        for where in [w for _, w in self.before] + [self.where]:
            if fl.run(["mountpoint", "-q", where], timeout=30, ok=ANY).returncode == 0:
                done = self.outside("umount", where, ok=ANY)
                if done.returncode != 0:
                    if self.stick.disk.same_disk():
                        raise Problem("in-use", "Close the files you opened from that stick first.")
                    self.outside("umount", "--lazy", where, ok=ANY)
            if where != self.where:
                with contextlib.suppress(OSError):
                    os.rmdir(where)
        self.stick.close()
