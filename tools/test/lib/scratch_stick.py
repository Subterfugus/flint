"""A small make-believe Flint stick for the checks of first setup (12 and 13).
Runs inside the VM, as root.

It's a file in memory, connected as a disk (loop device) with the same four
partitions as a real stick. The setup engine (/usr/lib/flint/setup_steps.py) is
pointed at it, and stand-ins replace the few programs that only make sense on
the real stick. Nothing here touches the stick the VM runs from.

"Power cut" means: the program stops right before its N-th outside action (a
command that changes something, a file written), and whatever came after never
happened. Then the disk is taken away and connected again, as a restart does."""
import os
import re
import shutil
import subprocess
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, "/usr/lib/flint")
import flint_luks as fl  # noqa: E402
import setup_state  # noqa: E402
import setup_steps as steps  # noqa: E402

TOP = "/run/flint-scratch"
NAME = "flint-scratch"
MAPPER = "/dev/mapper/" + NAME
MiB, GiB = 1 << 20, 1 << 30
FACTORY = b"a public key for the scratch stick\n"
LUKS_OLD = "11111111-2222-4333-8444-555555555555"
BOOT_OLD = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
# Cheap, but of the same kind as the real one: setup checks the kind.
CHEAP = "--pbkdf argon2id --pbkdf-memory 32768 --pbkdf-parallel 1 --pbkdf-force-iterations 4"
RANDOM_KEY = "--pbkdf pbkdf2 --pbkdf-force-iterations 1000"

real_run, real_write, real_remove, real_rename = fl.run, fl.write_file, fl.remove_file, fl.rename_file
real_reencrypt = steps.reencrypt


class PowerCut(BaseException):
    """Not an Exception, so no "except" in the code under test can catch it."""


class Cut:
    at = None           # stop before this action (None: never)
    count = 0
    last = ""           # the newest action (or the one that never happened)


def act(what):
    Cut.count += 1
    Cut.last = what
    if Cut.at is not None and Cut.count >= Cut.at:
        raise PowerCut(what)


def sh(*args, ok=(0,)):
    return real_run([str(a) for a in args], timeout=600, ok=ok).stdout


def open_scratch():
    """An empty folder in memory for everything here."""
    close_scratch()
    os.makedirs(TOP, mode=0o700, exist_ok=True)
    sh("mount", "-t", "tmpfs", "-o", "size=1800M,mode=0700", "flint-scratch", TOP)


def close_scratch():
    for name in ("root", "boot", "work", "esp"):
        subprocess.run(["umount", f"{TOP}/{name}"], capture_output=True, check=False)
    subprocess.run(["cryptsetup", "close", NAME], capture_output=True, check=False)
    for loop in sh("losetup", "-n", "-O", "NAME,BACK-FILE").splitlines():
        device, _, file = loop.strip().partition(" ")
        if file.strip().startswith(TOP):
            subprocess.run(["losetup", "-d", device], capture_output=True, check=False)
    subprocess.run(["umount", TOP], capture_output=True, check=False)


class Stick:
    """The disk is TOP/disk, the files setup keeps in / are in TOP/etc."""
    loop = ""
    disk, etc = TOP + "/disk", TOP + "/etc"
    state_file = etc + "/state"

    # --- Making, saving, switching on and off ---------------------------------------------

    def make(self, system_mib, size, tail=None, file_system=True):
        """A fresh stick of `size` bytes whose partition 4 has `system_mib` MiB.
        `tail(offset, length)`: called to fill what lies behind the image."""
        for path in (self.disk, self.etc):
            if os.path.isdir(path):
                shutil.rmtree(path)
            elif os.path.exists(path):
                os.unlink(path)
        os.makedirs(self.etc)
        for name in ("root", "boot", "work", "esp"):
            os.makedirs(f"{TOP}/{name}", exist_ok=True)
        image = (1 + 1 + 40 + 64 + system_mib + 1) * MiB
        sh("truncate", "-s", image, self.disk)
        sh("sgdisk", "--clear", "--align-end", "--new=1:0:+1M", "--typecode=1:EF02",
           "--new=2:0:+40M", "--typecode=2:EF00", "--new=3:0:+64M", "--typecode=3:8300",
           "--new=4:0:0", "--typecode=4:8309", "--change-name=4:Flint", self.disk)
        # Written to a bigger stick, as the image is.
        sh("truncate", "-s", size, self.disk)
        if tail:
            tail(image, size - image)
        self.plug_in()
        sh("mkfs.vfat", "-n", "FLINT-EFI", self.part(2))
        sh("mkfs.ext4", "-q", "-F", "-U", BOOT_OLD, self.part(3))
        real_run(["cryptsetup", "luksFormat", "--batch-mode", "--type", "luks2", "--uuid", LUKS_OLD,
                  *RANDOM_KEY.split(), "--sector-size", "4096", "--key-file", fl.Secret(FACTORY), self.part(4)])
        for path, text in (("factory.key", FACTORY), ("params", f'FLINT_PBKDF_ARGS="{CHEAP}"\n'
                                                      f'FLINT_RANDOM_KEY_PBKDF_ARGS="{RANDOM_KEY}"\n'),
                           ("state", "phase=locale-set\nfactory_slot=0\ninterruptions=0\n"),
                           ("root.cfg", f'GRUB_CMDLINE_LINUX="rd.luks.uuid={LUKS_OLD} '
                                        f'rd.luks.options={LUKS_OLD}=discard,tries=0"\n'),
                           ("fstab", "# a comment about /boot\n"
                            "UUID=0  /  btrfs  subvol=@  0 0\n"
                            "PARTUUID=0  /boot  ext4  noatime,nofail  0 2\n"
                            "PARTUUID=0  /boot/efi  vfat  noauto,nofail  0 2\n")):
            real_write(f"{self.etc}/{path}", text)
        self.point_engine_here()
        steps.mount_own_boot()
        os.makedirs(TOP + "/boot/grub")
        sh("grub-editenv", steps.GRUB_ENV, "create")
        self.write_menu()
        self.write_stub(f"search.fs_uuid {BOOT_OLD} root\n")
        steps.unmount_boot()
        if file_system:
            self.unlock(FACTORY, mount=False)
            sh("mkfs.btrfs", "-q", "-f", MAPPER)
            sh("mount", MAPPER, TOP + "/root")
            with open(TOP + "/root/file", "wb") as f:
                f.write(os.urandom(8 * MiB))
            shutil.copyfile(TOP + "/root/file", self.etc + "/file")
        self.power_off()

    def save(self, name):
        for what in (self.disk, self.etc):
            shutil.rmtree(f"{what}.{name}", ignore_errors=True)
            sh("cp", "-a", "--sparse=always", "-T", what, f"{what}.{name}")

    def load(self, name):
        self.power_off()
        shutil.rmtree(self.etc)
        os.unlink(self.disk)
        for what in (self.disk, self.etc):
            sh("cp", "-a", "--sparse=always", "-T", f"{what}.{name}", what)

    def plug_in(self):
        self.loop = sh("losetup", "--find", "--show", "--partscan", self.disk).strip()
        fl.Paths.device = self.part(4)
        # After taking the disk away and connecting it again, the files in /dev of
        # the time before may still be there and go a moment later: let udev finish.
        for _ in range(100):
            sh("udevadm", "settle", "--timeout=30", ok=(0, 1))
            if all(steps.device_number(self.part(n))
                   and os.path.exists(self.part(n))
                   and f"{os.major(os.stat(self.part(n)).st_rdev)}:{os.minor(os.stat(self.part(n)).st_rdev)}"
                   == steps.device_number(self.part(n)) for n in (1, 2, 3, 4)):
                return
            time.sleep(0.1)
        raise fl.LuksError("the scratch disk's partitions don't appear")

    def part(self, number):
        return f"{self.loop}p{number}"

    def unlock(self, key, mount=True):
        """What the start does: finish a re-encryption that was cut at its very
        end, then open the stick."""
        sh(steps.LIB + "/luks-finish", "finish", self.part(4), ok=(0, 1))
        real_run(["cryptsetup", "open", "--allow-discards", "--key-file", fl.Secret(key), self.part(4), NAME],
                 timeout=600)
        if mount:
            sh("mount", MAPPER, TOP + "/root")

    def power_off(self):
        Cut.at = None
        if not self.loop:
            return
        for name in ("root", "boot", "work", "esp"):
            steps.unmount(f"{TOP}/{name}")
        if os.path.exists(MAPPER):
            sh("cryptsetup", "close", NAME)
        sh("losetup", "-d", self.loop)
        for _ in range(100):
            if self.disk not in sh("losetup", "-n", "-O", "BACK-FILE", "-l"):
                break
            time.sleep(0.1)
        sh("udevadm", "settle", "--timeout=30", ok=(0, 1))
        self.loop = ""

    # --- What the start-up needs ---------------------------------------------------------------

    def write_menu(self):
        """What update-grub makes of /etc/default/grub.d and the IDs it finds."""
        with open(steps.ROOT_CFG, encoding="utf-8") as f:
            options = f.read().split('"')[1]
        search = f"\tsearch --no-floppy --fs-uuid --set=root {steps.file_system_id(self.part(3))}\n"
        real_write(steps.GRUB_CFG,
                   search.lstrip() + "menuentry 'Flint' --class gnu-linux "
                   "$menuentry_id_option 'gnulinux-simple-0-0' {\n" + search +
                   f"\tlinux /vmlinuz root=UUID=0 {options}\n}}\n", 0o600)

    def write_stub(self, searches):
        sh("mount", self.part(2), TOP + "/esp")
        os.makedirs(TOP + "/esp/EFI/BOOT", exist_ok=True)
        real_write(TOP + "/esp/EFI/BOOT/grub.cfg",
                   searches + "set prefix=($root)'/grub'\nconfigfile $prefix/grub.cfg\n")
        steps.unmount(TOP + "/esp")

    def start_fails(self):
        """Would GRUB find everything, at the second start if not at the first?
        Returns "" or what it can't find."""
        boot, luks = steps.file_system_id(self.part(3)), fl.luks_uuid(self.part(4))
        sh("mount", "-o", "ro", self.part(2), TOP + "/esp")
        with open(TOP + "/esp/EFI/BOOT/grub.cfg", encoding="utf-8") as f:
            stub = f.read()
        steps.unmount(TOP + "/esp")
        if boot not in re.findall(r"^search\.fs_uuid (\S+) root$", stub, re.MULTILINE):
            return "GRUB's first file doesn't find /boot"
        sh("mount", "-o", "ro", self.part(3), TOP + "/esp")
        with open(TOP + "/esp/grub/grub.cfg", encoding="utf-8") as f:
            head, _, entry = f.read().partition("\nmenuentry ")
        steps.unmount(TOP + "/esp")
        if boot not in re.findall(r"^\s*search .*--set=root (\S+)$", entry, re.MULTILINE):
            return "the menu doesn't find /boot"
        tries = re.findall(r"set flint_id=([0-9a-f-]+)", head) or [""]      # one start after the other
        if not any(f"rd.luks.uuid={luks} " in e and f"rd.luks.options={luks}=" in e
                   for e in (entry.replace("${flint_id}", i) for i in tries)):
            return "the menu waits for another encrypted partition"
        return ""

    # --- The engine, pointed here ------------------------------------------------------------------

    def state(self):
        return setup_state.State(self.state_file)

    def point_engine_here(self):
        paths = fl.Paths
        paths.params, paths.lock = self.etc + "/params", TOP + "/lock"
        paths.state_dir = paths.run_dir = self.etc
        paths.keyslots, paths.hooks = self.etc + "/keyslots.json", TOP + "/no-hooks"
        steps.FACTORY_KEY, steps.ROOT_CFG = self.etc + "/factory.key", self.etc + "/root.cfg"
        steps.FSTAB, steps.TAIL_FILE = self.etc + "/fstab", self.etc + "/tail-state"
        steps.GRUB_CFG, steps.GRUB_ENV = TOP + "/boot/grub/grub.cfg", TOP + "/boot/grub/grubenv"
        steps.WORK, steps.BOOT_LOCK = TOP + "/work", TOP + "/boot.lock"
        steps.own = lambda part=None: self.part(part) if part else self.loop
        steps.mapping = lambda: (NAME, MAPPER)
        steps.mount_own_boot = lambda: steps.mounted_number(TOP + "/boot") or sh(
            "mount", "-o", "noatime", self.part(3), TOP + "/boot")
        steps.unmount_boot = lambda: steps.unmount(TOP + "/boot")
        steps.tool, steps.update_grub = self.tool, self.update_grub
        steps.reencrypt = self.reencrypt
        fl.run, fl.write_file, fl.remove_file, fl.rename_file = run, write_file, remove_file, rename_file
        fl.log = steps.log = lambda text: None

    def update_grub(self):
        act("update-grub")
        self.write_menu()

    def tool(self, args, timeout=0):
        name = os.path.basename(args[0])
        act(name)
        if name == "install-bootloader":
            self.write_stub(f"search.fs_uuid {steps.file_system_id(self.part(3))} root\n")

    @staticmethod
    def reencrypt(*args):
        act("reencrypt")
        real_reencrypt(*args)


CHANGES = {"luksAddKey", "luksKillSlot", "config", "--uuid", "resize", "--move-second-header", "--align-end",
           "--update", "-U", "set", "unset"}


def run(args, **kw):
    args = list(args)
    if args[0] == "btrfs" and args[-1] == "/":
        args[-1] = TOP + "/root"            # the engine means the running system
    if args[:1] == ["lsblk"] and "TRAN" in args:
        return subprocess.CompletedProcess(args, 0, "usb\n", "")
    if CHANGES & {a for a in args if isinstance(a, str)}:
        act(" ".join(str(a) for a in args[:3]))
    return real_run(args, **kw)


def write_file(path, *args, **kw):
    act(f"write {os.path.basename(path)}")
    real_write(path, *args, **kw)


def remove_file(path):
    if os.path.exists(path):
        act(f"remove {os.path.basename(path)}")
    real_remove(path)


def rename_file(old, new):
    act(f"rename {os.path.basename(new)}")
    real_rename(old, new)


def no_progress(_stage, _fraction=-1.0, _eta=-1):
    """In place of the bar on the screen."""
