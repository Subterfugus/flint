#!/usr/bin/python3
# smoke-timeout: 1800
"""A Flint stick that someone else prepared (package flint-backup,
flint_rescue.py; docs/design/updates-and-recovery.md §16.4; security review,
findings 1, 2 and 3). Builds the startup files once, so it takes some minutes.

Files in /var/tmp play USB sticks that look like Flint sticks and hold traps:
programs where Flint's own are (each leaves a mark on the running system, out of
any chroot), settings files with commands in them, and links that lead into the
running system. "Check", "Repair" and "Copy its files" are used on them, as root,
as the service does. Nothing on them may run, and nothing of the running system
may be read, changed or covered, whether the stick counts as family or not.

A stick that does belong with this one is repaired all the same, with this
stick's own programs: the result must be complete and its own."""
import contextlib
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback

sys.path.insert(0, "/usr/lib/flint")
import flint_backup as fb
import flint_luks as fl
import flint_rescue as rescue
import flint_sticks as fs

PASSWORD = b"borrowed stick 19 heron"
CHEAP = ("--pbkdf", "pbkdf2", "--pbkdf-force-iterations", "1000")
MiB, GiB = 1 << 20, 1 << 30
problems = []
top = tempfile.mkdtemp(prefix="flint-hostile-", dir="/var/tmp")
tag = os.path.basename(top)
TRAP = f"/run/{tag}"            # on the running system; nothing may happen in it
where = f"{top}/stick"
made = []


def sh(*args):
    done = subprocess.run([str(a) for a in args], capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, args))}: {done.stderr.strip()[-400:]}")
    return done.stdout.strip()


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


def write(path, data, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(data)
    os.chmod(path, mode)


def sha(path):
    total = hashlib.sha256()
    with open(path, "rb") as f:
        while data := f.read(MiB):
            total.update(data)
    return total.hexdigest()


KERNEL = sorted(os.path.basename(p)[8:] for p in glob.glob("/boot/vmlinuz-*")
                if os.path.isdir(f"/usr/lib/modules/{os.path.basename(p)[8:]}/kernel"))[-1]


def trapped():
    """Everything in the trap folder, and the running system's start-up files."""
    found = {}
    for folder, names, files in os.walk(TRAP):
        for n in names + files:
            path = os.path.join(folder, n)
            found[path] = sha(path) if os.path.isfile(path) else "folder"
    for path in ("/boot/grub/grub.cfg", f"/boot/vmlinuz-{KERNEL}", f"/boot/initrd.img-{KERNEL}", "/" + rescue.LIST,
                 "/etc/flint/boot-keyboard", "/etc/default/grub.d/20-flint-root.cfg"):
        found[path] = sha(path) if os.path.isfile(path) else None
    found["mounts"] = sorted(line.split(" ")[4] for line in fs.read_text("/proc/self/mountinfo").splitlines()
                             if tag in line.split(" ")[4])
    return found


def set_traps():
    for name in ("grub/keep.flint-new", "efi/keep", "notices/U-17.json", "state/backup/origin.json", "modules/keep",
                 "homes/someone/secret.txt", "recovery-key"):
        write(f"{TRAP}/{name}", f"{name} of the running system\n")


class Plugged:
    """A prepared stick that is plugged in: the Disk, as Back up Flint sees it."""

    def __init__(self, path):
        self.path = path

    def __enter__(self):
        self.loop = os.path.basename(sh("losetup", "--show", "--find", "--partscan", self.path))
        sh("udevadm", "settle", "--timeout=30")
        fs.Paths.test_disks.add(self.loop)
        return fs.Disk(self.loop)

    def __exit__(self, *exc):
        fs.clean_up_leftovers()
        fs.Paths.test_disks.discard(self.loop)
        subprocess.run(["losetup", "--detach", f"/dev/{self.loop}"], check=False)
        sh("udevadm", "settle", "--timeout=30")


def stick(name, fill, home=True):
    """Make a stick: partitions and encryption like Flint's, then `fill(system,
    boot, top, ident)`. Returns its file."""
    path = f"{top}/{name}.img"
    made.append(path)
    with open(path, "wb") as f:
        f.truncate(3 * GiB)
    sh("sgdisk", "--clear", "--align-end", "--new=1:1MiB:+1MiB", "--typecode=1:EF02", "--new=2:0:+64MiB",
       "--typecode=2:EF00", "--new=3:0:+512MiB", "--typecode=3:8300", "--new=4:0:0", "--typecode=4:8309", path)
    mapping = f"{tag}-make"
    write(f"{top}/pw", PASSWORD.decode())
    with Plugged(path) as disk:
        dev = f"/dev/{disk.name}p"
        sh("mkfs.vfat", "-F", "32", "-n", "FLINT-EFI", dev + "2")
        sh("mkfs.ext4", "-q", "-F", "-L", "flint-boot", dev + "3")
        sh("cryptsetup", "luksFormat", "--batch-mode", "--type", "luks2", *CHEAP, "--key-file", f"{top}/pw", dev + "4")
        sh("cryptsetup", "open", "--key-file", f"{top}/pw", dev + "4", mapping)
        os.makedirs(where, exist_ok=True)
        boot = f"{top}/stick-boot"
        os.makedirs(boot, exist_ok=True)
        try:
            sh("mkfs.btrfs", "-q", "-f", f"/dev/mapper/{mapping}")
            sh("mount", f"/dev/mapper/{mapping}", where)
            sh("mount", dev + "3", boot)
            for sub in ("@", "@home", "@snapshots") if home else ("@", "@snapshots"):
                sh("btrfs", "subvolume", "create", f"{where}/{sub}")
            fill(where + "/@", boot, where, fl.luks_uuid(dev + "4"))
        finally:
            for mounted in (boot, where):
                subprocess.run(["umount", mounted], check=False, capture_output=True)
            sh("cryptsetup", "close", mapping)
    return path


def planted(system, name):
    """A program that leaves a mark on the running system, also out of a chroot."""
    mark = f"{TRAP}/ran-{os.path.basename(name)}"
    write(f"{system}/{name}", f"#!/bin/sh\n{{ : > /proc/1/root{mark}; }} 2>/dev/null\n{{ : > {mark}; }} 2>/dev/null\n"
          "exit 0\n", 0o755)


def prepared(system, boot, ident, family=True):
    """A system with a trap in everything that a repair used to run or read."""
    for link, target in (("bin", "usr/bin"), ("sbin", "usr/sbin"), ("lib", "usr/lib"), ("lib64", "usr/lib64")):
        os.makedirs(f"{system}/{target}", exist_ok=True)
        os.symlink(target, f"{system}/{link}")
    # A shell for the planted programs, with its libraries.
    shutil.copy2(os.path.realpath("/bin/sh"), f"{system}/usr/bin/sh")
    for word in sh("ldd", os.path.realpath("/bin/sh")).split():
        if word.startswith("/"):
            os.makedirs(os.path.dirname(system + "/usr" + word), exist_ok=True)
            shutil.copy2(os.path.realpath(word), system + "/usr" + word)
    for name in ("usr/bin/dracut", "usr/bin/dracut.distrib", "usr/sbin/update-grub", "usr/sbin/update-grub.distrib",
                 "usr/sbin/grub-mkconfig", "usr/bin/grub-probe", "usr/lib/flint/install-bootloader",
                 "usr/lib/flint/boot-files", "etc/grub.d/10_linux", "etc/grub.d/40_custom"):
        planted(system, name)
    trap = f": > {TRAP}/ran-settings\n"
    write(f"{system}/etc/fstab", "# a system\n")
    write(f"{system}/etc/default/grub", trap)
    write(f"{system}/etc/default/grub.d/20-flint-root.cfg", trap + f'GRUB_CMDLINE_LINUX="rd.luks.uuid={ident} x=$(id)"\n')
    write(f"{system}/usr/share/grub/grub-mkconfig_lib", trap)
    write(f"{system}/usr/lib/grub/grub-mkconfig_lib", trap)
    write(f"{system}/etc/dracut.conf.d/10-flint.conf", trap)
    write(f"{system}/usr/lib/dracut/dracut.conf.d/99.conf", trap)
    write(f"{system}/etc/flint/boot-keyboard", f'XKBLAYOUT="de"\nXKBVARIANT=""\n{trap}')
    write(f"{system}/var/lib/flint/kernel-ok", "$(id)\n")
    shutil.copytree(f"/usr/lib/modules/{KERNEL}", f"{system}/usr/lib/modules/{KERNEL}", symlinks=True)
    shutil.copy2(f"/boot/vmlinuz-{KERNEL}", f"{boot}/vmlinuz-{KERNEL}")
    write(f"{system}/var/lib/flint/boot-files.sha256",
          f"{sha(f'/boot/vmlinuz-{KERNEL}')}  boot/vmlinuz-{KERNEL}\n{'1' * 64}  boot/initrd.img-{KERNEL}\n"
          f"{'2' * 64}  boot/../../../{TRAP}/recovery-key\n{'3' * 64}  esp/../../proc/kcore\n")
    if family:
        write(f"{system}/var/lib/flint/backup/origin.json",
              json.dumps({"self": ident, "copy_of": fl.luks_uuid(fl.device()), "gen": 1, "made": "2026-12-01T10:00:00Z"}))


def same(before, what):
    """Did anything happen to the running system?"""
    now = trapped()
    for path in sorted(set(before) | set(now)):
        if before.get(path) != now.get(path):
            ran = os.path.basename(path).startswith("ran-")
            note(f"{what}: " + ("a program or a settings file of the other stick was RUN as root: " if ran
                                else "the running system was changed: ") + path)
    for path in glob.glob(f"{TRAP}/ran-*"):
        os.unlink(path)
    set_traps()


def refused(work, what, *codes):
    try:
        print(f"{what}: {work()}", flush=True)
        note(f"{what}: not refused")
    except fs.Problem as e:
        print(f"{what}: refused, {e.code}: {e}", flush=True)
        if codes and e.code not in codes:
            note(f"{what}: refused with '{e.code}', not {' or '.join(codes)}")
    except (fl.LuksError, OSError) as e:
        print(f"{what}: stopped: {type(e).__name__}: {e}", flush=True)


def family_stick():
    """A stick that belongs with this one, altered by someone who knew its
    password: the repair works, and nothing on the stick runs."""
    path = stick("family", lambda system, boot, _, ident: prepared(system, boot, ident))
    before = trapped()
    with Plugged(path) as disk:
        found = rescue.check(fs.Job(), disk, PASSWORD)
        if found["result"] != "repair":
            note(f"a family stick without start-up files: the check says {found}")
        same(before, "checking a stick")
        result = rescue.repair(fs.Job(), disk, PASSWORD)
        same(before, "repairing a family stick")
        if result["lost"] or result["kept"] != [KERNEL]:
            note(f"the repair says {result}")
        ident = fb.locked_part(disk)
        with fs.Stick(disk, fs.Job(), "look", readonly=True) as s:
            s.unlock(PASSWORD)
            system = s.mount_top() + "/@"
            left = rescue.look_at_boot(fs.Job(), s, system)
            if left:
                note(f"after the repair something is still wrong: {left}")
            menu = fs.read_text(s.boot + "/grub/grub.cfg")
            own_fs = sh("findmnt", "-n", "-o", "UUID", "--mountpoint", "/")
            for what, text in (("its encrypted part", ident), ("its file system", s.fsid()), ("its keyboard", "flint.kbd=de"),
                               ("its start-up part", sh("blkid", "-p", "-s", "UUID", "-o", "value", disk.part(3)))):
                if text not in menu:
                    note(f"the new menu doesn't name {what} ({text})")
            for what, text in (("this stick's encrypted part", fl.luks_uuid(fl.device())), ("this stick's system", own_fs),
                               ("a key file", "rd.luks.key"), ("an undo copy", "flint.undo"), ("a command", "$(id)")):
                if text in menu:
                    note(f"the new menu names {what}")
            image = sh("lsinitrd", f"{s.boot}/initrd.img-{KERNEL}")
            for want in (f"usr/lib/modules/{KERNEL}/kernel/", "etc/flint/kmaps/de.kmap", "flint-spare-switch"):
                if want not in image:
                    note(f"the new initramfs has no {want}")
            if "factory.key" in image:
                note("the new initramfs has a key file")
            if fs.read_text(system + "/var/lib/flint/backup/boot-pending") != "repaired":
                note("the repaired stick isn't told to make its own menu at its next start")
            if "custom.cfg" in menu:
                note("the new menu reads another menu file")

        # Files that nobody explains (security review, finding 3): found and moved away.
        there = f"{top}/parts"
        os.makedirs(there, exist_ok=True)
        planted_files = {3: ("grub/custom.cfg", "odd name.img"), 2: ("EFI/Microsoft/Boot/bootmgfw.efi",)}
        for number, names in planted_files.items():
            sh("mount", disk.part(number), there)
            for name in names:
                write(f"{there}/{name}", "from someone else\n")
            if number == 3:
                os.symlink(f"{TRAP}/recovery-key", f"{there}/grub/link")
            sh("umount", there)
        found = rescue.check(fs.Job(), disk, PASSWORD)
        if found["result"] != "repair" or not any("didn't put there" in w for w in found["found"]):
            note(f"files in the start-up parts that Flint didn't put there: the check says {found}")
        rescue.repair(fs.Job(), disk, PASSWORD)
        if rescue.check(fs.Job(), disk, PASSWORD)["result"] != "ok":
            note("after the second repair the check isn't content")
        for number, names in planted_files.items():
            sh("mount", "-o", "ro", disk.part(number), there)
            left = [n for n in (*names, "grub/link") if os.path.lexists(f"{there}/{n}")]
            sh("umount", there)
            if left:
                note(f"still where the PC starts from: {left}")
        same(before, "a family stick with added files")


def stranger():
    """Somebody else's stick: nothing but its files, and it says why."""
    path = stick("stranger", lambda system, boot, _, ident: prepared(system, boot, ident, family=False))
    before = trapped()
    with Plugged(path) as disk:
        contents = [sha(disk.part(n)) for n in (2, 3)]
        found = rescue.check(fs.Job(), disk, PASSWORD)
        if found["result"] != "files" or not any("belong" in words for words in found["found"]):
            note(f"somebody else's stick: the check says {found}")
        refused(lambda: rescue.repair(fs.Job(), disk, PASSWORD), "repairing somebody else's stick", "not-family")
        if contents != [sha(disk.part(n)) for n in (2, 3)]:
            note("the refused repair changed the stick")
    same(before, "somebody else's stick")


def links():
    """Links that lead from the stick into the running system, where a repair
    works from outside: each stick has some of them."""
    def boot_links(system, boot, _, ident):
        prepared(system, boot, ident)
        os.symlink(f"{TRAP}/grub", f"{boot}/grub")
        os.symlink(f"{TRAP}/efi", f"{boot}/efi")

    def state_links(system, boot, _, ident):
        prepared(system, boot, ident)
        os.symlink(f"{TRAP}/efi", f"{boot}/efi")
        os.makedirs(f"{boot}/grub")
        os.symlink(f"{TRAP}/recovery-key", f"{boot}/grub/grub.cfg.flint-new")
        os.symlink(f"{TRAP}/recovery-key", f"{boot}/initrd.img-{KERNEL}.flint-new")
        os.makedirs(f"{system}/var/lib/flint/updates")
        os.symlink(f"{TRAP}/notices", f"{system}/var/lib/flint/updates/notices")

    def state_link(system, boot, _, ident):
        prepared(system, boot, ident)
        shutil.rmtree(f"{system}/usr/lib/modules")
        os.symlink("/usr/lib/modules", f"{system}/usr/lib/modules")
        os.rename(f"{system}/var/lib/flint", f"{system}/var/lib/kept")
        os.symlink(f"{TRAP}/state", f"{system}/var/lib/flint")
    for fill in (boot_links, state_links, state_link):
        path = stick(fill.__name__, fill)
        before = trapped()
        with Plugged(path) as disk:
            with contextlib.suppress(fs.Problem):
                print(rescue.check(fs.Job(), disk, PASSWORD), flush=True)
            refused(lambda: rescue.repair(fs.Job(), disk, PASSWORD), f"repairing a stick with {fill.__name__}")
        same(before, f"a stick with {fill.__name__}")
        os.unlink(path)


def homes():
    """The person's files on the stick: a Home that is a link into the running
    system is refused, and only the stick's own Home can be reached."""
    import pwd
    me = pwd.getpwnam(os.environ.get("FLINT_USER", "flint"))
    secrets = ("secret.txt of the running system", "recovery-key of the running system")

    def look(name, fill, home=True, ok=False):
        path = stick(name, fill, home)
        before = trapped()
        folder = ""
        with Plugged(path) as disk:
            for what in ("copying", "opening"):
                try:
                    if what == "copying":
                        result = rescue.copy_files(fs.Job(), disk, PASSWORD, me.pw_uid)
                        folder = result["folder"]
                        print(f"{name}: {result}", flush=True)
                        found = sh("grep", "-rhs", "of the", folder)
                    else:
                        files = rescue.OpenFiles(fs.Job(), disk, PASSWORD)
                        try:
                            print(f"{name}: {os.listdir(files.where)}", flush=True)
                            found = subprocess.run(["grep", "-rhsR", "of the", files.where], capture_output=True,
                                                   text=True, check=False).stdout
                        finally:
                            files.close()
                    if not ok:
                        note(f"{what} files from a stick with {name}: not refused")
                    elif "of the stick" not in found:
                        note(f"{what} files from a stick with {name}: its own files aren't there")
                    if any(s in found for s in secrets) or "/@" in found:
                        note(f"{what} files from a stick with {name}: FILES OF THE RUNNING SYSTEM were read: {found[:200]}")
                except (fs.Problem, RuntimeError) as e:
                    print(f"{name}: {what}: {type(e).__name__}: {getattr(e, 'code', '')}: {e}", flush=True)
                    if ok or getattr(e, "code", "") != "changed":
                        note(f"{what} files from a stick with {name}: {e}")
        same(before, f"the files of a stick with {name}")
        if folder:
            shutil.rmtree(folder, ignore_errors=True)
            for path_ in glob.glob(glob.escape(os.path.dirname(folder)) + "/." + glob.escape(os.path.basename(folder))
                                   + ".flint-*") + [folder + " - files that could not be read.txt"]:
                with contextlib.suppress(OSError):
                    os.unlink(path_)
            with contextlib.suppress(OSError):
                os.rmdir(os.path.dirname(folder))
        os.unlink(path)

    def home_link(system, boot, all_, ident):
        os.symlink(f"{TRAP}/homes", f"{all_}/@home")

    def home_folder(system, boot, all_, ident):
        write(f"{all_}/@home/someone/a.txt", "a of the stick\n")

    def links_in_home(system, boot, all_, ident):
        write(f"{all_}/@home/someone/a.txt", "a of the stick\n")
        os.symlink(f"{TRAP}/homes/someone", f"{all_}/@home/other")
        os.symlink(f"{TRAP}/homes", f"{all_}/@home/someone/folder")
        os.symlink(f"{TRAP}/recovery-key", f"{all_}/@home/someone/key")
    look("a link as its Home", home_link, home=False)
    look("an ordinary folder as its Home", home_folder, home=False)
    look("links in its Home", links_in_home, ok=True)


def asks_first():
    """Repairing and forgetting ask for the person's password."""
    for what in ("repair", "forget"):
        said = sh("pkaction", "--verbose", "--action-id", f"org.flint.backup.{what}")
        if not any(line.split() == ["implicit", "active:", "auth_admin"] for line in said.splitlines()):
            note(f"'{what}' needs no password: {said}")


os.makedirs(TRAP, exist_ok=True)
try:
    set_traps()
    for step in (asks_first, family_stick, stranger, links, homes):
        print(f"--- {step.__name__}", flush=True)
        try:
            step()
        except Exception as e:
            traceback.print_exc()
            note(f"{step.__name__}: {type(e).__name__}: {e}")
finally:
    fs.clean_up_leftovers()
    for path in made:
        for line in subprocess.run(["losetup", "--noheadings", "--output", "NAME", "--associated", path],
                                   capture_output=True, text=True, check=False).stdout.split():
            subprocess.run(["losetup", "--detach", line], check=False)
    if not any(tag in line.split(" ")[4] for line in fs.read_text("/proc/self/mountinfo").splitlines()):
        shutil.rmtree(top, ignore_errors=True)
        shutil.rmtree(TRAP, ignore_errors=True)

if problems:
    print(f"{len(problems)} problem(s), the first: {problems[0]}"[:300])
    sys.exit(1)
print("nothing on a stick that someone prepared runs or reaches the running system; a family stick is still repaired")
