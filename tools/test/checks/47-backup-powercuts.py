#!/usr/bin/python3
# smoke-timeout: 7200
# smoke-stage: 2 a long run of power cuts through backups (15 to 60 minutes)
"""Back up Flint on scratch disks (package flint-backup, flint_backup.py;
docs/design/backup.md §8 and §15; tests BK-2, BK-3, BK-4, BK-5, BK-6, BK-12,
BK-14, BK-19, BK-21, BK-24, BK-27). Takes 15 to 60 minutes.

Two files in /var/tmp play the main stick (a very small "Flint") and the spare.
On the real stick nothing but those files is changed.

"Power cut" here: at every named point of a run, both files are copied at once
(cp --reflink), WITHOUT telling the file systems on them. Such a copy has what
they had sent to the sticks by then, and nothing that was still on its way. (Not
covered: a stick that loses what it had already accepted.) Then, for each copy:
  - the spare is started ALONE, the main stick gone, as a PC would: GRUB's view
    of its menu and kernel (debugfs -c: without the journal, as GRUB reads it),
    its initramfs step (the real flint-spare-switch), then @ and @home. Kernel,
    initramfs, system and files must be ONE backup, the old or the new one,
    complete (every file compared), and the system must have that kernel's
    modules. No retry before this;
  - then, separately, on the copy as it was at the cut: the next backup must
    work, and not take the spare for one that was used.
The real thing, with real start-ups: 48 and 49."""
import contextlib
import glob
import hashlib
import json
import os
import pwd
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import types

sys.path.insert(0, "/usr/lib/flint")
import flint_backup as fb
import flint_luks as fl
import flint_rescue as rescue
import flint_sticks as fs
import password_change as pc

PASSWORD, OTHER = b"old horse 81 tusk", b"new kettle 47 parade"
NEWER = b"third lantern 12 moss"
CHEAP = "--pbkdf pbkdf2 --pbkdf-force-iterations 1000"
MiB, GiB = 1 << 20, 1 << 30
problems = []
top = tempfile.mkdtemp(prefix="flint-backup-", dir="/var/tmp")
tag = os.path.basename(top)
run = f"/run/{tag}"
os.makedirs(run)
MAIN, SPARE = f"{top}/main.img", f"{top}/spare.img"
ROOT, HOME, SNAPS, BOOT = (f"{run}/{n}" for n in ("root", "home", "snaps", "boot"))


def sh(*args, **kw):
    done = subprocess.run([str(a) for a in args], capture_output=True, text=True, **kw)
    if done.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, args))}: {done.stderr.strip()[-400:]}")
    return done.stdout.strip()


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


def attach(path):
    # (btrfs would refuse an older state of a file system it has seen before.)
    subprocess.run(["btrfs", "device", "scan", "--forget"], capture_output=True)
    loop = sh("losetup", "--show", "--find", "--partscan", path)
    sh("udevadm", "settle", "--timeout=30")
    return os.path.basename(loop)


def detach(loop):
    sh("sync")
    sh("losetup", "--detach", f"/dev/{loop}")
    sh("udevadm", "settle", "--timeout=30")


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb" if isinstance(data, bytes) else "w") as f:
        f.write(data)


def content(path, size=-1, at=0):
    with open(path, "rb") as f:
        f.seek(at)
        return f.read(size)


def manifest(folder):
    """Every file below a folder with its checksum, its mode and its owner."""
    found = {}
    for at, _, names in os.walk(folder):
        for n in names:
            path = os.path.join(at, n)
            st = os.lstat(path)
            what = os.readlink(path) if os.path.islink(path) else hashlib.sha256(content(path)).hexdigest()
            found[os.path.relpath(path, folder)] = (what, st.st_mode, st.st_uid)
    return found


# --- A very small main stick -----------------------------------------------------------

class Main:
    loop = None
    mapping = tag + "-main"
    default = None              # the kernel the menu starts

    @classmethod
    def make(cls):
        with open(MAIN, "wb") as f:
            f.truncate(3 * GiB)
        sh("sgdisk", "--clear", "--align-end", "--new=1:1MiB:+1MiB", "--typecode=1:EF02", "--new=2:0:+64MiB",
           "--typecode=2:EF00", "--new=3:0:+256MiB", "--typecode=3:8300", "--new=4:0:0", "--typecode=4:8309", MAIN)
        cls.loop = attach(MAIN)
        dev = f"/dev/{cls.loop}p"
        sh("mkfs.vfat", "-F", "32", "-n", "FLINT-EFI", dev + "2")
        sh("mkfs.ext4", "-q", "-F", "-L", "flint-boot", dev + "3")
        write(f"{run}/pw", PASSWORD)
        sh("cryptsetup", "luksFormat", "--batch-mode", "--type", "luks2", *CHEAP.split(), "--sector-size", "4096",
           "--key-slot", "0", "--key-file", f"{run}/pw", dev + "4")
        sh("cryptsetup", "open", "--key-file", f"{run}/pw", dev + "4", cls.mapping)
        sh("mkfs.btrfs", "-q", "-f", f"/dev/mapper/{cls.mapping}")
        sh("mount", f"/dev/mapper/{cls.mapping}", ROOT)
        for n in ("@", "@home", "@snapshots"):
            sh("btrfs", "subvolume", "create", f"{ROOT}/{n}")
        sh("umount", ROOT)
        cls.mount()
        cls.fill()

    @classmethod
    def mount(cls):
        for where, sub in ((ROOT, "@"), (HOME, "@home"), (SNAPS, "@snapshots")):
            sh("mount", "-o", f"noatime,compress=zstd:1,subvol={sub}", f"/dev/mapper/{cls.mapping}", where)
        sh("mount", f"/dev/{cls.loop}p3", BOOT)
        fs.Paths.test_own = cls.loop
        fl.Paths.device = f"/dev/{cls.loop}p4"

    @classmethod
    def attach(cls, path=MAIN):
        cls.loop = attach(path)
        sh("cryptsetup", "open", "--key-file", f"{run}/pw", f"/dev/{cls.loop}p4", cls.mapping)
        cls.mount()

    @classmethod
    def detach(cls):
        for where in (BOOT, SNAPS, HOME, ROOT):
            subprocess.run(["umount", where], capture_output=True)
        subprocess.run(["cryptsetup", "close", cls.mapping], capture_output=True)
        if cls.loop:
            detach(cls.loop)
        cls.loop = None

    @classmethod
    def ids(cls):
        return fb.ids_of(fs.Disk(cls.loop), fl.luks_uuid(fl.Paths.device), sh("findmnt", "-n", "-o", "UUID", ROOT))

    @classmethod
    def menu(cls, *versions):
        i = cls.ids()
        entries = "".join(f"""menuentry 'Flint {v}' --class gnu-linux --id flint-{v} {{
\tsearch --no-floppy --fs-uuid --set=root {i['boot']}
\tlinux\t/vmlinuz-{v} root=UUID={i['filesystem']} ro rootflags=subvol=@ rd.luks.uuid={i['luks']}
\tinitrd\t/initrd.img-{v}
}}
""" for v in versions)
        cls.default = versions[0]
        write(f"{BOOT}/grub/grub.cfg", entries + f"menuentry 'Undo the last update' --id flint-undo {{\n"
              f"\tlinux\t/vmlinuz-{versions[0]} x\n\tinitrd\t/initrd.img-{versions[0]}\n}}\n")

    @classmethod
    def fill(cls):
        i = cls.ids()
        write(f"{ROOT}/etc/fstab", f"UUID={i['filesystem']} / btrfs subvol=@ 0 0\n"
              f"UUID={i['filesystem']} /home btrfs subvol=@home 0 0\n"
              f"PARTUUID={i['part3']} /boot ext4 nofail 0 2\nPARTUUID={i['part2']} /boot/efi vfat nofail 0 2\n")
        write(f"{ROOT}/etc/default/grub.d/20-flint-root.cfg",
              f'GRUB_CMDLINE_LINUX="rd.luks.uuid={i["luks"]} rd.luks.options={i["luks"]}=discard,tries=0"\n')
        write(f"{ROOT}/etc/unrelated.conf", "nothing to change here\n")
        write(f"{ROOT}/var/lib/flint/handover/state", f"phase=done\nluks_uuid_new={i['luks']}\n")
        write(f"{ROOT}/var/lib/flint/boots.log", "2026-12-01T10:00:00Z\n")
        write(f"{ROOT}/var/lib/flint/session-running", "")
        os.makedirs(f"{ROOT}/var/cache/apt")
        sh("btrfs", "subvolume", "create", f"{ROOT}/var/cache/apt/archives")
        write(f"{ROOT}/var/cache/apt/archives/big.deb", os.urandom(MiB))
        fl.write_keyslots(fl.new_keyslots(i["luks"], 0))
        for n in range(300):
            write(f"{ROOT}/usr/share/x/{n % 7}/{n}", f"file {n}\n" * (n % 50))
        for n in range(40):
            write(f"{HOME}/ann/Documents/{n}.txt", os.urandom(random.randint(10, 200_000)))
        write(f"{HOME}/ann/big.bin", os.urandom(60 * MiB))
        os.chmod(f"{HOME}/ann/Documents/1.txt", 0o4751)
        os.symlink("big.bin", f"{HOME}/ann/link")
        # Names that rescuing files must not take for its own (review finding 4).
        write(f"{HOME}/ann/notes.part", "a real file whose name ends in .part\n")
        write(f"{HOME}/ann/Files that could not be read.txt", "my own list\n")
        for version in ("1.0", "2.0"):
            cls.kernel(version)
        cls.menu("2.0", "1.0")
        sh("sync")          # all this was written long before anyone makes a backup

    @staticmethod
    def kernel(version):
        write(f"{BOOT}/vmlinuz-{version}", os.urandom(3 * MiB))
        write(f"{BOOT}/initrd.img-{version}", os.urandom(9 * MiB))
        write(f"{ROOT}/usr/lib/modules/{version}/modules.dep", f"modules of {version}\n")

    @classmethod
    def change(cls):
        """What a week of use does: files, and a new kernel instead of an old one."""
        write(f"{HOME}/ann/Documents/new.txt", os.urandom(5 * MiB))
        os.unlink(f"{HOME}/ann/Documents/3.txt")
        os.rename(f"{HOME}/ann/Documents/4.txt", f"{HOME}/ann/four.txt")
        with open(f"{HOME}/ann/big.bin", "r+b") as f:
            f.seek(20 * MiB)
            f.write(os.urandom(2 * MiB))
        write(f"{ROOT}/usr/share/x/new", "new\n")
        shutil.rmtree(f"{ROOT}/usr/share/x/3")
        cls.kernel("3.0")
        for n in ("vmlinuz-1.0", "initrd.img-1.0"):
            os.unlink(f"{BOOT}/{n}")
        shutil.rmtree(f"{ROOT}/usr/lib/modules/1.0")
        write(f"{BOOT}/initrd.img-2.0", os.urandom(9 * MiB))      # made anew: same name
        cls.menu("3.0", "2.0")
        sh("sync")


# --- The spare -----------------------------------------------------------------------------

class Plugged:
    """A spare that is plugged in: the Disk, as Back up Flint sees it."""

    def __init__(self, path=SPARE):
        self.path = path

    def __enter__(self):
        self.loop = attach(self.path)
        fs.Paths.test_disks.add(self.loop)
        disk = fs.Disk(self.loop)
        if disk.layout:
            disk.wait_for_links()       # (as the desktop does: nobody is faster than udev)
        return disk

    def __exit__(self, *exc):
        fs.clean_up_leftovers()
        fs.Paths.test_disks.discard(self.loop)
        detach(self.loop)


def back_up(path=SPARE, plan=None, password=None):
    """As the window does it: look first, then the plan that comes out."""
    with Plugged(path) as disk:
        facts = fb.inspect(fs.Job(), disk, None)
        if plan and facts["plan"] != plan:
            raise RuntimeError(f"expected the plan {plan}, got {facts['plan']} ({facts['kind']})")
        if facts["password"] and password is None:
            password = PASSWORD
        return fb.Backup(fs.Job(), disk, facts["plan"], password).run()


def plain(found):
    """A system without what differs from stick to stick."""
    return {n: v for n, v in found.items()
            if not n.startswith(("var/lib/flint/", "var/cache/apt/archives/", "etc/fstab", "etc/default/"))}


def now_here():
    return plain(manifest(ROOT)), manifest(HOME)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def whole_here():
    """What the spare must start as one: the kernel the menu starts, its
    initramfs, the system and the files."""
    v = Main.default
    return (v, sha(content(f"{BOOT}/vmlinuz-{v}")), sha(content(f"{BOOT}/initrd.img-{v}")), *now_here())


def alone(path, password=PASSWORD):
    """Start the spare on its own, the main stick gone, as a PC would, on a copy
    of it: GRUB reads the menu and loads its first entry's kernel and initramfs,
    from /boot as GRUB sees it (without the journal); the initramfs unlocks the
    stick and runs flint-spare-switch with the copy the menu names; then @ and
    @home are mounted. Returns (kernel, its checksums, files of @, files of
    @home), "broken" if it can't start, or None if it has no system at all."""
    copy, where, mapping = f"{path}.alone", f"{run}/alone", tag + "-alone"
    out = f"{run}/grub-read"
    sh("cp", "--reflink=always", path, copy)
    os.makedirs(where, exist_ok=True)
    loop = attach(copy)
    try:
        def grub(name):
            """A file of /boot as GRUB reads it, or None."""
            with contextlib.suppress(FileNotFoundError):
                os.unlink(out)
            subprocess.run(["debugfs", "-c", "-R", f"dump -p {name} {out}", f"/dev/{loop}p3"], capture_output=True)
            return content(out) if os.path.isfile(out) else None
        menu = grub("/grub/grub.cfg")
        if not menu:
            return None
        entries = ("\n" + menu.decode()).split("\nmenuentry ")
        if len(entries) < 2:
            return "broken"
        entry = entries[1]              # (GRUB's default: the first entry)
        linux = re.search(r"^\s*linux\s+(\S+)(.*)$", entry, re.MULTILINE)
        initrd = re.search(r"^\s*initrd\s+(\S+)", entry, re.MULTILINE)
        if not linux or not initrd:
            return "broken"
        kernel, image = grub(linux.group(1)), grub(initrd.group(1))
        version = linux.group(1).rpartition("/vmlinuz-")[2]
        if not kernel or not image or initrd.group(1).rpartition("/initrd.img-")[2] != version:
            return "broken"
        write(f"{run}/pw3", password)
        if subprocess.run(["cryptsetup", "open", "--key-file", f"{run}/pw3", f"/dev/{loop}p4", mapping],
                          capture_output=True).returncode:
            return "broken"
        sh("mount", "-o", "subvolid=5,noatime", f"/dev/mapper/{mapping}", where)
        gen = re.search(r"\sflint\.gen=(\d+)", linux.group(2))
        if gen:
            done = subprocess.run(["/usr/lib/flint/flint-spare-switch", where, gen.group(1)], capture_output=True,
                                  text=True)
            if done.returncode:
                note(f"flint-spare-switch: {done.stderr.strip()}")
        if not os.path.isdir(where + "/@") or not os.path.isdir(where + "/@home"):
            return "broken"
        if not os.path.isfile(f"{where}/@/usr/lib/modules/{version}/modules.dep"):
            note(f"the spare starts kernel {version}, but its system has no modules for it")
        return version, sha(kernel), sha(image), plain(manifest(where + "/@")), manifest(where + "/@home")
    finally:
        subprocess.run(["umount", where], capture_output=True)
        subprocess.run(["cryptsetup", "close", mapping], capture_output=True)
        detach(loop)
        os.unlink(copy)


def look(path=SPARE, password=PASSWORD):
    """Open the spare as its own start-up would. Returns what's on it: (files of @,
    files of @home), or None if there is no system that opens."""
    where, boot, mapping = f"{run}/look", f"{run}/lookboot", tag + "-look"
    os.makedirs(where, exist_ok=True)
    os.makedirs(boot, exist_ok=True)
    write(f"{run}/pw2", password)
    loop = attach(path)
    try:
        if subprocess.run(["cryptsetup", "open", "--key-file", f"{run}/pw2", f"/dev/{loop}p4", mapping],
                          capture_output=True).returncode:
            return None
        sh("mount", "-o", "subvolid=5,noatime", f"/dev/mapper/{mapping}", where)   # reading is not using
        if not os.path.isdir(where + "/@"):
            return None
        sh("mount", f"/dev/{loop}p3", boot)
        mine = fb.ids_of(fs.Disk(loop), fl.luks_uuid(f"/dev/{loop}p4"), sh("findmnt", "-n", "-o", "UUID", where))
        main, menu = Main.ids(), boot + "/grub/grub.cfg"
        if set(mine.values()) & set(main.values()):
            note("the spare shares an ID with the main stick")
        for name in (where + "/@/etc/fstab", where + "/@/etc/default/grub.d/20-flint-root.cfg",
                     where + "/@/var/lib/flint/handover/state", menu):
            text = content(name).decode()
            if fb.has_ids(text, main) or not fb.has_ids(text, mine):
                note(f"{name} doesn't name the spare")
        if b"flint-undo" in content(menu):
            note("the spare's menu offers Undo")
        sh("/usr/lib/flint/check-grub-cfg", menu, env=dict(os.environ, FLINT_BOOT=boot))
        return plain(manifest(where + "/@")), manifest(where + "/@home")
    finally:
        for m in (boot, where):
            subprocess.run(["umount", m], capture_output=True)
        subprocess.run(["cryptsetup", "close", mapping], capture_output=True)
        detach(loop)


def settled(path=SPARE, password=PASSWORD):
    """After a finished run: nothing left over, and the keys are as they should be."""
    with Plugged(path) as disk:
        pair = fb.Pair.load(fb.locked_part(disk))
        with fs.Stick(disk, fs.Job(), "settled") as s:
            if not s.unlock(pair.key(), fb.PAIRING_SLOT):
                note("the pairing key doesn't open the spare")
                return
            s.mount_top()
            s.mount_boot()
            s.mount_esp()
            names = sorted(os.listdir(s.top))
            if names != [".flint-backup", "@", "@home", "@snapshots"]:
                note(f"left over on the spare: {names}")
            n = fb.live_copy(s.top)[0]
            # (On the spare also the files of the last few backups before this one.)
            before = fb.earlier(s.top)
            if len(before) > fb.KEEP_EARLIER or any(k >= n for k in before):
                note(f"copy {n} is in use, and these earlier states are kept: {before}")
            listed = fl.read_json(s.top + "/.flint-backup/made.json") or {}
            if sorted(map(int, listed)) != sorted([*before, n]):
                note(f"copy {n} is in use after {list(before)}, but made.json lists {sorted(map(int, listed))}")
            kept = [*(f"home-{k}" for k in before), "made.json"]
            for folder, more in ((s.top + "/.flint-backup", kept), (pair.snaps, [])):
                if sorted(os.listdir(folder)) != sorted([f"home-{n}", f"root-{n}", *more]):
                    note(f"copy {n} is in use, but {folder} has {sorted(os.listdir(folder))}")
            left = [p for p in os.listdir(s.boot) if "staging" in p or p.endswith(".flint-new")]
            if left:
                note(f"left over in /boot: {left}")
            menu = content(s.boot + "/grub/grub.cfg").decode()
            if fb.menu_copy(s.boot) != n or ".flint-staging-" in menu:
                note(f"the spare's finished menu doesn't name copy {n} with the files in /boot itself")
            if os.listdir(s.top + "/@snapshots"):
                note("the spare still has its own undo copies")
            ks, here, dev = fl.read_json(s.top + "/@/var/lib/flint/keyslots.json"), fl.read_keyslots(), disk.part(4)
            wanted = {ks["password"], fb.PAIRING_SLOT} | ({ks["recovery"]} if ks["recovery"] is not None else set())
            if set(fl.slots(fl.header(dev))) != wanted or ks["discard"] or ks["generation"] != here["generation"]:
                note(f"keyslots {fl.slots(fl.header(dev))}, but keyslots.json says {ks}")
            if not fl.opens(dev, ks["password"], password):
                note("the password doesn't open the spare")
            found = rescue.compare(s.boot, s.esp, disk, s.top + "/@/var/lib/flint/boot-files.sha256")
            if not found or found["changed"] or found["missing"]:
                note(f"the spare's own list of start-up files is wrong: {found}")
            for name in ("boots.log", "session-running", "backup-status.json"):
                if os.path.exists(f"{s.top}/@/var/lib/flint/{name}"):
                    note(f"the spare got the main stick's {name}")


# --- Cutting the power ------------------------------------------------------------------------

def with_cuts(work, name):
    """Run `work` once, and keep what both sticks hold at each point of it."""
    cuts = []

    def at(point):
        files = [f"{top}/{name}-{len(cuts)}-{which}.img" for which in ("main", "spare")]
        for source, target in zip((MAIN, SPARE), files):
            sh("cp", "--reflink=always", source, target)
        cuts.append((f'{name}, cut at "{point}"', *files))
    fb.Places.fault = at
    try:
        work()
    finally:
        fb.Places.fault = None
    print(f"{name}: {len(cuts)} cuts", flush=True)
    return cuts


def after_cut(cut, allowed):
    """`allowed`: what the spare may start as (whole_here()), or None (no system
    yet). First the spare alone; then, on the spare as it was at the cut, the
    next backup, from the main stick as it was at the cut."""
    where, main, spare = cut
    before = len(problems)
    Main.detach()
    try:
        found = alone(spare)
        if found is None:
            if None not in allowed:
                note(f"{where}: started alone, the spare has no start-up menu")
        elif found == "broken":
            note(f"{where}: started alone, the spare doesn't start")
        elif found not in allowed:
            which = [n for n, part in enumerate(("kernel", "kernel", "initramfs", "system", "files"))
                     if not any(s and s[n] == found[n] for s in allowed)]
            mixed = "a mix of the old and the new backup" if not which else "neither the old nor the new backup"
            note(f"{where}: started alone, the spare has {mixed} (kernel {found[0]})")
        Main.attach(main)
        back_up(spare, plan=None if None in allowed else "update")
        if look(spare) != now_here():
            note(f"{where}: after the next backup the spare isn't a copy of the main stick")
        settled(spare)
    except Exception as e:
        traceback.print_exc()
        note(f"{where}: {type(e).__name__}: {e}")
    finally:
        Main.detach()
        os.unlink(main)
        os.unlink(spare)
    print(f"{where}: {'ok' if len(problems) == before else 'WRONG'}", flush=True)


# --- The tests ----------------------------------------------------------------------------------

def set_up():
    for d in (ROOT, HOME, SNAPS, BOOT, f"{run}/work"):
        os.makedirs(d)
    paths = fl.Paths
    paths.params, paths.state_dir, paths.run_dir = f"{run}/params", f"{ROOT}/var/lib/flint", run
    paths.keyslots, paths.hooks = f"{paths.state_dir}/keyslots.json", f"{run}/hooks"
    paths.lock, paths.backup_lock = f"{run}/lock", f"{run}/backup.lock"
    write(paths.params, f'FLINT_PBKDF_ARGS="{CHEAP}"\nFLINT_RANDOM_KEY_PBKDF_ARGS="{CHEAP}"\n')
    pc.JOURNAL, pc.RECOVERY_FILE = f"{paths.state_dir}/password-change.json", f"{paths.state_dir}/recovery-key"
    fb.Places.root, fb.Places.home, fb.Places.boot = ROOT, HOME, BOOT
    fb.Places.store, fb.Places.state, fb.Places.run = f"{SNAPS}/flint-backup", paths.state_dir, run
    fs.Paths.work = f"{run}/work"
    # These sticks are far smaller than any real one: no minimum size, and no
    # letting go of snapshots because there's "only" 2 GB free.
    fb.space_needed = lambda: GiB
    global RELEASE
    RELEASE = fb.release_space
    fb.release_space = lambda job, keep="": None
    rescue.GiB = MiB
    Main.make()


def exchange():
    """BK-14: two subvolumes swap names, an odd number of times."""
    for n, name in enumerate(("a", "b")):
        sh("btrfs", "subvolume", "create", f"{SNAPS}/{name}")
        write(f"{SNAPS}/{name}/who", str(n))
    for _ in range(301):
        fs.exchange(fs.Job(), f"{SNAPS}/a", f"{SNAPS}/b")
    if content(f"{SNAPS}/a/who") != b"1" or content(f"{SNAPS}/b/who") != b"0":
        note("exchanging two subvolumes doesn't work")
    sh("btrfs", "subvolume", "delete", f"{SNAPS}/a", f"{SNAPS}/b")


def fake_stick():
    """BK-12: 2 GB that claim to be 4 (what is behind the end is the start again)."""
    path, name = f"{top}/fake.img", tag + "-fake"
    with open(path, "wb") as f:
        f.truncate(2 * GiB)
    loop = sh("losetup", "--show", "--find", path)
    half = 2 * GiB // 512

    class Whole:
        path, size = loop, 2 * GiB

        @staticmethod
        def same_disk():
            return True
    try:
        if fb.capacity_probe(fs.Job(), Whole) is not None:
            note("the size check doesn't like a good stick")
        sh("dmsetup", "create", name, input=f"0 {half} linear {loop} 0\n{half} {half} linear {loop} 0\n")
        Whole.path, Whole.size = f"/dev/mapper/{name}", 4 * GiB
        found = fb.capacity_probe(fs.Job(), Whole)
        if found != 2 * GiB:
            note(f"a 2 GB stick that says it's 4 GB: the size check says {found}")
    finally:
        subprocess.run(["dmsetup", "remove", "--retry", name], capture_output=True)
        sh("losetup", "--detach", loop)
        os.unlink(path)


def power_cuts():
    """BK-2 to BK-5: the first backup and an update, cut at every point."""
    first_state, first_whole = now_here(), whole_here()
    with open(SPARE, "wb") as f:
        f.truncate(3 * GiB)
    first = with_cuts(lambda: back_up(plan="format"), "first")
    settled()
    if look() != first_state:
        note("the first backup isn't a copy of the main stick")
    back_up(plan="update")          # nothing changed; and the spare doesn't count as used
    Main.change()
    second_state, second_whole, result = now_here(), whole_here(), {}
    update = with_cuts(lambda: result.update(back_up(plan="update")), "update")
    if result["bytes"] > 45 * MiB:      # (everything: more than 60)
        note(f"an update sent {result['bytes']} bytes: not only what changed")
    settled()
    if look() != second_state:
        note("the update isn't a copy of the main stick")
    if first_whole[0] != "2.0" or second_whole[0] != "3.0" or first_whole[2] == second_whole[2]:
        note("the test's two backups don't differ in their kernel")
    for cut in first:
        after_cut(cut, [None, first_whole])
    for cut in update:
        after_cut(cut, [first_whole, second_whole])
    Main.attach()


def used_on_its_own():
    """BK-6: a spare that was started since must not be overwritten unasked."""
    with Plugged() as disk:
        pair = fb.Pair.load(fb.locked_part(disk))
        for _ in range(2):
            if fb.inspect(fs.Job(), disk, None)["plan"] != "update":
                note("a spare nobody touched counts as used")
        with fs.Stick(disk, fs.Job(), "use") as s:
            s.unlock(pair.key(), fb.PAIRING_SLOT)
            s.mount_top()
            write(s.top + "/@/var/lib/flint/boots.log", "2026-12-10T18:20:00Z 2026-12-10T19:05:00Z\n")
            write(s.top + "/@/var/lib/flint/spare-proven", "proven=2026-12-10T18:22:00Z\n")
            write(s.top + "/@snapshots/updates/leftover", "x")
        facts = fb.inspect(fs.Job(), disk, None)
        if facts["plan"] != "replace" or facts.get("proven") != "2026-12-10T18:22:00Z" or len(facts["used"]) != 1:
            note(f"a used spare isn't recognised: {facts}")
        expect("changed", lambda: fb.Backup(fs.Job(), disk, "update", None).run(), "a used spare, without asking")
        if not facts["password"]:
            note("a used spare can be replaced without the password")
        expect("need-password", lambda: fb.Backup(fs.Job(), disk, "replace", None).run(),
               "replacing a used spare without the password")
    back_up(plan="replace")
    settled()
    if fb.Pair.all()[0]["proven"] != "2026-12-10T18:22:00Z":
        note("the first good start of the spare wasn't remembered")


def saved_during_copy():
    """Review finding 14: what a backup covers is what was saved when it began,
    not when it ended. A run that goes on past midnight; a file saved while it
    copies is not on the spare, and no record says it is."""
    began, later = "2026-12-11T23:59:30Z", "2026-12-12T00:20:00Z"
    clock, real_now, saved = [began], fb.now_text, f"{HOME}/ann/Documents/saved during the copy.txt"

    def during(name):
        if name == "snapshotted" and clock[0] == began:
            clock[0] = later
            write(saved, "saved while the backup was copying\n")
    fb.now_text, fb.Places.fault = lambda: clock[0], during
    try:
        result = back_up()
    finally:
        fb.now_text, fb.Places.fault = real_now, None
    try:
        if result.get("covers") != began:
            note(f"the backup says it covers {result.get('covers')}, but it began at {began}")
        status = fl.read_json(fb.state_file("backup-status.json")) or {}
        pair = fb.Pair.all()[0]
        if status.get("last_success") != began or pair.last_ok != began:
            note(f"recorded as the last backup: {status.get('last_success')}, {pair.last_ok}; it began at {began}")
        with Plugged() as disk, fs.Stick(disk, fs.Job(), "covers", readonly=True) as s:
            s.unlock(pair.key(), fb.PAIRING_SLOT)
            s.mount_top()
            made = (fl.read_json(s.top + "/@/var/lib/flint/backup/origin.json") or {}).get("made")
            if made != began:
                note(f"the spare says it was made {made}, but its copy began at {began}")
            if os.path.exists(s.top + "/@home/ann/Documents/" + os.path.basename(saved)):
                note("a file saved after the snapshot is on the spare")
    finally:
        os.unlink(saved)


def erased_and_failed():
    """Audit G1: the spare is erased for a new copy, and that stops. From before the
    first block is written, nothing says any more that there is a backup; and the
    next backup works."""
    status = lambda: fl.read_json(fb.state_file("backup-status.json")) or {}
    if not status().get("last_success") or not status().get("spares"):
        note(f"before the test there should be a backup: {status()}")
    seen = []

    def stop(point):
        if point == "old-copy-gone":
            with open(SPARE, "rb") as f:
                f.seek(GiB)                 # (the size check's first mark goes here)
                seen.append((status(), hashlib.sha256(f.read(4096)).hexdigest()))
        if point == "probed":
            raise fs.Problem("failed", "stopped by the check")
    with open(SPARE, "rb") as f:
        f.seek(GiB)
        before = hashlib.sha256(f.read(4096)).hexdigest()
    fb.Places.fault = stop
    try:
        with Plugged() as disk:
            expect("failed", lambda: fb.Backup(fs.Job(), disk, "format", PASSWORD).run(), "the backup that stops")
    finally:
        fb.Places.fault = None
    if not seen or seen[0][0].get("last_success") or seen[0][0].get("spares"):
        note(f"while the spare is being erased, Flint still counts its backup: {seen}")
    elif seen[0][1] != before:
        note("the spare was written to before its backup was noted as gone")
    now = status()
    if now.get("last_success") or now.get("spares") or not now.get("last_failure"):
        note(f"after the spare was erased and the backup failed, Flint says: {now}")
    back_up(plan="format")
    settled()
    if look() != now_here() or not status().get("last_success") or status().get("last_failure"):
        note(f"the backup after that: {status()}")


def what_is_on_it():
    """Audit G8: a stick with something Flint can't read is never called empty; one
    that was never written to is."""
    path = f"{top}/other.img"

    def look_at(fill):
        with open(path, "wb") as f:
            f.truncate(256 * MiB)
        fill()
        with Plugged(path) as disk:
            facts = fb.inspect(fs.Job(), disk, None)
        return facts["kind"], [what for _, what, _ in facts["contents"]]

    def locked():                   # as VeraCrypt leaves it: random from the first byte
        with open(path, "r+b") as f:
            f.write(os.urandom(64 * MiB))

    def table():                    # the same, in a partition
        sh("sgdisk", "--clear", "--new=1:1MiB:0", path)
        with open(path, "r+b") as f:
            f.seek(MiB)
            f.write(os.urandom(64 * MiB))

    def late():                     # nothing at the start
        with open(path, "r+b") as f:
            f.seek(100 * MiB)
            f.write(os.urandom(64 * MiB))
    for name, fill, want in (("never used", lambda: None, ("empty", [])),
                             ("an empty table", lambda: sh("sgdisk", "--clear", "--new=1:1MiB:0", path), ("empty", [])),
                             ("locked as a whole", locked, ("files", [fb.UNKNOWN])),
                             ("a locked partition", table, ("files", [fb.UNKNOWN])),
                             ("data further on", late, ("files", [fb.UNKNOWN])),
                             ("FAT", lambda: sh("mkfs.vfat", "-F", "32", "-n", "PHOTOS", path), ("files", ["FAT"]))):
        found = look_at(fill)
        if found != want:
            note(f"a stick, {name}: Flint says {found}, not {want}")
    os.unlink(path)


def earlier_states():
    """Audit G7: a file deleted by mistake, and the spare updated before anyone
    noticed: it can still be fetched from the spare. Only the last few states are
    kept, and they make room for a new backup."""
    lost = f"{HOME}/ann/Documents/deleted by mistake.txt"
    write(lost, "the only copy\n")
    made = [back_up(plan="update")["covers"]]
    os.unlink(lost)
    time.sleep(1.1)
    made.append(back_up(plan="update")["covers"])
    settled()
    if look() != now_here():
        note("with earlier states kept, the spare isn't a copy of the main stick any more")
    with Plugged() as disk:
        facts = fb.inspect(fs.Job(), disk, None)
        if facts["plan"] != "update" or made[0] not in facts.get("earlier", []):
            note(f"the spare should still have the files from {made[0]}: {facts}")
        files = rescue.OpenFiles(fs.Job(), disk, None)
        try:
            if os.path.exists(f"{files.where}/ann/Documents/{os.path.basename(lost)}"):
                note("the latest backup still has the deleted file")
            old = next((e["folder"] for e in files.earlier() if e["made"] == made[0]), "")
            if not old or content(f"{old}/Documents/{os.path.basename(lost)}") != b"the only copy\n":
                note(f"the deleted file can't be fetched from the backup before: {files.earlier()}")
            else:
                try:
                    write(f"{old}/Documents/x", "x")
                    note("an earlier state can be written to")
                except OSError:
                    pass
            places = [where for _, where in files.before]
        finally:
            files.close()
        if any(os.path.exists(p) for p in places):
            note("closing the files left folders of earlier states behind")
    for n in range(3):
        time.sleep(1.1)
        back_up(plan="update")
    settled()
    # No room: the earlier states go first, and only then is the spare too full.
    write(f"{HOME}/ann/big2.bin", os.urandom(30 * MiB))
    real, asked = os.statvfs, []

    def tight(path):
        st = real(path)
        if not str(path).endswith("/top") and "spare" not in str(path):
            return st
        with Looking(str(path)) as left:
            asked.append(left)
        return types.SimpleNamespace(f_bavail=(4 - len(asked[-1])) * GiB // 2, f_bfree=st.f_bfree, f_frsize=1,
                                     f_blocks=64 * GiB)

    class Looking:
        def __init__(self, at):
            self.at = at

        def __enter__(self):
            return list(fb.earlier(self.at))

        def __exit__(self, *exc):
            pass
    fb.os.statvfs = tight
    try:
        back_up(plan="update")
    finally:
        fb.os.statvfs = real
    if not asked or len(asked[0]) != 3 or min(map(len, asked)) >= len(asked[0]):
        note(f"for lack of room the earlier states should go one by one: {asked}")
    os.unlink(f"{HOME}/ann/big2.bin")
    back_up(plan="update")
    back_up(plan="update")
    settled()
    # The spare itself is in use and gets full: it lets go of them too, oldest first.
    with Plugged() as disk, fs.Stick(disk, fs.Job(), "use") as s:
        s.unlock(fb.Pair.load(fb.locked_part(disk)).key(), fb.PAIRING_SLOT)
        s.mount_top()
        had, live = sorted(fb.earlier(s.top)), fb.live_copy(s.top)
        keep = fb.origin, fb.own_top, fb.os.statvfs
        fb.origin, fb.own_top = lambda: {"self": "x"}, lambda: contextlib.nullcontext(s.top)
        fb.os.statvfs = lambda path: types.SimpleNamespace(
            f_bavail=fb.NEARLY_FULL if len(fb.earlier(s.top)) < len(had) - left else GiB, f_frsize=1)
        try:
            for left in (-1, 0):                    # room enough; then until one is gone
                fb.release_earlier(fs.Job())
                if sorted(fb.earlier(s.top)) != had[left + 1:]:
                    note(f"a spare in use, {left}: {had} became {sorted(fb.earlier(s.top))}")
        finally:
            fb.origin, fb.own_top, fb.os.statvfs = keep
        if len(had) < 2 or fb.live_copy(s.top) != live or not os.path.isdir(f"{s.top}/.flint-backup/home-{live[0]}"):
            note(f"a spare in use that gets full: {had}, {live}")
    settled()


def unreadable_files():
    """Audit G4: files on the main stick that can't be read any more don't stop a
    backup. Everything else is copied, they are named, and where the spare has an
    older version of one, it keeps that."""
    names = ("ann/Documents/broken now.bin", "ann/Documents/broken later.bin")
    marks = {n: os.urandom(4096) for n in (*names, "usr/share/x/broken system file")}

    def make(name, below):
        write(f"{below}/{name}", marks[name] + os.urandom(3 * MiB))

    def break_it(name):
        sh("sync")
        sh("btrfs", "filesystem", "sync", ROOT)
        with open(f"/dev/mapper/{Main.mapping}", "r+b") as f:
            start, found = 0, 0
            while piece := f.read(16 * MiB):
                at = piece.find(marks[name])
                if at >= 0:
                    f.seek(start + at)
                    f.write(os.urandom(64 << 10))
                    found += 1
                    f.seek(start + len(piece))
                start += len(piece)
            os.fsync(f.fileno())
        write("/proc/sys/vm/drop_caches", "3")
        if not found:
            raise RuntimeError(f"the check couldn't find {name} on the main stick")
    make(names[1], HOME)
    back_up(plan="update")                      # the spare has this one while it's fine
    was = manifest(HOME)[names[1]]
    make(names[0], HOME)
    make("usr/share/x/broken system file", ROOT)
    os.link(f"{HOME}/{names[0]}", f"{HOME}/ann/second name.bin")
    with open(f"{HOME}/{names[1]}", "ab") as f:
        f.write(b"changed since the last backup")
    for n in marks:
        break_it(n)
    for plan in ("update", "update", "format"):
        result = back_up(plan="update") if plan == "update" else None
        if plan == "format":
            with Plugged() as disk:
                result = fb.Backup(fs.Job(), disk, "format", PASSWORD).run()
        bad = result["unreadable"]
        older = [names[1]] if plan == "update" else []
        gone = sorted([names[0], "ann/second name.bin", "/usr/share/x/broken system file"] + (
            [] if older else [names[1]]))
        if sorted(bad["gone"]) != gone or bad["older"] != older:
            note(f"files that can't be read, {plan}: {bad}; expected {gone} and {older}")
        found = look()
        left = {n: v for n, v in manifest_readable(HOME).items()}
        want = dict(left, **({names[1]: was} if older else {}))
        if not found or found[1] != want:
            note(f"files that can't be read, {plan}: the rest of Home isn't on the spare: "
                 f"{set(found[1].items()) ^ set(want.items()) if found else None}")
        settled()
    for n in (*names, "ann/second name.bin"):
        os.unlink(f"{HOME}/{n}")
    os.unlink(f"{ROOT}/usr/share/x/broken system file")
    if any(back_up(plan="update")["unreadable"].values()):
        note("a file that is gone still counts as unreadable")
    settled()


def manifest_readable(folder):
    found = {}
    for at, _, files in os.walk(folder):
        for n in files:
            path = os.path.join(at, n)
            try:
                st = os.lstat(path)
                what = os.readlink(path) if os.path.islink(path) else hashlib.sha256(content(path)).hexdigest()
            except OSError:
                continue
            found[os.path.relpath(path, folder)] = (what, st.st_mode, st.st_uid)
    return found


def nearly_full():
    """Audit G2: with a main stick that is more than nine tenths full, even nearly
    out of space, updating the only spare still sends only what changed."""
    write(f"{HOME}/ann/Documents/one more.txt", "one more\n")
    room = types.SimpleNamespace(f_bavail=GiB, f_bfree=GiB, f_frsize=1, f_blocks=64 * GiB)
    real, stat = fb.release_space, os.statvfs
    fb.release_space = RELEASE
    fb.os.statvfs = lambda path: room if str(path) == fb.Places.store else stat(path)
    try:
        result = back_up(plan="update")
        if result["bytes"] > 20 * MiB:
            note(f"a nearly full main stick: an update sent {result['bytes']} bytes, not only what changed")
    finally:
        fb.release_space, fb.os.statvfs = real, stat
    settled()


def nested_in_home():
    """Review finding 15: a folder in Home that is a subvolume of its own can't be
    in the copy; each backup names it as left out (the window then doesn't say
    "everything"). Once it's an ordinary folder again, nothing is left out."""
    nested = f"{HOME}/ann/Projects"
    sh("btrfs", "subvolume", "create", nested)
    sh("btrfs", "subvolume", "create", nested + "/inner")
    try:
        write(f"{nested}/plan.txt", "kept in a subvolume\n")
        for which in ("a backup", "the next backup"):
            result = back_up()
            if result.get("left_out") != ["ann/Projects"]:
                note(f"{which}, with a subvolume in Home: left out {result.get('left_out')}, not ann/Projects")
    finally:
        sh("btrfs", "subvolume", "delete", nested + "/inner")
        sh("btrfs", "subvolume", "delete", nested)
    result = back_up()
    if result.get("left_out"):
        note(f"nothing should be left out any more, but: {result.get('left_out')}")


def expect(code, work, what):
    """`work` must be refused, for this reason."""
    try:
        work()
        note(f"{what}: not refused")
    except fs.Problem as e:
        if e.code != code:
            note(f"{what}: {e.code} ({e}), not {code}")


def passwords():
    """BK-21: the password changed since; and a recovery key."""
    dev, ks = fl.Paths.device, fl.read_keyslots()
    key = pc.make_recovery_text().encode()
    fl.add_slot(dev, 5, key, PASSWORD, 0)
    fl.write_file(pc.RECOVERY_FILE, key, 0o600)
    ks["recovery"] = 5
    fl.write_keyslots(ks)
    back_up(plan="update")
    settled()
    fl.add_slot(dev, 1, OTHER, PASSWORD, 0)
    fl.kill_slot(dev, 0, 1, OTHER)
    ks.update(password=1, generation=ks["generation"] + 1)
    fl.write_keyslots(ks)
    fb.keys_changed()
    if not (fl.read_json(fb.state_file("backup-status.json")) or {}).get("old_password"):
        note("nothing says that the spare has the old password")
    with Plugged() as disk:
        expect("need-password", lambda: fb.Backup(fs.Job(), disk, "update", None).run(), "a changed password")
    expect("wrong-password", lambda: back_up(password=PASSWORD), "the old password")
    back_up(plan="update", password=OTHER)
    settled(password=OTHER)
    if look() is not None:
        note("the spare still opens with the old password")
    with Plugged() as disk:
        if fl.which_slot(disk.part(4), key, list(fb.RECOVERY_SLOTS)) is None:
            note("the recovery key doesn't open the spare")


def main_password(new, old):
    """Change the main stick's password, as the Password app does in the end."""
    dev, ks = fl.Paths.device, fl.read_keyslots()
    slot = fl.free_slot(fl.header(dev))
    fl.add_slot(dev, slot, new, old, ks["password"])
    fl.kill_slot(dev, ks["password"], slot, new)
    ks.update(password=slot, generation=ks["generation"] + 1)
    fl.write_keyslots(ks)
    write(f"{run}/pw", new)             # (how the checks open the main stick)
    fb.keys_changed()


def spare_recovery_key():
    """Review finding 7: a recovery key made on the spare itself (in the lowest free
    keyslot, as the Password app does) still opens it when the backup that
    replaces the spare is cancelled, or cut off, after the keys were prepared."""
    key = pc.make_recovery_text().encode()
    with Plugged() as disk:
        pair, dev = fb.Pair.load(fb.locked_part(disk)), disk.part(4)
        with fs.Stick(disk, fs.Job(), "own-key") as s:
            s.unlock(pair.key(), fb.PAIRING_SLOT)
            s.mount_top()
            path = s.top + "/@/var/lib/flint/keyslots.json"
            ks = fl.read_json(path)
            slot = fl.free_slot(fl.header(dev))
            fl.add_slot(dev, slot, key, pair.key(), fb.PAIRING_SLOT)
            ks["recovery"] = slot
            fl.write_json(path, ks)
            write(s.top + "/@/var/lib/flint/boots.log", "2026-12-11T09:00:00Z\n")     # used on its own
        print(f"the spare's own recovery key is in keyslot {slot}; keyslots {fl.slots(fl.header(dev))}", flush=True)
    main_password(NEWER, OTHER)
    cut = f"{top}/keys-cut.img"

    def stop(point):
        if point == "keys":
            sh("cp", "--reflink=always", SPARE, cut)
            raise fs.Cancelled()
    fb.Places.fault = stop
    try:
        back_up(plan="replace", password=NEWER)
        note("the backup wasn't stopped")
    except fs.Cancelled:
        pass
    finally:
        fb.Places.fault = None
    for path, what in ((SPARE, "cancelled"), (cut, "cut off")):
        with Plugged(path) as disk:
            dev = disk.part(4)
            if fl.which_slot(dev, key, fl.slots(fl.header(dev))) is None:
                note(f"a backup {what} after preparing the keys took the spare's own recovery key")
            if fl.which_slot(dev, OTHER, fl.slots(fl.header(dev))) is None:
                note(f"a backup {what} after preparing the keys took the spare's password")
    os.unlink(cut)
    main_password(OTHER, NEWER)
    back_up(plan="replace", password=OTHER)
    settled(password=OTHER)


def lock_repair():
    """BK-24: both copies of the encryption header destroyed."""
    with Plugged() as disk:
        with open(disk.part(4), "r+b") as f:
            f.write(os.urandom(MiB))
            os.fsync(f.fileno())
    with Plugged() as disk:
        if fb.locked_part(disk) or not rescue.find_header(disk):
            note("a damaged lock isn't recognised")
        expect("wrong-password", lambda: rescue.repair_lock(fs.Job(), disk, PASSWORD), "repair with a wrong password")
        if fb.locked_part(disk):
            note("a wrong password changed the lock")
        rescue.repair_lock(fs.Job(), disk, OTHER)
    if look(password=OTHER) is None:
        note("the spare doesn't open after its lock was repaired")


def change_spare_password(disk, new):
    """As the Password app on the spare would do it: a new keyslot, the old one
    gone, its own records updated. Our copy of its lock stays as it was."""
    pair = fb.Pair.load(fb.locked_part(disk))
    dev = disk.part(4)
    with fs.Stick(disk, fs.Job(), "change") as s:
        s.unlock(pair.key(), fb.PAIRING_SLOT)
        s.mount_top()
        path = s.top + "/@/var/lib/flint/keyslots.json"
        ks = fl.read_json(path)
        slot = fl.free_slot(fl.header(dev))
        fl.add_slot(dev, slot, new, pair.key(), fb.PAIRING_SLOT)
        fl.kill_slot(dev, ks["password"], fb.PAIRING_SLOT, pair.key())
        ks.update(password=slot, generation=ks["generation"] + 1)
        fl.write_json(path, ks)
    return ks


def spare_records(disk, password):
    """(its keyslots.json, what's wrong with it, password-change journal there?)"""
    with fs.Stick(disk, fs.Job(), "records", readonly=True) as s:
        if not s.unlock(password):
            return None, "the password doesn't open it", False
        s.mount_top("ro,nodev,nosuid,noexec")
        ks = fl.read_json(s.top + "/@/var/lib/flint/keyslots.json")
        dev = disk.part(4)
        wrong = fl.keyslots_match(ks, dev, fl.header(dev)) if ks else "no keyslots.json"
        if ks and not wrong and not fl.opens(dev, ks["password"], password):
            wrong = "its password slot isn't the one the password opens"
        return ks, wrong, os.path.exists(s.top + "/@/var/lib/flint/password-change.json")


def older_lock():
    """Review finding 3: the password was changed on the other stick after our copy
    of its lock was made. Repair must never quietly go back to the older one, and
    when asked to, its records must fit the lock that was put back."""
    me = pwd.getpwnam(os.environ.get("FLINT_USER", "flint"))
    with Plugged() as disk:
        before = change_spare_password(disk, NEWER)
        header = content(disk.part(4), 16 * MiB)
        # As from a stick that has no pairing key for it (the main stick, checked
        # from its spare): only the password.
        load, fb.Pair.load = fb.Pair.load, lambda ident: None
        try:
            # A healthy lock: the old password is no reason to repair anything.
            found = rescue.check(fs.Job(), disk, OTHER)
            if found["result"] != "older" or "changed" not in found["found"][0]:
                note(f"a later password change looks like this to the check: {found}")
            expect("older-password", lambda: rescue.repair_lock(fs.Job(), disk, OTHER), "repair with an older password")
            # Its files can still be copied with the old password, read-only.
            result = rescue.copy_files(fs.Job(), disk, OTHER, me.pw_uid)
            if not result["copied"]:
                note(f"nothing was copied with the old password: {result}")
            shutil.rmtree(os.path.dirname(result["folder"]))
        finally:
            fb.Pair.load = load
        if content(disk.part(4), 16 * MiB) != header:
            note("looking with the old password changed the lock")
        # Going back, because the person chose it.
        result = rescue.repair_lock(fs.Job(), disk, OTHER, older=True)
        if not result.get("older") or not result.get("made"):
            note(f"going back to the older password isn't said: {result}")
        ks, wrong, journal = spare_records(disk, OTHER)
        if wrong or journal or ks["generation"] <= before["generation"]:
            note(f"after going back, its records don't fit its lock: {wrong}, {ks}, journal {journal}")
        # A damaged lock after a password change: the same choice, not a quiet repair.
        before = change_spare_password(disk, NEWER)
        with open(disk.part(4), "r+b") as f:
            f.write(os.urandom(MiB))
            os.fsync(f.fileno())
    with Plugged() as disk:
        expect("older-password", lambda: rescue.repair_lock(fs.Job(), disk, OTHER), "repair of a damaged lock with an "
               "older password")
        if fb.locked_part(disk):
            note("refusing to go back still changed the lock")
        rescue.repair_lock(fs.Job(), disk, OTHER, older=True)
        ks, wrong, journal = spare_records(disk, OTHER)
        if wrong or ks["generation"] <= before["generation"]:
            note(f"after repairing a damaged lock with an older password, its records don't fit: {wrong}, {ks}")


def damage_file(disk, known):
    """Overwrite the place on the spare where these 4096 bytes are."""
    with fs.Stick(disk, fs.Job(), "harm") as s:
        s.unlock(fb.Pair.load(fb.locked_part(disk)).key(), fb.PAIRING_SLOT)
        with open(s.mapper, "r+b") as f:
            start = 0
            while piece := f.read(16 * MiB):
                found = piece.find(known)
                if found >= 0:
                    f.seek(start + found)
                    f.write(os.urandom(64 << 10))
                    os.fsync(f.fileno())
                    return True
                start += len(piece)
    return False


def bad_blocks():
    """BK-27 and BK-19: a file on the spare that can't be read any more."""
    me = pwd.getpwnam(os.environ.get("FLINT_USER", "flint"))
    with Plugged() as disk:
        if not damage_file(disk, content(f"{HOME}/ann/big.bin", 4096, 30 * MiB)):
            note("the test couldn't find its own file on the spare")
            return
        result = rescue.copy_files(fs.Job(), disk, None, me.pw_uid)
        folder = result["folder"]
        try:
            copied, right = manifest(folder), manifest(f"{HOME}/ann")
            if result["skipped"] != 1 or "big.bin" in copied:
                note(f"the damaged file wasn't left out: {result}")
            for name, (what, _, _) in right.items():
                if name != "big.bin" and copied.get(name, ("",))[0] != what:
                    note(f"{name} wasn't rescued")
            if any(uid != me.pw_uid or (not os.path.islink(os.path.join(folder, n)) and mode & 0o6000)
                   for n, (_, mode, uid) in copied.items()):
                note("rescued files belong to the wrong person, or kept special rights")
            if not result["report"] or os.path.dirname(result["report"]) != os.path.dirname(folder) \
                    or "big.bin" not in content(result["report"]).decode():
                note(f"the list of unreadable files isn't next to the folder: {result}")
            # Review finding 4: each rescue gets its own folder; the first one's
            # files, edited meanwhile, are never replaced.
            write(f"{folder}/Documents/2.txt", "edited after rescuing\n")
            again = rescue.copy_files(fs.Job(), disk, None, me.pw_uid)
            if again["folder"] == folder or again["copied"] != result["copied"]:
                note(f"a second rescue didn't get a folder of its own: {again}")
            if content(f"{folder}/Documents/2.txt") != b"edited after rescuing\n":
                note("a second rescue changed the first one's files")
            # An interrupted rescue goes on in its own folder, keeps what the
            # person changed there, and copies only the rest.
            real, count = rescue.Rescue.copy_file, [0]

            def cut(self, *args):
                count[0] += 1
                if count[0] > 5:
                    raise fs.Cancelled()
                real(self, *args)
            rescue.Rescue.copy_file = cut
            try:
                rescue.copy_files(fs.Job(), disk, None, me.pw_uid)
                note("the interrupted rescue wasn't interrupted")
            except fs.Cancelled:
                pass
            finally:
                rescue.Rescue.copy_file = real
            third = os.path.join(os.path.dirname(folder), os.path.basename(folder) + " (3)")
            touched = sorted(n for n, _ in manifest(third).items())[0]
            write(f"{third}/{touched}", "changed by its owner\n")
            last = rescue.copy_files(fs.Job(), disk, None, me.pw_uid)
            if last["folder"] != third or last["copied"] >= result["copied"] or last["beside"] != 1:
                note(f"an interrupted rescue didn't go on where it stopped: {last}")
            if content(f"{third}/{touched}") != b"changed by its owner\n":
                note("going on with a rescue replaced a file its owner had changed")
        finally:
            shutil.rmtree(os.path.dirname(folder))
    expect("spare-errors", lambda: back_up(password=OTHER), "a spare with a damaged block")
    if not (fl.read_json(fb.state_file("backup-status.json")) or {}).get("last_failure"):
        note("the failure isn't in backup-status.json")


def read_only_stick():
    """Review finding 10: a write-protected stick can be checked, opened, and its
    files copied; whatever would write to it is refused."""
    me = pwd.getpwnam(os.environ.get("FLINT_USER", "flint"))
    subprocess.run(["btrfs", "device", "scan", "--forget"], capture_output=True)
    loop = os.path.basename(sh("losetup", "--show", "--find", "--partscan", "--read-only", SPARE))
    sh("udevadm", "settle", "--timeout=30")
    fs.Paths.test_disks.add(loop)
    folder = ""
    try:
        if fs.read_text(f"/sys/block/{loop}/ro") != "1":
            raise RuntimeError("the loop device isn't write-protected")
        why = {d.name: why for d, why in fs.candidates()}.get(loop, ("not shown",))
        if not why or why[0] != "read-only":
            note(f"a write-protected stick is listed as {why}, not as write-protected")
        seq = fs.Disk(loop).seq
        expect("read-only", lambda: fs.by_seq(seq), "choosing a write-protected stick to write to")
        disk = fs.by_seq(seq, write=False)
        expect("not-allowed", lambda: disk.check(), "writing to a write-protected stick")
        expect("not-allowed", lambda: fs.Stick(disk, fs.Job(), "write").unlock(b"x"),
               "opening a write-protected stick to write")
        answer = rescue.check(fs.Job(), disk, None)
        if answer["result"] not in ("ok", "repair"):
            note(f"checking a write-protected stick: {answer}")
        result = rescue.copy_files(fs.Job(), disk, None, me.pw_uid)
        folder = result["folder"]
        if not result["copied"] or not os.path.isfile(f"{folder}/Documents/2.txt"):
            note(f"copying files from a write-protected stick: {result}")
        files = rescue.OpenFiles(fs.Job(), disk, None)
        try:
            if not os.path.isdir(f"{files.where}/ann/Documents"):
                note("a write-protected stick's files couldn't be opened")
        finally:
            files.close()
    finally:
        fs.clean_up_leftovers()
        fs.Paths.test_disks.discard(loop)
        detach(loop)
        if folder:
            shutil.rmtree(os.path.dirname(folder), ignore_errors=True)


class Checker(fs.Job):
    """A job whose file system checker can't do its work (e2fsck status 8)."""
    def run(self, args, *a, **kw):
        if args[0] in ("e2fsck", "fsck.fat"):
            return 8, "", ""
        return super().run(args, *a, **kw)


def boot_part_doubt():
    """Review finding 8: the start-up part is made anew only when it is certainly
    beyond repair, and only once a kernel for the system there is sure to be put
    back (what can still be read of its kernels is kept first)."""
    real, calls = fl.run, []

    def blkid(answers):
        def flaky(args, *a, **kw):
            if args[0] == "blkid":
                calls.append(args)
                answer = answers[min(len(calls), len(answers)) - 1]
                if answer == "fail":
                    raise fl.LuksError("blkid -p: took too long")
                if answer == "unclear":
                    return subprocess.CompletedProcess(args, 8, "", "")
            return real(args, *a, **kw)
        calls.clear()
        fl.run = flaky

    keep, system = f"{run}/kept", f"{run}/system"
    sleep, rescue.time.sleep = rescue.time.sleep, lambda s: None
    try:
        with Plugged() as disk:
            uuid = lambda: sh("blkid", "-p", "-s", "UUID", "-o", "value", disk.part(3))
            before = uuid()
            blkid(["fail", "unclear", "real"])
            if not rescue.probe(fs.Job(), disk, 3, "ext4"):
                note("a failed and an unclear look at the start-up part count as 'beyond repair'")
            blkid(["unclear"])
            expect("unsure", lambda: rescue.repair_filesystems(fs.Job(), disk, rescue.installed(system), keep),
                   "repair when blkid never gives a clear answer")
            fl.run = real
            expect("unsure", lambda: rescue.repair_filesystems(Checker(), disk, rescue.installed(system), keep),
                   "repair when the file system checker can't do its work")
            if uuid() != before:
                note("the start-up part was made anew on a doubt")
            # What's on the spare's start-up part now: kernels, and their checksums.
            os.makedirs(f"{run}/look", exist_ok=True)
            sh("mount", "-o", "ro", disk.part(3), f"{run}/look")
            try:
                there = {os.path.basename(p)[8:]: fb.digest(p) for p in glob.glob(f"{run}/look/vmlinuz-*")}
            finally:
                sh("umount", f"{run}/look")
            if len(there) < 2:
                raise RuntimeError(f"the spare should have two kernels, it has {sorted(there)}")
            good, bad = sorted(there)[:2]
            # A system whose only kernel is on neither stick: nothing is changed.
            shutil.rmtree(system, ignore_errors=True)
            os.makedirs(f"{system}/usr/lib/modules/9.9/kernel")
            real_probe = rescue.probe
            rescue.probe = lambda job, d, number, kind: number != 3     # "certainly beyond repair"
            try:
                expect("no-kernel", lambda: rescue.repair_filesystems(fs.Job(), disk, rescue.installed(system), keep),
                       "making the start-up part anew though no kernel for its system can be put back")
            finally:
                rescue.probe = real_probe
            if uuid() != before:
                note("the start-up part was made anew though no kernel could be put back")
            # A kernel that is still readable and right is kept; one that is wrong isn't.
            for v in (good, bad):
                os.makedirs(f"{system}/usr/lib/modules/{v}/kernel")
            write(f"{system}/{rescue.LIST}", f"{there[good]}  boot/vmlinuz-{good}\n{'0' * 64}  boot/vmlinuz-{bad}\n")
            shutil.rmtree(keep, ignore_errors=True)
            back = rescue.kernels_to_restore(fs.Job(), disk, rescue.installed(system), keep)
            if back != [good] or sorted(os.listdir(keep)) != [f"vmlinuz-{good}"]:
                note(f"kept kernels: {sorted(os.listdir(keep))}, can be put back: {back}; expected only {good}")
            elif fb.digest(f"{keep}/vmlinuz-{good}") != there[good]:
                note("the kept kernel isn't the one that was on the stick")
        # ... and put back into the system after the part was made anew.
        os.makedirs(f"{system}/boot")
        lost = rescue.restore_kernels(fs.Job(), system, f"{system}/boot", keep)
        if not os.path.isfile(f"{system}/boot/vmlinuz-{good}") or fb.digest(f"{system}/boot/vmlinuz-{good}") != there[good]:
            note("the kept kernel wasn't put back")
        if sorted(lost) != sorted([bad, "9.9"]):
            note(f"lost after putting back: {lost}, expected {sorted([bad, '9.9'])}")
    finally:
        fl.run = real
        rescue.time.sleep = sleep
        shutil.rmtree(keep, ignore_errors=True)
        shutil.rmtree(system, ignore_errors=True)


def repair_last_look():
    """Review finding 9: after a repair that had to take a kernel out, only that
    kernel's own files may be missing; anything else still fails the repair."""
    words = "Some of the files it starts with are missing."
    cases = (
        ("only the retired kernel's files", [("missing", words, ["boot/vmlinuz-1.0", "boot/initrd.img-1.0"])], False),
        ("a retired kernel and a missing EFI file",
         [("missing", words, ["boot/vmlinuz-1.0", "esp/EFI/BOOT/BOOTX64.EFI"])], True),
        ("a retired kernel and the remaining one damaged",
         [("missing", words, ["boot/vmlinuz-1.0"]), ("changed", "damaged", ["boot/vmlinuz-2.0"])], True),
        ("a retired kernel and the remaining one's image missing",
         [("missing", words, ["boot/initrd.img-2.0"])], True),
        ("a retired kernel and a damaged menu", [("menu", "damaged", ["boot/grub/grub.cfg"])], True),
        ("a retired kernel and an unreadable part", [("part2", "can't be read", [])], True),
    )
    for name, left, wrong in cases:
        if bool(rescue.still_wrong(left, ["1.0"])) != wrong:
            note(f"after a repair, {name}: counted as {'repaired' if wrong else 'still wrong'}")
    if not rescue.still_wrong([("missing", words, ["boot/vmlinuz-1.0"])], []):
        note("after a repair that took nothing out, a missing kernel counts as repaired")


def put_away():
    fb.Places.fault = None
    fs.clean_up_leftovers()
    for name in ("alone", "lookboot", "look", "boot", "snaps", "home", "root"):
        subprocess.run(["umount", f"{run}/{name}"], capture_output=True)
    for path in glob.glob(f"/dev/mapper/{tag}-*"):
        subprocess.run(["dmsetup", "remove", "--retry", os.path.basename(path)], capture_output=True)
    loops = subprocess.run(["losetup", "--json", "--list"], capture_output=True, text=True).stdout
    for entry in json.loads(loops or '{"loopdevices": []}')["loopdevices"]:
        if (entry["back-file"] or "").startswith(top + "/"):
            subprocess.run(["losetup", "--detach", entry["name"]], capture_output=True)
    shutil.rmtree(top, ignore_errors=True)
    if not any(os.path.ismount(f"{run}/{n}") for n in ("root", "home", "snaps", "boot", "look", "lookboot")):
        shutil.rmtree(run, ignore_errors=True)


began = time.monotonic()
ONLY = sys.argv[1:]             # names of steps (a quick look: the first backup is made without cuts then)
try:
    set_up()
    if ONLY:
        with open(SPARE, "wb") as f:
            f.truncate(3 * GiB)
        back_up(plan="format")
    for step in (exchange, fake_stick, power_cuts, used_on_its_own, saved_during_copy, nested_in_home,
                 what_is_on_it, earlier_states, unreadable_files,
                 nearly_full, erased_and_failed, passwords, lock_repair, spare_recovery_key, bad_blocks, read_only_stick, older_lock, boot_part_doubt,
                 repair_last_look):
        if ONLY and step.__name__ not in ONLY:
            continue
        print(f"--- {step.__name__} ({time.monotonic() - began:.0f} s)", flush=True)
        try:
            step()
        except Exception as e:
            traceback.print_exc()
            note(f"{step.__name__}: {type(e).__name__}: {e}")
            if step is power_cuts:
                break               # the others need its spare
finally:
    put_away()

if problems:
    print(f"{len(problems)} problem(s), the first: {problems[0]}"[:300])
    sys.exit(1)
print("power cut at every point of a backup: the spare always has the old or the new copy, and the next backup works")
