"""Flint first setup, the work itself (docs/design/first-boot-handover.md §4).

flint-setupd (the D-Bus service), handover-finish (the first desktop start) and
stick-grow use these functions. What every function here keeps to:

  * It can be repeated at any time. It looks at what is on the stick and does
    what is missing, so a power cut anywhere costs at most doing it again.
  * The public key is only removed after the password has opened the stick, and
    every other keyslot only while one that opens stays (flint_luks).
  * The stick is found from the running system (own-disk), never by an ID: two
    fresh Flint sticks have the same IDs.
  * Nothing personal is written before the phase is "grown": until
    "reencrypted", everything on the stick is readable with a public key.
    The one exception is carry(): the accessibility switches that are on and
    the country, which the screens need again after a restart, like the
    language and keyboard. Never a name or a password; removed at the end.

Steps call begin("...") first. It writes one line to the journal, and the
checks (tools/test/checks) cut the power there.
"""
import contextlib
import glob
import grp
import json
import os
import pwd
import re
import shutil
import signal
import subprocess
import time
import uuid

import flint_luks as fl
import setup_state
from flint_luks import log

LIB = "/usr/lib/flint"
GiB = 1 << 30
FACTORY_KEY = "/etc/flint/factory.key"
FACTORY_KEY_CONF = "/etc/dracut.conf.d/90-flint-factory-key.conf"
ROOT_CFG = "/etc/default/grub.d/20-flint-root.cfg"
FSTAB = "/etc/fstab"
GRUB_CFG = "/boot/grub/grub.cfg"
GRUB_ENV = "/boot/grub/grubenv"
BOOT_LOCK = "/run/flint/locks/boot"
WORK = "/run/flint/setup-mnt"            # own partitions are mounted here privately
USER_FILE = "/var/lib/flint/user"
TAIL_FILE = "/var/lib/flint/tail-state"  # as in the state file, but readable for everyone
FIRST_LOGIN = "/var/lib/flint/first-login"
STARTUP_LOOK = "/etc/flint/startup-look"
AUTOLOGIN = "/etc/sddm.conf.d/20-flint-autologin.conf"
SETUP_DROPINS = ("/etc/systemd/journald.conf.d/60-flint-setup.conf",
                 "/etc/systemd/coredump.conf.d/60-flint-setup.conf")
KEYBOARD = "/etc/default/keyboard"
X11_KEYBOARD = "/etc/X11/xorg.conf.d/00-keyboard.conf"
KIOSK_ENV = "/run/flint-setup.env"
ANY = range(256)                         # run(..., ok=ANY): whatever the exit status


class StepError(Exception):
    """A step failed. `code` is a message ID of org.flint.Setup1."""

    def __init__(self, code, why=""):
        super().__init__(f"{code}: {why}" if why else code)
        self.code = code


class Damaged(Exception):
    """Files on the stick can't be repaired: write Flint to the stick again."""


def begin(step):
    log(f"setup: {step}")


@contextlib.contextmanager
def failing_as(code):
    """Any ordinary failure inside becomes StepError(code)."""
    try:
        yield
    except (StepError, Damaged):
        raise
    except (fl.LuksError, fl.Busy, OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        raise StepError(code, f"{type(e).__name__}: {e}") from e


def tool(args, timeout=1800):
    """Run one of Flint's boot programs. A start-up menu that can't be made
    counts as a failure (FLINT_STRICT)."""
    done = subprocess.run(args, env={**fl.clean_env(), "FLINT_STRICT": "1"}, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, errors="replace", timeout=timeout, check=False)
    name = os.path.basename(args[0])
    for line in (done.stdout + done.stderr).strip().splitlines()[-12:]:
        log(f"  {name}: {line}")
    if done.returncode != 0:
        raise fl.LuksError(f"{name} failed (status {done.returncode})")


def own(part=None):
    """The kernel's name (/dev/sdb, /dev/sdb3) of Flint's own disk or partition."""
    args = [LIB + "/own-disk", "--ignore-boot"]
    if part is not None:
        args += ["--part", str(part)]
    link = fl.run(args, timeout=60).stdout.strip()
    device = os.path.realpath(link)
    if not device.startswith("/dev/") or not os.path.exists(device):
        raise fl.LuksError(f"{link} leads nowhere")
    return device


def sysfs(path, default=""):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return default


# --- /boot: always our own -----------------------------------------------------------------

def mounted_number(where):
    """MAJ:MIN of what is mounted there, or ""."""
    done = fl.run(["findmnt", "-n", "-o", "MAJ:MIN", "--mountpoint", where], timeout=60, ok=(0, 1))
    lines = done.stdout.split()
    return lines[-1] if lines else ""


def device_number(device):
    return sysfs(f"/sys/class/block/{os.path.basename(device)}/dev")


def unmount(where):
    """Unmount, waiting a little for whoever is still using it."""
    for wait in (0, 0.5, 1, 2, 4, 8):
        time.sleep(wait)
        if not mounted_number(where):
            return
        fl.run(["umount", where], timeout=120, ok=ANY)
    if mounted_number(where):
        raise fl.LuksError(f"{where} stays in use")


def unmount_boot():
    """Let go of /boot and /boot/efi, whichever stick they came from."""
    fl.run(["systemctl", "stop", "boot-efi.automount", "boot-efi.mount", "boot.mount"],
           timeout=120, ok=ANY)
    unmount("/boot/efi")
    unmount("/boot")


def mount_own_boot():
    """/boot = partition 3 of the stick this system runs from.

    With two sticks made from the same image, the IDs in /etc/fstab are the
    same too, and systemd may have mounted the other stick's."""
    device = own(3)
    here = mounted_number("/boot")
    if here and here == device_number(device):
        return
    if here:
        log("setup: /boot was another stick's; mounting our own")
        unmount_boot()
    args = ["mount", "-t", "ext4", "-o", "noatime", device, "/boot"]
    done = fl.run(args, timeout=120, ok=ANY)
    if done.returncode != 0:
        # Damaged by a power cut? The same repair as at an ordinary start.
        log(f"setup: /boot doesn't open ({done.stderr.strip()}); repairing it")
        fl.run(["e2fsck", "-fy", device], timeout=900, ok=(0, 1))
        fl.run(args, timeout=120)
    if mounted_number("/boot") != device_number(device):
        raise fl.LuksError("/boot is not our own")


@contextlib.contextmanager
def private_mount(device, fstype, options):
    """Mount one of our own partitions where nothing else looks."""
    os.makedirs(WORK, mode=0o700, exist_ok=True)
    unmount(WORK)
    args = ["mount", "-t", fstype, "-o", options, device, WORK]
    if fl.run(args, timeout=120, ok=ANY).returncode != 0:
        repair = ["fsck.fat", "-a"] if fstype == "vfat" else ["e2fsck", "-fy"]
        fl.run([*repair, device], timeout=900, ok=(0, 1))
        fl.run(args, timeout=120)
    try:
        yield WORK
        fl.run(["sync", "-f", WORK], timeout=600)
    finally:
        unmount(WORK)


@contextlib.contextmanager
def boot_lock():
    """The lock flint-boot's programs take too. Don't start them while holding it."""
    fd = fl.open_lock(BOOT_LOCK)
    try:
        fl.take_flock(fd, 900)
        yield
    finally:
        os.close(fd)


def update_grub():
    tool(["/usr/sbin/update-grub"])


def read_menu():
    with open(GRUB_CFG, encoding="utf-8") as f:
        return f.read()


def grub_env(*args):
    with boot_lock():
        fl.run(["grub-editenv", GRUB_ENV, *args], timeout=60)
        fl.run(["sync", "-f", "/boot/grub"], timeout=600)


def start_worked():
    """GRUB counts starts that didn't work, and after two it tries basic graphics
    (flint-boot, /etc/grub.d/01_flint_tries). The setup screens are up, so this
    one worked. (On the desktop, flint-boot-ok does this.)"""
    try:
        if mounted_number("/boot") == device_number(own(3)) and "flint_tries=" in fl.run(
                ["grub-editenv", GRUB_ENV, "list"], timeout=60).stdout:
            grub_env("unset", "flint_tries", "flint_id_try")
    except (fl.LuksError, fl.Busy, OSError) as e:
        log(f"setup: {e}")


# --- What kind of stick and port ---------------------------------------------------------------

def usb_info():
    """(Mbit/s of the stick's connection or 0, does the stick know USB 3?)"""
    folder = os.path.realpath(f"/sys/class/block/{os.path.basename(own())}")
    while len(folder) > len("/sys/devices"):
        if os.path.exists(folder + "/speed") and os.path.exists(folder + "/idVendor"):
            # A USB 3 device says "2.10" (not "2.00") when it has to speak USB 2.
            version = re.match(r"(\d+)\.(\d+)", sysfs(folder + "/version"))
            usb3 = version is not None and (int(version[1]), int(version[2])) >= (2, 10)
            try:
                return int(float(sysfs(folder + "/speed", "0"))), usb3
            except ValueError:
                return 0, usb3
        folder = os.path.dirname(folder)
    return 0, False


def disk_size():
    return int(sysfs(f"/sys/class/block/{os.path.basename(own())}/size", "0")) * 512


# --- A1, A2: language and keyboard -----------------------------------------------------------------

def known_locales():
    """Every locale Debian can make whose character set is UTF-8."""
    names = set()
    with open("/usr/share/i18n/SUPPORTED", encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if len(parts) == 2 and parts[1] == "UTF-8":
                names.add(parts[0])
    return names


def have_locale(name):
    # In a program of its own: setlocale() would change this one.
    return subprocess.run(["perl", "-MPOSIX", "-e", "exit 1 unless setlocale(LC_ALL, $ARGV[0])", name],
                          env={**fl.clean_env(), "PERL_BADLANG": "0"}, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=60, check=False).returncode == 0


def make_locales(names):
    """Build these locales (plus English, which is always there)."""
    known = known_locales()
    wanted = list(dict.fromkeys(["en_US.UTF-8", *names]))
    for name in wanted:
        if name not in known:
            raise ValueError(f"unknown locale {name}")
    fl.write_file("/etc/locale.gen",
                  "# Written by Flint's setup. Settings > Region & Language adds more.\n"
                  + "".join(f"{n} UTF-8\n" for n in wanted))
    if all(have_locale(n) for n in wanted):
        return
    fl.run(["locale-gen", "--keep-existing"], timeout=600)
    if not all(have_locale(n) for n in wanted):
        # What was there may have been damaged by a power cut: from scratch.
        fl.run(["locale-gen"], timeout=900)
    missing = [n for n in wanted if not have_locale(n)]
    if missing:
        raise fl.LuksError(f"locale-gen didn't make {missing[0]}")


def translation(locale):
    """The name that translations have for this locale's language: "de", "pt_BR"."""
    base, _, modifier = locale.partition("@")
    base = base.split(".")[0]
    language = base.split("_")[0]
    names = [base, language]
    if modifier:
        names = [f"{base}@{modifier}", f"{language}@{modifier}", *names]
    for name in names:
        if glob.glob(f"/usr/share/locale/{glob.escape(name)}/LC_MESSAGES/*plasma*.mo"):
            return name
    return language


def language_list(locale):
    """For LANGUAGE=: the language, then English."""
    name = translation(locale)
    return "en_US" if name in ("en", "en_US") else f"{name}:en_US"


def set_locale(state, locale):
    with failing_as("locale"):
        begin(f"language {locale}")
        make_locales([locale])
        fl.write_file("/etc/default/locale", f"LANG={locale}\nLANGUAGE={language_list(locale)}\n")
        state.set(phase="locale-set", locale=locale)
        write_kiosk_env(state)


def split_keyboard(layouts, variants):
    """[(layout, variant), ...] or ValueError."""
    ls = layouts.split(",")
    vs = variants.split(",") if variants else [""] * len(ls)
    if len(ls) != len(vs) or len(ls) > 4 or len(set(zip(ls, vs))) != len(ls):
        raise ValueError("layouts and variants don't match")
    return list(zip(ls, vs))


def boot_keyboard_of(pairs):
    """The first that can type a to z (the start-up prompt has only one), or
    None. ValueError if one of them doesn't exist."""
    import password_rules as rules
    latin = []
    for layout, variant in pairs:
        try:
            if not rules.valid_name(layout, variant):
                raise ValueError(f"not a keyboard name: {layout}:{variant}")
            rules.allowed_chars(layout, variant)            # fails if there's no such keyboard
            if rules.types_a_to_z(layout, variant):
                latin.append((layout, variant))
        except rules.UnknownKeyboard as e:
            raise ValueError(f"unknown keyboard {layout}:{variant}") from e
    return latin[0] if latin else None


def set_keyboard(state, pairs):
    """Returns True if it changed."""
    with failing_as("keyboard"):
        layouts = ",".join(p[0] for p in pairs)
        variants = ",".join(p[1] for p in pairs)
        boot = boot_keyboard_of(pairs)
        if boot is None:
            raise ValueError("no layout can type a to z")
        begin(f"keyboard {layouts}:{variants}")
        fl.write_file(KEYBOARD, "# Written by Flint's setup: the keyboard outside the desktop.\n"
                      f'XKBMODEL="pc105"\nXKBLAYOUT="{layouts}"\nXKBVARIANT="{variants}"\n'
                      'XKBOPTIONS=""\nBACKSPACE="guess"\n')
        # For the sign-in screen, as systemd's localectl would write it.
        os.makedirs(os.path.dirname(X11_KEYBOARD), mode=0o755, exist_ok=True)
        fl.write_file(X11_KEYBOARD, "# Written by Flint's setup.\n"
                      'Section "InputClass"\n        Identifier "system-keyboard"\n'
                      '        MatchIsKeyboard "on"\n'
                      f'        Option "XkbLayout" "{layouts}"\n        Option "XkbModel" "pc105"\n'
                      f'        Option "XkbVariant" "{variants}"\nEndSection\n')
        changed = (state.get("kbd_layout") or "us", state.get("kbd_variant")) != (layouts, variants)
        state.set(phase="locale-set", kbd_layout=layouts, kbd_variant=variants,
                  kbd_boot=f"{boot[0]}:{boot[1]}")
        write_kiosk_env(state)
        return changed


def write_kiosk_env(state):
    """What flint-setup-ui.service starts with (in memory)."""
    locale = state.get("locale") or "en_US.UTF-8"
    fl.write_file(KIOSK_ENV, f"LANG={locale}\nLANGUAGE={language_list(locale)}\n"
                  "XKB_DEFAULT_MODEL=pc105\n"
                  f"XKB_DEFAULT_LAYOUT={state.get('kbd_layout') or 'us'}\n"
                  f"XKB_DEFAULT_VARIANT={state.get('kbd_variant')}\n")


# --- A3: the password, the stick's own IDs, the start-up files -----------------------------------------

def prepare_check(state, password, progress):
    """Everything before the restart that checks the password."""
    state.set(phase="preparing")
    progress("keys")
    with failing_as("keys"):
        add_password(state, password)
    progress("start-files")
    with failing_as("start-files"):
        mount_own_boot()
        change_ids(state)
        fl.write_keyslots(fl.new_keyslots(fl.luks_uuid(own(4)), state.number("user_slot", 1)))
        begin("the start-up keyboard")
        layout, _, variant = (state.get("kbd_boot") or "us:").partition(":")
        tool([LIB + "/boot-keyboard", "set", layout, variant])
        begin("the start-up files")
        kmap = f"etc/flint/kmaps/{layout}{'-' + variant if variant else ''}.kmap"
        tool([LIB + "/rebuild-initramfs", "--want", kmap, "--want", "etc/flint/factory.key",
              "--want", "usr/lib/flint/luks-finish"], timeout=3600)
    arm_check(state)


def arm_check(state):
    """The next start, and only that one, asks for the password."""
    back = "proof-failed" if state.phase == "proof-failed" else "preparing"
    with failing_as("start-entry"):
        mount_own_boot()
        begin("prepare the check start")
        state.set(phase="proof-pending")        # /etc/grub.d/05_flint goes by this
        try:
            tool([LIB + "/boot-once", "flint-proof"])
        except (fl.LuksError, OSError, subprocess.SubprocessError):
            state.set(phase=back)
            raise


def factory_key():
    with open(FACTORY_KEY, "rb") as f:
        return f.read()


def add_password(state, password):
    """Exactly two keyslots afterwards: the factory key's and the password's."""
    factory = factory_key()
    factory_slot = state.number("factory_slot")
    with fl.luks_lock():
        dev = own(4)
        present = fl.slots(fl.header(dev))
        if factory_slot not in present or not fl.opens(dev, factory_slot, factory):
            raise fl.LuksError("the factory key doesn't open the stick")
        for slot in present:
            if slot != factory_slot:
                begin(f"remove the password of an earlier try (keyslot {slot})")
                fl.kill_slot(dev, slot, factory_slot, factory)
        slot = 1 if factory_slot != 1 else 0
        begin(f"add the password (keyslot {slot})")
        fl.add_slot(dev, slot, password, factory, factory_slot)
    state.set(user_slot=slot)


def file_system_id(device):
    """Read from the partition itself: udev's idea of it can be outdated."""
    return fl.run(["blkid", "-p", "-s", "UUID", "-o", "value", device], timeout=60).stdout.strip()


def change_ids(state):
    """Give this stick its own IDs, so that two sticks made from one image can't
    be mixed up at start-up (HO §4.2 step 3a, W0.3 item 7).

    The IDs are chosen and written down first. Then, in an order in which every
    cut leaves a stick that starts:
      1. GRUB's first file (EFI partition) looks for /boot under both IDs
      2. so does every entry of the menu. GRUB can't see the encrypted
         partition's ID, so until step 4 the menu tries the old one at one
         start and the new one at the next (either_id)
      3. /boot gets its new ID
      4. the encrypted partition gets its new ID, and at once the menu is
         swapped for one that was made ready next to it. After a cut between
         these two writes the first start waits in vain, restarts the PC by
         itself after some minutes, and the second one works.
      5. the settings the menu is made from
      6. GRUB's own files with only the new ID, and the menu made again
    """
    if state.get("ids_done") == "yes":
        return
    p2, p3, p4 = own(2), own(3), own(4)
    if not state.get("luks_uuid_new"):
        state.set(luks_uuid_old=fl.luks_uuid(p4), boot_uuid_old=file_system_id(p3),
                  luks_uuid_new=uuid.uuid4(), boot_uuid_new=uuid.uuid4())
    luks_old, luks_new = state.get("luks_uuid_old"), state.get("luks_uuid_new")
    boot_old, boot_new = state.get("boot_uuid_old"), state.get("boot_uuid_new")
    for value in (luks_old, luks_new, boot_old, boot_new):
        uuid.UUID(value)                        # ValueError if it isn't one

    if fl.luks_uuid(p4) != luks_new:
        with boot_lock():
            unmount_boot()
            if file_system_id(p3) != boot_new:
                begin("own IDs 1: the EFI partition")
                with private_mount(p2, "vfat", "rw,noatime,umask=0077,flush") as esp:
                    # Two plain lines: a search that finds nothing changes
                    # nothing. The new ID comes last, so it wins over another
                    # fresh stick that still has the old one.
                    fl.write_file(esp + "/EFI/BOOT/grub.cfg",
                                  f"search.fs_uuid {boot_old} root\n"
                                  f"search.fs_uuid {boot_new} root\n"
                                  "set prefix=($root)'/grub'\n"
                                  "configfile $prefix/grub.cfg\n")
            with private_mount(p3, "ext4", "noatime") as boot:
                cfg = boot + "/grub/grub.cfg"
                with open(cfg, encoding="utf-8") as f:
                    menu = search_both(one_id(f.read(), luks_old), boot_old, boot_new)
                begin("own IDs 2: the menu")
                fl.write_file(cfg, either_id(menu, luks_old, luks_new), 0o600)
                fl.write_file(cfg + ".flint-ids",
                              menu.replace(boot_old, boot_new).replace(luks_old, luks_new), 0o600)
            if file_system_id(p3) != boot_new:
                begin("own IDs 3: /boot")
                fl.run(["e2fsck", "-fy", p3], timeout=900, ok=(0, 1))
                fl.run(["tune2fs", "-U", boot_new, p3], timeout=900)
                if file_system_id(p3) != boot_new:
                    raise fl.LuksError("tune2fs didn't change the ID")
            with private_mount(p3, "ext4", "noatime") as boot, fl.luks_lock():
                cfg = boot + "/grub/grub.cfg"
                os.sync()
                begin("own IDs 4: the encrypted partition")
                fl.run(["cryptsetup", "-q", "luksUUID", "--uuid", luks_new, p4], timeout=120)
                fl.rename_file(cfg + ".flint-ids", cfg)
                if fl.luks_uuid(p4) != luks_new:
                    raise fl.LuksError("cryptsetup didn't change the ID")

    begin("own IDs 5: the kernel options")
    with open(ROOT_CFG, encoding="utf-8") as f:
        text = f.read()
    if luks_old in text:
        fl.write_file(ROOT_CFG, text.replace(luks_old, luks_new))
    elif luks_new not in text:
        raise fl.LuksError(f"{ROOT_CFG} names neither ID")
    begin("own IDs 6: GRUB's files and the menu")
    mount_own_boot()
    # (/dev/disk/by-uuid follows; nothing here depends on it.)
    fl.run(["udevadm", "trigger", "--action=change", "--settle", p3, p4], timeout=120, ok=ANY)
    tool([LIB + "/install-bootloader", "--self", "--force"])
    update_grub()
    menu = read_menu()
    if luks_old in menu or boot_old in menu or luks_new not in menu:
        raise fl.LuksError("the menu still has the old IDs")
    fl.remove_file(GRUB_CFG + ".flint-ids")
    state.set(ids_done="yes")


def search_both(menu, old, new):
    """After each line that looks for /boot by `old`, the same line with `new`."""
    lines = []
    for line in menu.splitlines():
        is_search = line.lstrip().startswith("search")
        if is_search and new in line:
            continue                            # from an earlier, cut-short run
        lines.append(line)
        if is_search and old in line:
            lines.append(line.replace(old, new))
    return "\n".join(lines) + "\n"


EITHER_ID = """# flint-either-id (see change_ids in setup_steps.py)
if [ "${flint_id_try}" = "old" ]; then set flint_id_try=new; set flint_id=@NEW@
else set flint_id_try=old; set flint_id=@OLD@; fi
if [ -n "${have_grubenv}" ]; then save_env flint_id_try; fi
export flint_id
# flint-either-id end
"""


def either_id(menu, old, new):
    """The menu starts the encrypted partition `old` and `new` in turns."""
    head, entry, entries = menu.partition("\nmenuentry ")
    if not entry or old not in entries:
        raise fl.LuksError("the menu doesn't name the encrypted partition")
    return (head + "\n" + EITHER_ID.replace("@OLD@", old).replace("@NEW@", new)
            + (entry + entries).lstrip("\n").replace(old, "${flint_id}"))


def one_id(menu, old):
    """Takes either_id back: from an earlier, cut-short run."""
    menu = re.sub(r"^# flint-either-id \(.*?^# flint-either-id end\n", "", menu, flags=re.MULTILINE | re.DOTALL)
    return menu.replace("${flint_id}", old)


# --- P: the password has opened the stick at start-up -------------------------------------------------------

def password_opens(password):
    """Without naming a keyslot: in the middle of re-encryption there are two."""
    done = fl.run(["cryptsetup", "open", "--test-passphrase", "--key-file", fl.Secret(password), own(4)],
                  timeout=600, ok=(0, 2))
    return done.returncode == 0


def normal_entry():
    """The ID of the ordinary start-up entry in the menu."""
    found = re.search(r"menuentry_id_option '(gnulinux-simple-[0-9A-Za-z-]+)'", read_menu())
    if not found:
        raise fl.LuksError("the menu has no ordinary entry")
    return found[1]


def remove_factory_key(state, password, progress):
    """proof-ok -> factory-slot-removed (HO §4.3, P3 and P4)."""
    progress("removing-key")
    with failing_as("boot-partition"):
        mount_own_boot()
    with failing_as("secure"):
        begin("ordinary starts from now on")
        grub_env("set", f"saved_entry={normal_entry()}")
        user_slot, factory_slot = state.number("user_slot", 1), state.number("factory_slot")
        with fl.luks_lock():
            dev = own(4)
            begin(f"remove the public key (keyslot {factory_slot})")
            fl.kill_slot(dev, factory_slot, user_slot, password)
            left = fl.slots(fl.header(dev))
        if left != [user_slot]:
            raise fl.LuksError(f"unexpected keyslots {left}")
        state.set(phase="factory-slot-removed")
        # Now the setup entry disappears from the menu. If that fails, the old
        # menu still starts the ordinary entry (saved above), and the end of
        # setup makes it again.
        try:
            update_grub()
        except (fl.LuksError, OSError, subprocess.SubprocessError) as e:
            log(f"setup: {e}; the menu will be made again at the end")


# --- S: a new secret key for everything on the stick -----------------------------------------------------------

@contextlib.contextmanager
def stay_awake():
    """The PC doesn't fall asleep on its own while this lasts. Closing the lid
    still sleeps it (G3): every step is frozen and carries on after waking.
    cryptsetup keeps its place in the header, and every timeout here counts
    time awake only (Python's and subprocess's monotonic clock)."""
    holder = None
    try:
        holder = subprocess.Popen(
            ["/usr/lib/flint/no-idle-sleep", "Setting up the stick", "sleep", "infinity"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, env=fl.clean_env())
    except OSError as e:
        log(f"setup: can't keep the PC awake: {e}")
    try:
        yield
    finally:
        if holder is not None:
            holder.terminate()
            try:
                holder.wait(10)
            except subprocess.TimeoutExpired:
                holder.kill()
                holder.wait()


def data_digest(hdr):
    """The digest (a check value) of the key that the data, segment 0, is under."""
    found = [d for d in hdr["digests"].values() if "0" in d["segments"]]
    if len(found) != 1:
        raise fl.LuksError(f"segment 0 has {len(found)} digests")
    return found[0]


def in_progress(hdr):
    wanted = hdr.get("config", {}).get("requirements", {}).get("mandatory", [])
    return any(r.startswith("online-reencrypt") for r in wanted)


def unused_slots(hdr):
    """Keyslots whose key is for no data: a re-encryption cut in its first seconds."""
    used = {k for d in hdr["digests"].values() if d["segments"] for k in d["keyslots"]}
    return [n for n in fl.slots(hdr) if str(n) not in used]


def secure(state, password, progress):
    """factory-slot-removed or reencrypting -> reencrypted (HO §4.4)."""
    with failing_as("secure"):
        with fl.luks_lock():
            dev = own(4)
            if state.phase == "factory-slot-removed":
                state.set(vk_digest=data_digest(fl.header(dev))["salt"], phase="reencrypting")
            else:
                state.set(interruptions=state.number("interruptions") + 1)
            if not state.get("vk_digest"):
                raise fl.LuksError("the state file doesn't know the public key's digest")
            replace_key(state.get("vk_digest"), dev, password, progress)
            check_secured(state, dev, password)
        if state.number("interruptions") > 0:
            progress("checking")
            begin("check the files after an interruption")
            # Status 3: there are errors that can't be repaired.
            done = fl.run(["btrfs", "scrub", "start", "-B", "-f", "/"], ok=(0, 3))
            if done.returncode == 3:
                log(done.stdout)
                state.set(phase=setup_state.DAMAGED)
                raise Damaged()
        state.set(phase="reencrypted")


def replace_key(old_salt, dev, password, progress):
    """S2 and S3: whatever the header shows, until the data is under a new key."""
    for _ in range(3):
        hdr = fl.header(dev)
        if in_progress(hdr):
            begin("carry on securing")
            reencrypt(["--resume-only", "--resilience", "journal"], dev, password, progress)
            continue
        # Look at the key of segment 0, never at "is there a new key": that is
        # made first, while every block is still under the public one.
        if data_digest(hdr)["salt"] != old_salt:
            return
        unused = unused_slots(hdr)
        stay = [n for n in fl.slots(hdr) if n not in unused]
        if len(stay) != 1 or not fl.opens(dev, stay[0], password):
            raise fl.LuksError(f"unexpected keyslots {stay}, unused {unused}")
        for n in unused:
            begin(f"remove the unused keyslot {n}")
            fl.run(["cryptsetup", "luksKillSlot", "-q", dev, str(n)], timeout=600)
        begin("secure the stick")
        reencrypt(["--resilience", "journal", "--use-random", *fl.params()], dev, password, progress)
    raise fl.LuksError("re-encryption doesn't come to an end")


def reencrypt(options, dev, password, progress):
    """cryptsetup reencrypt, passing on its progress. It can be stopped at any
    moment; "--resume-only" carries on from there."""
    args = ["cryptsetup", "reencrypt", *options, "--key-file", "-",
            "--progress-json", "--progress-frequency", "1", dev]
    child = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, env=fl.clean_env())
    try:
        child.stdin.write(password)
        child.stdin.close()
        wiping = False
        for raw in child.stdout:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("{"):
                if line:
                    log(f"  cryptsetup: {line}")
                continue
            try:
                now = json.loads(line)
                done, size = int(now["device_bytes"]), int(now["device_size"])
                eta = int(now.get("eta_ms", -1))
            except (ValueError, KeyError, TypeError):
                continue
            if size > 0 and done < size:
                fraction = done / size
                progress("securing", fraction, eta // 1000 if fraction >= 0.02 and eta >= 0 else -1)
            elif not wiping:
                # Not finished: the old keyslots are wiped now (seconds to minutes).
                wiping = True
                progress("securing-end")
        status = child.wait()
    finally:
        if child.poll() is None:
            child.send_signal(signal.SIGTERM)
            child.wait()
        child.stdout.close()
    if status != 0:
        raise fl.LuksError(f"cryptsetup reencrypt failed (status {status})")


def check_secured(state, dev, password):
    """S4: the header is what a finished stick's must be. Write down its keyslot."""
    begin("check the result")
    hdr = fl.header(dev)
    slots = fl.slots(hdr)
    if len(slots) != 1 or len(hdr["keyslots"]) != 1:
        raise fl.LuksError(f"unexpected keyslots {sorted(hdr['keyslots'])}")
    slot = slots[0]
    if in_progress(hdr) or len(hdr["segments"]) != 1 or len(hdr["digests"]) != 1:
        raise fl.LuksError("re-encryption left something behind")
    segment = hdr["segments"]["0"]
    if segment.get("type") != "crypt" or segment.get("size") != "dynamic":
        raise fl.LuksError("unexpected data segment")
    if data_digest(hdr)["salt"] == state.get("vk_digest"):
        raise fl.LuksError("the data is still under the public key")
    kdf = hdr["keyslots"][str(slot)]["kdf"]
    wanted = fl.params()
    memory = int(wanted[wanted.index("--pbkdf-memory") + 1])
    # (cryptsetup takes fewer threads on a PC with fewer processors.)
    if kdf.get("type") != "argon2id" or not 0 < int(kdf.get("memory", 0)) <= memory:
        raise fl.LuksError(f"unexpected key stretching {kdf.get('type')} {kdf.get('memory')}")
    if not fl.opens(dev, slot, password):
        raise fl.LuksError("the password doesn't open the new keyslot")
    fl.set_priority(dev, slot, "prefer")
    fl.write_keyslots(fl.new_keyslots(fl.luks_uuid(dev), slot))
    state.set(user_slot=slot)


# --- G: use the whole stick --------------------------------------------------------------------------------------

def mapping():
    """(name, device) of the unlocked system: ("luks-...", "/dev/mapper/luks-...")."""
    source = fl.run(["findmnt", "-n", "-v", "-o", "SOURCE", "--mountpoint", "/"], timeout=60).stdout.strip()
    name = sysfs(f"/sys/class/block/{os.path.basename(os.path.realpath(source))}/dm/name")
    if not name:
        raise fl.LuksError("the system isn't on an encrypted partition")
    return name, "/dev/mapper/" + name


def device_bytes(device):
    return int(fl.run(["blockdev", "--getsize64", device], timeout=60).stdout)


def btrfs_bytes():
    """How much of its device btrfs uses."""
    out = fl.run(["btrfs", "filesystem", "show", "--raw", "/"], timeout=120).stdout
    sizes = re.findall(r"^\s*devid\s+\d+\s+size\s+(\d+)\s", out, re.MULTILINE)
    if len(sizes) != 1:
        raise fl.LuksError(f"btrfs has {len(sizes)} devices")
    return int(sizes[0])


# tail_state, also in TAIL_FILE for everyone to read (decision D1, trial 1):
#   clean        the file system uses the whole stick
#   partial      part of the stick couldn't be read or written; the file system
#                stops before it, and stick-grow looks again at the next starts
#   counterfeit  the stick holds less than it says; the file system keeps its size
#   fixed        not a USB stick or an SD card: Flint keeps its size
# Sticks set up before D1 may still say "dirty" or "unread" (the old cleaner was
# to read the rest first); stick-grow lets them use the rest at once.
# Old contents of the stick are not wiped, as Tails doesn't wipe them either:
# the file system writes over them as it fills.
TAIL_WAITS = ("partial", "dirty", "unread")


def set_tail(state, value, **more):
    fl.write_file(TAIL_FILE, value + "\n")
    state.set(tail_state=value, **more)


def probe(*args):
    """Ask /usr/lib/flint/capacity-probe; the "word=value" parts of its answer.
    Seconds on a sound stick; a place that stumbles costs three tries."""
    out = fl.run([LIB + "/capacity-probe", *map(str, args)], timeout=1800, ok=(0, 1, 3)).stdout.strip()
    log(f"  capacity-probe: {out}")
    answer = dict(word.split("=", 1) for word in out.split() if "=" in word)
    if answer.get("verdict") not in ("ok", "counterfeit", "unsure"):
        raise fl.LuksError("capacity-probe gave no answer")
    return answer


def raw_start(p4):
    """Where the encrypted data starts on the disk, in bytes."""
    return (int(sysfs(f"/sys/class/block/{os.path.basename(p4)}/start", "-1")) * 512
            + int(fl.header(p4)["segments"]["0"]["offset"]))


def usable_end(state, mapper, size):
    """How far the file system may go: the whole unlocked device, unless a
    place in it couldn't be read or written (decision D1: one error is no proof
    of a fake). Then up to a whole GiB before that place."""
    used = btrfs_bytes()
    stop = min(size, state.number("grow_limit", size) or size)
    if stop > used:
        answer = probe("sentinel", mapper, used, stop)
        if answer["verdict"] == "counterfeit":
            return None
        if answer["verdict"] == "unsure":
            stop = int(answer["at"])
    if stop < size:
        stop = max(used, (stop // GiB - 1) * GiB)
    return stop


def use_up_to(state, stop, size, **more):
    """Let the file system use the stick up to `stop` (all of it if stop is
    size). Seconds: btrfs only writes down its new size."""
    if stop > btrfs_bytes():
        fl.run(["btrfs", "filesystem", "resize", "max" if stop >= size else str(stop), "/"], timeout=600)
    set_tail(state, "clean" if stop >= size else "partial", **more)


def partition_facts(disk, number):
    """(first sector, last sector, ID) as sgdisk reads them from the stick."""
    out = fl.run(["sgdisk", "-i", str(number), disk], timeout=120).stdout
    first = re.search(r"First sector: (\d+)", out)
    last = re.search(r"Last sector: (\d+)", out)
    guid = re.search(r"Partition unique GUID: ([0-9A-Fa-f-]{36})", out)
    if not (first and last and guid):
        raise fl.LuksError(f"sgdisk doesn't find partition {number}")
    return int(first[1]), int(last[1]), guid[1].lower()


def grow(state, password, progress):
    """reencrypted -> grown (HO §4.5)."""
    with failing_as("grow"):
        disk, p4 = own(), own(4)
        transport = fl.run(["lsblk", "-n", "-d", "-o", "TRAN", disk], timeout=60).stdout.strip()
        if transport not in ("usb", "mmc"):
            # Not what Flint is made for: keep away from the rest of that disk.
            log(f"setup: {disk} is '{transport}', not USB or an SD card: Flint keeps its size")
            set_tail(state, "fixed", phase="grown")
            return
        progress("testing-stick")
        begin("is the stick as big as it says?")
        # What the first look found stays: once the partition has grown, there
        # is nothing behind it to look at.
        if not state.get("tail_state"):
            answer = probe("stride", disk)
            if answer["verdict"] == "counterfeit":
                set_tail(state, "counterfeit", phase="grown")
                return
            limit = {}
            if answer["verdict"] == "unsure":
                # In bytes of the unlocked device, as the file system counts.
                limit = {"grow_limit": max(1, int(answer["at"]) - raw_start(p4))}
            set_tail(state, "growing", **limit)

        progress("growing")
        names = ("guid_disk", "guid_p1", "guid_p2", "guid_p3", "guid_p4")
        if not all(state.get(n) for n in names):
            state.set(**{n: uuid.uuid4() for n in names})
        grow_partition(state, disk, p4)
        begin("grow 3: fstab")
        own_partition_ids(state)
        begin("grow 4: the encryption")
        name, mapper = mapping()
        fl.run(["cryptsetup", "resize", "--key-file", fl.Secret(password), name], timeout=600)
        offset = int(fl.header(p4)["segments"]["0"]["offset"])
        if device_bytes(mapper) != device_bytes(p4) - offset:
            raise fl.LuksError("the encrypted area isn't as big as the partition")
        begin("grow 5: test writes")
        size = device_bytes(mapper)
        stop = usable_end(state, mapper, size)
        if stop is None:
            set_tail(state, "counterfeit", phase="grown")
            return
        # Decision D1: the whole stick is usable from the first desktop. Nothing
        # reads or wipes the rest first; this takes seconds.
        begin("grow 6: the file system")
        use_up_to(state, stop, size, phase="grown")


def grow_partition(state, disk, p4):
    """G4. Each command writes the table's two copies one after the other, so a
    cut leaves a good one. The arguments are the same every time."""
    start, _, _ = partition_facts(disk, 4)
    if start != int(sysfs(f"/sys/class/block/{os.path.basename(p4)}/start", "-1")):
        raise fl.LuksError("partition 4 isn't where the kernel has it")
    begin("grow 1: the partition table's second copy")
    fl.run(["sgdisk", "--move-second-header", disk], timeout=300)
    begin("grow 2: the partition and the IDs")
    fl.run(["sgdisk", "--align-end", "--delete=4", f"--new=4:{start}:0", "--typecode=4:8309",
            "--change-name=4:Flint", f"--disk-guid={state.get('guid_disk')}",
            *(f"--partition-guid={n}:{state.get(f'guid_p{n}')}" for n in (1, 2, 3, 4)), disk],
           timeout=300)
    new_start, last, guid = partition_facts(disk, 4)
    if new_start != start or guid != state.get("guid_p4"):
        raise fl.LuksError("the partition table isn't as it should be")
    # The kernel can't read the whole table again while the stick is in use;
    # partx tells it about this one partition.
    fl.run(["partx", "--update", "--nr", "4", disk], timeout=300)
    fl.run(["udevadm", "trigger", "--action=change", "--settle", disk], timeout=300, ok=ANY)
    if device_bytes(p4) != (last - start + 1) * 512:
        raise fl.LuksError("the kernel didn't take the partition's new size")


def own_partition_ids(state):
    """G5: /etc/fstab finds /boot and the EFI partition by the new IDs. (nofail
    is there from the start, so a cut just before this does no harm.)"""
    with open(FSTAB, encoding="utf-8") as f:
        lines = f.read().splitlines()
    numbers = {"/boot": 3, "/boot/efi": 2}
    for i, line in enumerate(lines):
        words = line.split()
        if len(words) >= 4 and not line.startswith("#") and words[1] in numbers:
            words[0] = "PARTUUID=" + state.get(f"guid_p{numbers.pop(words[1])}")
            if "nofail" not in words[3].split(","):
                words[3] += ",nofail"
            lines[i] = "  ".join(words)
    if numbers:
        raise fl.LuksError("/etc/fstab lacks " + " and ".join(numbers))
    fl.write_file(FSTAB, "\n".join(lines) + "\n")


# --- C: the person ---------------------------------------------------------------------------------------------------

RESERVED_NAMES = {"admin", "all", "flint-setup", "lost-found", "nobody", "none", "plugdev", "public",
                  "root", "sddm", "self", "shared"}
# Not netdev and lpadmin, which open services that run as root (flint-privacy: privacy-settings).
GROUPS = ("sudo", "audio", "video", "plugdev", "users", "bluetooth", "scanner")


def recorded_user():
    """The account setup made, or was making, in an earlier try."""
    return sysfs(USER_FILE)


PERSONAL_TEXTS = {"full_name", "user_name", "timezone", "look", "startup_look", "country", "formats", "formats_time",
                  "text_size"}
PERSONAL_SWITCHES = {"high_contrast", "screen_reader", "touch_keyboard"}
# Setup's three text sizes as font sizes on the desktop, in points. 10 is the
# size in flint-theme's /etc/xdg/kdeglobals; 13 and 16 are setup's own 1.3 and 1.6.
TEXT_SIZES = {"normal": 10, "large": 13, "largest": 16}


def check_personal(answers):
    """The message ID for the first answer that isn't acceptable, or "".
    Answers this engine doesn't know are ignored, so that newer screens still
    work with it; a missing optional answer means "no" or the usual."""
    unknown = set(answers) - PERSONAL_TEXTS - PERSONAL_SWITCHES
    if unknown:
        log(f"setup: answers ignored, not known here: {', '.join(sorted(unknown))}")
    for field in sorted(set(answers) & PERSONAL_TEXTS):
        if not isinstance(answers[field], str):
            return field
    for field in sorted(set(answers) & PERSONAL_SWITCHES):
        if not isinstance(answers[field], bool):
            return field
    if answers.get("text_size", "normal") not in TEXT_SIZES:
        return "text_size"
    name = answers.get("full_name", "")
    if not 1 <= len(name) <= 64 or name != name.strip() or not name.isprintable() or set(name) & set(":,="):
        return "full_name"
    user = answers.get("user_name", "")
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,30}", user) or user.endswith("-"):
        return "user_name"
    if user in RESERVED_NAMES:
        return "user_name_taken"
    if user != recorded_user():
        for lookup in (pwd.getpwnam, grp.getgrnam):
            try:
                lookup(user)
            except KeyError:
                continue
            return "user_name_taken"
    if not valid_timezone(answers.get("timezone", "")):
        return "timezone"
    if answers.get("look") not in ("light", "dark"):
        return "look"
    if answers.get("startup_look", "obsidian") not in ("obsidian", "afterglow"):
        return "startup_look"
    if not re.fullmatch(r"([A-Za-z]{2})?", answers.get("country", "")):
        return "country"
    for field in ("formats", "formats_time"):
        if answers.get(field) and answers[field] not in known_locales():
            return field
    return ""


def valid_timezone(zone):
    if not re.fullmatch(r"[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+){0,2}", zone) \
            or zone.split("/")[0] in ("posix", "right"):
        return False
    try:
        with open("/usr/share/zoneinfo/" + zone, "rb") as f:
            return f.read(4) == b"TZif"
    except OSError:
        return False


# --- What the screens need again after a restart ---------------------------------------------------------
#
# The screens live in memory, so a restart (the password check, a power cut,
# moving the stick to another port) would forget the accessibility chosen and
# the country. The engine keeps these few in the state file, as
# carry_<name>=<value>, only while they are on or chosen. Nothing else of the
# person's, ever; gone when setup is over (finish, housekeeping).
CARRIED_SWITCHES = ("high_contrast", "screen_reader", "touch_keyboard")
CARRIED = ("text_size", "country", *CARRIED_SWITCHES)
CARRY = "carry_"


def check_carried(choices):
    """The message ID of the first choice that isn't acceptable, or "".
    Choices this engine doesn't know are ignored, as in check_personal."""
    unknown = set(choices) - set(CARRIED)
    if unknown:
        log(f"setup: choices ignored, not known here: {', '.join(sorted(unknown))}")
    for field in CARRIED_SWITCHES:
        if field in choices and not isinstance(choices[field], bool):
            return field
    for field in ("text_size", "country"):
        if field in choices and not isinstance(choices[field], str):
            return field
    if choices.get("text_size", "normal") not in TEXT_SIZES:
        return "text_size"
    if not re.fullmatch(r"([A-Z]{2})?", choices.get("country", "")):
        return "country"
    return ""


def carry(state, choices):
    """Keep these choices (already checked) for after a restart, instead of the
    ones kept before. What is off, normal or missing isn't written at all."""
    keep = {}
    if choices.get("text_size", "normal") != "normal":
        keep["text_size"] = choices["text_size"]
    if choices.get("country"):
        keep["country"] = choices["country"]
    for field in CARRIED_SWITCHES:
        if choices.get(field) is True:
            keep[field] = "yes"
    state.set(**{CARRY + field: keep.get(field) for field in CARRIED})


def carried(state):
    """The choices kept by carry(), as the screens sent them."""
    got = {}
    for field in CARRIED:
        value = state.get(CARRY + field)
        if not value:
            continue
        if field in CARRIED_SWITCHES:
            if value == "yes":
                got[field] = True
        elif not check_carried({field: value}):
            got[field] = value
    return got


def forget_carried():
    """For state.set(): the carried choices removed."""
    return {CARRY + field: None for field in CARRIED}


def make_account(state, answers, password, progress):
    """grown -> configured. The account of an earlier try is thrown away: until
    setup is finished there is nothing in it."""
    progress("account")
    with failing_as("account"):
        user = answers["user_name"]
        if recorded_user():
            begin("remove the account of a try that was cut short")
            remove_account(recorded_user())
        fl.write_file(USER_FILE, user + "\n")
        begin("the account")
        have = {g.gr_name for g in grp.getgrall()}
        fl.run(["useradd", "--create-home", "--shell", "/bin/bash", "--comment", answers["full_name"],
                "--groups", ",".join(g for g in GROUPS if g in have), user], timeout=300)
        fl.set_account_password(user, password)
        begin("the person's settings")
        set_timezone(answers["timezone"])
        if answers.get("country"):
            fl.run([LIB + "/paper-size", answers["country"]], timeout=60)
        write_user_settings(state, answers)
        state.set(phase="configured")


def remove_account(name):
    # Lock files left by a power cut. Nothing else changes accounts during setup.
    for path in ("passwd", "shadow", "group", "gshadow", "subuid", "subgid"):
        fl.remove_file(f"/etc/{path}.lock")
    try:
        account = pwd.getpwnam(name)
    except KeyError:
        account = None
    if account is not None:
        if account.pw_uid < 1000:
            raise fl.LuksError(f"{name} is one of the system's own accounts")
        # 12: the home folder couldn't be removed; that's done below.
        fl.run(["userdel", "--remove", "--force", name], timeout=600, ok=(0, 12))
    try:
        group = grp.getgrnam(name)
    except KeyError:
        group = None
    if group is not None and group.gr_gid >= 1000:
        fl.run(["groupdel", name], timeout=60)
    home = "/home/" + name
    if os.path.isdir(home) and not os.path.islink(home):
        shutil.rmtree(home)


def set_timezone(zone):
    """As timedatectl does it, but without touching the PC's clock."""
    new = "/etc/localtime.flint-new"
    with contextlib.suppress(FileNotFoundError):
        os.unlink(new)
    os.symlink("/usr/share/zoneinfo/" + zone, new)
    fl.rename_file(new, "/etc/localtime")
    fl.write_file("/etc/timezone", zone + "\n")


def write_user_settings(state, answers):
    """Language, formats and keyboards of the desktop, and the look for the first login."""
    who = pwd.getpwnam(answers["user_name"])
    locale = state.get("locale") or "en_US.UTF-8"
    formats = answers.get("formats") or locale
    formats_time = answers.get("formats_time") or formats
    make_locales([locale, formats, formats_time])

    region = f"[Formats]\nLANG={formats}\n"
    if formats_time != formats:
        region += f"LC_TIME={formats_time}\n"
    region += f"\n[Translations]\nLANGUAGE={language_list(locale)}\n"
    keyboards = (f"[Layout]\nLayoutList={state.get('kbd_layout') or 'us'}\n"
                 f"VariantList={state.get('kbd_variant')}\nUse=true\n")
    config = who.pw_dir + "/.config"
    os.makedirs(config, mode=0o700, exist_ok=True)
    os.chown(config, who.pw_uid, who.pw_gid)
    for name, text in (("plasma-localerc", region), ("kxkbrc", keyboards)):
        fl.write_file(f"{config}/{name}", text, 0o600, who.pw_uid, who.pw_gid)

    # Accessibility chosen during setup (HO §7.2), written where the desktop's
    # own switches keep it, so Settings shows it and can turn it off again.
    # Both must be there before the first login: Plasma reads the fonts at its
    # start, and /etc/xdg/plasma-workspace/env/flint-desktop.sh and kaccess
    # read the screen reader's switch then (Ctrl+Win+Enter flips the same one).
    size = TEXT_SIZES[answers.get("text_size") or "normal"]
    if size != TEXT_SIZES["normal"]:
        fl.write_file(f"{config}/kdeglobals", larger_fonts(size), 0o600, who.pw_uid, who.pw_gid)
    if answers.get("screen_reader") is True:
        fl.write_file(f"{config}/kaccessrc", "[ScreenReader]\nEnabled=true\n", 0o600, who.pw_uid, who.pw_gid)
    if answers.get("touch_keyboard") is True:
        # Setup's on-screen keyboard is Qt's, inside its own window; the
        # desktop has none in this version (SPEC, "v1 limits").
        log("setup: the on-screen keyboard was on; the desktop has none to switch on")

    # Flatpak apps and the sign-in screen ask AccountsService for the language.
    folder = "/var/lib/AccountsService/users"
    if os.path.isdir(folder):
        fl.write_file(f"{folder}/{who.pw_name}",
                      f"[User]\nLanguage={locale}\nSession=plasma\nSystemAccount=false\n", 0o600)
    # Read once, at the first login, by /usr/lib/flint/first-login.
    # High contrast is a colour scheme, which only the desktop can apply.
    os.makedirs(FIRST_LOGIN, mode=0o755, exist_ok=True)
    chosen = f"look={answers['look']}\n"
    if answers.get("high_contrast") is True:
        chosen += "high_contrast=yes\n"
    fl.write_file(f"{FIRST_LOGIN}/{who.pw_name}.conf", chosen)
    # The normal rebuild in clean_start_files picks this up before the next
    # restart. Only this checked name belongs on the unencrypted part.
    fl.write_file(STARTUP_LOOK, answers.get("startup_look", "obsidian") + "\n", 0o644)


def larger_fonts(points):
    """The user's own kdeglobals with every font of flint-theme's at `points`
    (Settings > Text & Fonts writes the same keys)."""
    def font(family, size, weight=400):
        return f"{family},{size},-1,5,{weight},0,0,0,0,0,0,0,0,0,0,1"
    return ("[General]\n"
            f"font={font('Noto Sans', points)}\n"
            f"menuFont={font('Noto Sans', points)}\n"
            f"toolBarFont={font('Noto Sans', points)}\n"
            f"smallestReadableFont={font('Noto Sans', round(points * 0.8))}\n"
            f"fixed={font('Noto Sans Mono', points)}\n"
            "\n[WM]\n"
            f"activeFont={font('Noto Sans', points, 600)}\n")


# --- F: from setup to an ordinary Flint -------------------------------------------------------------------------------

def finish(state, progress):
    """configured -> finalized, and setup is over (the caller restarts). The
    last, slow part (clean_start_files) is done here too, while the person waits
    for the restart anyway, and not under their first desktop (decision D1)."""
    progress("finishing")
    with failing_as("finish"):
        mount_own_boot()
        if state.phase != "finalized":
            user = recorded_user()
            pwd.getpwnam(user)                  # KeyError if there's no such account
            begin("sign in without asking again")
            fl.write_file(AUTOLOGIN,
                          "# Written by Flint's setup: the password was already typed at start-up.\n"
                          f"[Autologin]\nUser={user}\nSession=plasma\nRelogin=false\n")
            begin("log files as usual again")
            for path in SETUP_DROPINS:
                fl.remove_file(path)
            begin("a new machine ID")
            # The first one was written while the stick's key was public.
            fl.write_file("/etc/machine-id", uuid.uuid4().hex + "\n", 0o444)
            copy = "/var/lib/dbus/machine-id"
            if os.path.isfile(copy) and not os.path.islink(copy):
                fl.remove_file(copy)
                os.symlink("/etc/machine-id", copy)
            for path in ("/var/lib/NetworkManager/secret_key", "/var/lib/systemd/credential.secret"):
                fl.remove_file(path)
            begin("the housekeeping at the next start")
            fl.run(["systemctl", "enable", "flint-handover-finish.service"], timeout=120)
        ordinary_menu()
        # The account has the accessibility now; the screens won't come again.
        state.set(phase="finalized", **forget_carried())
        # Last: from here on, starts go to the desktop.
        begin("setup is over")
        fl.remove_file(setup_state.ACTIVE)
    try:
        clean_start_files(state)
    except (fl.LuksError, OSError, ValueError, subprocess.SubprocessError) as e:
        # Not urgent, and no reason to keep anyone from their desktop: the
        # housekeeping at the next start does it.
        log(f"setup: {type(e).__name__}: {e}; the next start makes the start-up files again")


def clean_start_files(state):
    """The start-up files without the public key and setup's repair tool. Only
    once setup is over: dracut takes the tool along while setup_state.ACTIVE
    exists. Reads several hundred MB and writes the files of every kernel again:
    a minute or more on a slow stick."""
    if state.get("start_files") == "clean":
        return
    begin("take the public key out of the start-up files")
    fl.remove_file(FACTORY_KEY)
    fl.remove_file(FACTORY_KEY_CONF)
    tool([LIB + "/rebuild-initramfs", "--refuse", "etc/flint/factory.key",
          "--refuse", "usr/lib/flint/luks-finish"], timeout=7200)
    for path in glob.glob("/boot/*.bak") + glob.glob("/boot/*.old"):
        if os.path.isfile(path):
            fl.remove_file(path)
    state.set(start_files="clean")


def ordinary_menu():
    """The menu without setup's entries, and its first entry as the default."""
    begin("the ordinary start-up menu")
    update_grub()
    if "--id flint-setup " in read_menu():
        raise fl.LuksError("the menu still has setup's entry")
    grub_env("unset", "saved_entry", "next_entry", "flint_tries")


# --- The first ordinary start: housekeeping ------------------------------------------------------------------------------

SETUP_UNITS = ("flint-setup.target", "flint-setupd.service", "flint-setup-ui.service")


def housekeeping(state):
    """finalized -> done. Nothing here is urgent or about security. Seconds:
    the start-up files were normally made again at the end of setup."""
    mount_own_boot()
    if state.phase != "finalized":              # setup's marker is gone, so all else was done
        ordinary_menu()
        state.set(phase="finalized")
    begin("switch the setup services off for good")
    fl.run(["systemctl", "mask", *SETUP_UNITS], timeout=120)
    # 6: there is no such account (any more)
    fl.run(["userdel", "--force", "flint-setup"], timeout=120, ok=(0, 6))
    clean_start_files(state)
    # Only for a stick that setup couldn't give in full (D1: normally the whole
    # stick is in use already). It starts only after "done" is written; if that
    # is cut off, it starts at the next start, because it's switched on already.
    cleaner = state.get("tail_state") in TAIL_WAITS
    if cleaner:
        begin("look at the rest of the stick again in the background")
        fl.run(["systemctl", "enable", "flint-grow.service"], timeout=120)
    state.set(phase="done", **forget_carried())
    if cleaner:
        fl.run(["systemctl", "start", "--no-block", "flint-grow.service"], timeout=120, ok=ANY)
    fl.run(["systemctl", "disable", "flint-handover-finish.service"], timeout=120, ok=ANY)
