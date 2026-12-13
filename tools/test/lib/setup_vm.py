"""Shared by the checks that go through first setup in a VM of their own (14 and
15, *.host.py). They run on the BUILD PC, after the smoke test's VM has stopped.

The test agent is only in dev images, and those start with setup already done.
factory_image() makes one that isn't: it starts the dev image once, brings it
into the state a release image has (build.sh), and keeps that as a new disk, as
big as wanted. The checks then do what the setup screens do, through the same
D-Bus calls, as the same account, and type the password at the real prompt.
The screens themselves stay off; they have their own checks (16 to 19).

A power cut is QEMU ending at once, then starting again with the same disk."""
import json
import os
import re
import subprocess
import time

import unlock_vm as vm
from unlock_vm import FLINT_DIR, MODE, VMError, guest, note, vmctl

IMAGE = os.environ.get("FLINT_IMAGE", "")
VMDIR = os.path.join(FLINT_DIR, "out", "vm")
OVERLAY = os.path.join(VMDIR, f"{MODE}.qcow2")
SERIAL = os.path.join(VMDIR, f"{MODE}-serial.log")
# (MB. Brave's profile is only in memory from 5 GiB on: for a PC like most today's,
# FLINT_VM_MEMORY=8192.)
MEMORY = os.environ.get("FLINT_VM_MEMORY", "3072")
GiB = 1 << 30

# What build.sh gives a release image, and nothing a dev image has more.
TO_FACTORY = r"""set -eu
grep -qx FLINT_DEV=1 /etc/flint/build-info
systemctl stop sddm.service
loginctl terminate-user flint 2>/dev/null || true
for i in 1 2 3 4 5; do pkill -KILL -u flint || break; sleep 1; done
userdel --remove --force flint || [ $? = 12 ]
getent passwd flint-setup > /dev/null \
    || useradd --system --no-create-home --shell /usr/sbin/nologin flint-setup
sed -i 's/^FLINT_DEV=1$/FLINT_DEV=0/' /etc/flint/build-info
rm -f /etc/sddm.conf.d/zz-flint-dev-autologin.conf /var/lib/flint/user /var/lib/flint/keyslots.json
sed -i 's| rd\.luks\.key=[^ "]*||' /etc/default/grub.d/20-flint-root.cfg
mkdir -p /etc/systemd/journald.conf.d /etc/systemd/coredump.conf.d
printf '[Journal]\nStorage=volatile\n' > /etc/systemd/journald.conf.d/60-flint-setup.conf
printf '[Coredump]\nStorage=none\n' > /etc/systemd/coredump.conf.d/60-flint-setup.conf
rm -rf /var/log/journal/* /var/lib/systemd/coredump/*
systemctl mask flint-setup-ui.service
# No screens, no picture: during setup the graphics watchdog would restart the PC
# after 90 seconds (rightly). It stays off until setup is over or they are back.
mkdir -p /etc/systemd/system/flint-graphics-watchdog.service.d
cat > /etc/systemd/system/flint-graphics-watchdog.service.d/test-without-screens.conf << 'X'
[Service]
ExecCondition=/bin/sh -c '[ ! -e /var/lib/flint/handover/active ] || [ "$$(readlink -f /etc/systemd/system/flint-setup-ui.service)" != /dev/null ]'
X
mountpoint -q /boot
printf 'phase=factory\nfactory_slot=0\ninterruptions=0\n' > /var/lib/flint/handover/state
: > /var/lib/flint/handover/active
chmod 0600 /var/lib/flint/handover/*
FLINT_STRICT=1 update-grub
grub-editenv /boot/grub/grubenv unset flint_tries next_entry
grub-editenv /boot/grub/grubenv set saved_entry=flint-setup
awk '$1 == "menuentry" {print; exit}' /boot/grub/grub.cfg | grep -q -- '--id flint-setup '
[ "$(grep -c rd.luks.key= /boot/grub/grub.cfg)" = 1 ]
sync
"""


# --- The VM ---------------------------------------------------------------------------------

def pid():
    try:
        with open(os.path.join(VMDIR, f"{MODE}.pid"), encoding="ascii") as f:
            number = int(f.read())
        with open(f"/proc/{number}/stat", encoding="ascii", errors="replace") as f:
            return 0 if f.read().rsplit(")", 1)[1].split()[0] == "Z" else number
    except (OSError, ValueError, IndexError):
        return 0


def start(image, keep=False, other=None, options=()):
    """`other`: a second stick (its changes last until the VM ends).
    `options`: more of run-vm.sh's, such as ["--screens", "2"]."""
    command = [os.path.join(FLINT_DIR, "tools", "run-vm.sh"), MODE, "--headless", "--image", image,
               "--memory", MEMORY, *options]
    if keep:
        command.append("--keep")
    if other:
        command += ["--disk", f"{other}:usb"]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise VMError(f"run-vm.sh failed: {(done.stderr or done.stdout).strip()}")


def wait_off(seconds):
    end = time.monotonic() + seconds
    while pid():
        if time.monotonic() > end:
            raise VMError("the VM doesn't switch off")
        time.sleep(0.25)


def power_cut():
    if pid():
        try:
            vmctl.qmp(MODE, "quit")
        except VMError:
            pass
        wait_off(30)


def boot_id():
    return guest("cat /proc/sys/kernel/random/boot_id")


def firmware_starts():
    """How often the firmware has started something since the VM began (UEFI)."""
    try:
        with open(SERIAL, "rb") as f:
            return len(re.findall(rb"BdsDxe: starting", f.read()))
    except OSError:
        return 0


def keep_disk(name):
    """Keep the switched-off VM's disk under another name."""
    path = os.path.join(VMDIR, f"setup-{MODE}-{name}.qcow2")
    os.replace(OVERLAY, path)
    made.append(path)
    return path


made = []


def clean_up():
    """Take away everything made here (several GiB)."""
    try:
        power_cut()
    except VMError as e:
        note(str(e))
    for path in [*reversed(made), OVERLAY, os.path.join(VMDIR, f"{MODE}.base"),
                 os.path.join(VMDIR, f"{MODE}-vars.fd")]:
        if os.path.exists(path):
            os.unlink(path)


def fill_behind(disk, begin):
    """Old data behind Flint, as on a stick that was used before: 1 MiB in every
    128 MiB. A job that thinks it has to clean the stick finds work everywhere."""
    size = json.loads(subprocess.run(["qemu-img", "info", "--output=json", disk], check=True,
                                     capture_output=True, text=True).stdout)["virtual-size"]
    step, MiB = 128 << 20, 1 << 20
    places = range((begin + step - 1) // step * step, size - 2 * MiB, step)
    subprocess.run(["qemu-io", "-f", "qcow2", disk], check=True, text=True, stdout=subprocess.DEVNULL,
                   input="".join(f"write -q -P 0x5a {at} 1M\n" for at in places))


def disk_use():
    """(bytes read, bytes written) on the stick since the VM began, as QEMU counts."""
    for drive in vmctl.qmp(MODE, "query-blockstats"):
        if drive.get("device") == "stick":
            return drive["stats"]["rd_bytes"], drive["stats"]["wr_bytes"]
    raise VMError("QEMU doesn't know the stick any more")


def put_checks(user):
    """The checks' files into the VM, as smoke.py does it; what a check needs to
    run there (see run_check)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("smoke", os.path.join(FLINT_DIR, "tools", "test", "smoke.py"))
    smoke = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(smoke)
    smoke.upload_bundle(MODE, smoke.make_bundle())
    return (f"export FLINT_MODE={MODE} FLINT_USER={user} FLINT_REPO={smoke.GUEST_REPO} "
            f"FLINT_STICK={os.environ.get('FLINT_STICK', '')}; cd {smoke.GUEST_REPO}; ")


def run_check(where, name, timeout, before=""):
    """One of the checks for inside the VM, run there. Its last line; a failure
    counts as one of this check."""
    program = "python3" if name.endswith(".py") else "bash"
    status, out, err = vmctl.agent_run(MODE, f"{where}{before} {program} tools/test/checks/{name}", timeout=timeout)
    text = (out + err).decode("utf-8", "replace").strip()
    print(text, flush=True)
    last = text.splitlines()[-1] if text else "no output"
    if status not in (0, 77):
        note(f"{name}: {last if status != vmctl.EXIT_TIMEOUT else f'not done within {timeout} s'}")
    return last


def factory_image(size, used=False):
    """A stick of `size` GiB in the state of a fresh release image. `used`: with old
    data behind Flint."""
    if not IMAGE:
        raise VMError("smoke.py didn't say which image to start (FLINT_IMAGE)")
    base = os.path.join(VMDIR, f"setup-{MODE}-base.qcow2")
    if os.path.exists(base):
        os.unlink(base)
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-b", os.path.realpath(IMAGE),
                    "-F", "qcow2" if IMAGE.endswith(".qcow2") else "raw", base, f"{size}G"], check=True)
    made.append(base)
    if used:
        fill_behind(base, json.loads(subprocess.run(
            ["qemu-img", "info", "-U", "--output=json", IMAGE], check=True, capture_output=True,
            text=True).stdout)["virtual-size"])
    # (Never slow: this part is preparation, not what a person goes through. Nor
    # may the makers' apps arrive here: a release image has none.)
    start(base, options=["--stick", "off", "--apps-repo", "off"])
    vmctl.agent_wait(MODE, 300 * vm.SLOW)
    vm.wait_desktop()
    guest(TO_FACTORY, timeout=300 * vm.SLOW)
    guest("systemd-run --quiet --on-active=1 systemctl poweroff")
    wait_off(180 * vm.SLOW)
    return keep_disk("factory")


# --- What the setup screens do -------------------------------------------------------------------

CALL = """runuser -u {user} -- python3 - <<'FLINT_EOF'
import json, sys
import dbus, dbus.mainloop.glib
from gi.repository import GLib
dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
name, path = "org.flint.Setup1", "/org/flint/Setup1"
args = json.loads({args!r})
signature = {signature!r}
if signature == "ay":
    args = [dbus.ByteArray(args[0].encode())]
answer = []
try:
    engine = dbus.SystemBus().get_object(name, path, introspect=False)
    if {method!r} == "":
        values = engine.GetAll(name, dbus_interface="org.freedesktop.DBus.Properties")
        plain = lambda v: ([plain(x) for x in v] if isinstance(v, dbus.Struct) else
                           str(v) if isinstance(v, str) else float(v) if isinstance(v, float) else int(v))
        answer = {{str(k): plain(v) for k, v in values.items()}}
    else:
        loop = GLib.MainLoop()
        def finished(job, ok, message):
            answer.extend([bool(ok), str(message)])
            loop.quit()
        engine.connect_to_signal("JobFinished", finished, dbus_interface=name)
        engine.get_dbus_method({method!r}, name)(*args, signature=signature, timeout=60)
        if {wait}:
            GLib.timeout_add_seconds({wait}, loop.quit)
            loop.run()
            answer = answer or [False, "no answer"]
        else:
            answer = [True, ""]
except dbus.DBusException as e:
    answer = [False, str(e.get_dbus_name()).rpartition(".")[2] + ": " + str(e.get_dbus_message())]
print(json.dumps(answer))
FLINT_EOF"""


def ask(method, signature="", *args, wait=0, user="flint-setup", patience=90):
    """Call the engine as the setup screens do. Returns "" or what went wrong:
    "ErrorName: message", or with `wait` (seconds) how the job ended."""
    status, out, err = vmctl.agent_run(MODE, CALL.format(
        user=user, method=method, signature=signature, wait=wait, args=json.dumps(args)), timeout=wait + patience)
    if status != 0:
        raise VMError(f"{method}: {err.decode('utf-8', 'replace').strip()[-300:]}")
    ok, message = json.loads(out.decode().splitlines()[-1])
    return "" if ok else message or "failed"


def look():
    """Every property of the engine, or None while it isn't there."""
    try:
        status, out, _ = vmctl.agent_run(MODE, CALL.format(
            user="flint-setup", method="", signature="", wait=0, args="[]"), timeout=60, connect_wait=0)
        answer = json.loads(out.decode().splitlines()[-1]) if status == 0 else None
    except (VMError, ValueError, IndexError):
        return None
    return answer if isinstance(answer, dict) else None


times = {}          # stage -> [first seen, last seen]


def wait_for(wanted, seconds, what):
    """Until wanted(properties) is true. Returns the properties."""
    seconds *= vm.SLOW
    end = time.monotonic() + seconds
    newest = None
    while time.monotonic() < end:
        now = look()
        if now:
            newest = now
            stage = now["LastProgress"][0] if now["Job"] else ""
            if stage:
                times.setdefault(stage, [time.monotonic(), 0])[1] = time.monotonic()
            if wanted(now):
                return now
            if now["Phase"] == "damaged" or now["Error"]:
                raise VMError(f"{what}: phase {now['Phase']}, error '{now['Error']}'")
        time.sleep(0.3)
    vm.screenshot("setup-" + re.sub(r"\W+", "-", what))
    raise VMError(f"{what}: not within {seconds} s; {newest}")


def wait_engine(what, seconds=60):
    return wait_for(lambda p: True, seconds, what)


def choose(locale, layouts, variants):
    for method, signature, args in (("SetLocale", "s", [locale]), ("SetKeyboard", "ss", [layouts, variants])):
        problem = ask(method, signature, *args, wait=120)
        if problem:
            note(f"{method} {args}: {problem}")


def check_password(password):
    """PrepareCheck, until the PC restarts. Returns the old start's ID."""
    boot = boot_id()
    problem = ask("PrepareCheck", "ay", password)
    if problem:
        raise VMError(f"PrepareCheck: {problem}")
    return wait_gone(boot, 900, "getting ready for the password check")


def wait_gone(boot, seconds, what):
    """Until the system of this start has ended. Its last words go to the log."""
    seconds *= vm.SLOW
    end = time.monotonic() + seconds
    missing = 0
    while time.monotonic() < end:
        try:
            status, out, _ = vmctl.agent_run(MODE, "cat /proc/sys/kernel/random/boot_id; "
                                             "cat /run/flint-setup-said 2>/dev/null; "
                                             "journalctl -b -u flint-setupd -o cat --no-pager | tail -n 1 "
                                             "| tee /run/flint-setup-said", timeout=20, connect_wait=0)
        except VMError:
            missing += 1
            if missing >= 3:
                return boot
        else:
            missing = 0
            lines = out.decode("utf-8", "replace").splitlines()
            if status == 0 and lines and lines[0] != boot:
                return boot
            now = look()
            if now and now["Job"] == "" and now["Phase"] in ("preparing", "locale-set", "proof-failed"):
                raise VMError(f"{what}: the engine gave up in phase {now['Phase']}: {lines[-1]}")
        time.sleep(1)
    raise VMError(f"{what}: no restart within {seconds} s")


def type_password(name, boot, keys):
    """At the prompt of the start that follows `boot`. Typed once more if
    nothing happens (said so in the results: it shouldn't be needed)."""
    if not vm.wait_prompt(boot):
        note(f"{name}: the start didn't ask for a password")
        return
    vm.screenshot(f"{name}-prompt")
    vm.keys(keys)
    if vm.wait_up(boot, 120 * vm.SLOW):
        return
    vm.screenshot(f"{name}-no-reaction")
    print(f"{name}: typing it a second time", flush=True)
    vm.keys(keys)
    if not vm.wait_up(boot, 150 * vm.SLOW):
        vm.screenshot(f"{name}-stopped")
        raise VMError(f"{name}: the right password doesn't start Flint")


def mine(allowed_extra=False):
    """/, /boot and the EFI partition must be on one stick. Returns whether
    that's the second one (QEMU's serial number flint-extra1)."""
    out = guest(r"""set -e
disk() { lsblk -n -d -o PKNAME "$1"; }
root=$(findmnt -n -v -o SOURCE --mountpoint /)
root=/dev/$(lsblk -n -s -l -o NAME,TYPE "$root" | awk '$2 == "part" {print $1; exit}')
ls /boot/efi > /dev/null
boot=$(findmnt -n -o SOURCE --mountpoint /boot | tail -n 1)
esp=$(findmnt -n -t vfat -o SOURCE --mountpoint /boot/efi | tail -n 1)
echo "/ $root, /boot $boot, EFI $esp, own-disk $(readlink -f "$(/usr/lib/flint/own-disk)")"
[ "$(disk "$root")" = "$(disk "$boot")" ] && [ "$(disk "$root")" = "$(disk "$esp")" ] || { echo mixed; exit 0; }
echo "serial $(lsblk -n -d -o SERIAL "/dev/$(disk "$root")")" """)
    if out.endswith("mixed"):
        note(f"the two sticks are mixed up: {out.splitlines()[0]}")
        return False
    second = "flint-extra1" in out.splitlines()[-1]
    if second and not allowed_extra:
        note("Flint runs from the other stick")
    return second


# --- After setup --------------------------------------------------------------------------------------

def check_finished(user, zone, size, machine_id):
    """HO-16: an ordinary Flint, and nothing left of setup or the public key."""
    vm.wait_desktop()
    out = guest(f"""
bad() {{ echo "BAD: $*"; }}
for i in $(seq 600); do
    grep -qx phase=done /var/lib/flint/handover/state && break
    systemctl is-failed --quiet flint-handover-finish.service && break
    sleep 1
done
grep -qx phase=done /var/lib/flint/handover/state \\
    || {{ bad "tidying up didn't finish"; journalctl -b -u flint-handover-finish --no-pager | tail -n 20; }}
systemctl is-enabled --quiet flint-handover-finish.service && bad "handover-finish is still switched on"
[ ! -e /var/lib/flint/handover/active ] || bad "setup's marker is still there"
getent passwd flint-setup > /dev/null && bad "the account flint-setup is still there"
[ ! -e /etc/flint/factory.key ] || bad "the public key is still in /etc/flint"
ls /etc/dracut.conf.d/90-flint-factory-key.conf 2> /dev/null && bad "dracut would add the public key again"
for image in /boot/initrd.img-*; do
    list=$(lsinitrd "$image" | grep -E 'factory\\.key|luks-finish') && bad "$image still has: $list"
done
ls /boot/*.bak /boot/*.old 2> /dev/null && bad "old start-up files are left"
grep -nE 'flint-setup|flint-proof|rd\\.luks\\.key' /boot/grub/grub.cfg && bad "setup's entries are still in the menu"
grub-editenv /boot/grub/grubenv list | grep -E 'saved_entry|next_entry' && bad "the menu has a saved choice"
grep -oE 'flint\\.(proof|setup)=[^ ]*|rd\\.luks\\.key=[^ ]*' /proc/cmdline && bad "this start had setup's options"
[ "$(cat /etc/machine-id)" != {machine_id} ] || bad "the machine ID is the one from setup"
[ "$(ls -A /var/lib/systemd/coredump 2> /dev/null)" = "" ] || bad "there are crash dumps"
ls /etc/systemd/*.conf.d/60-flint-setup.conf 2> /dev/null && bad "setup's log settings are still there"
systemctl restart systemd-journal-flush.service
[ "$(journalctl -q --list-boots 2> /dev/null | wc -l)" = 1 ] || bad "the log has starts from during setup"
loginctl list-sessions --no-legend | grep -qw {user} || bad "{user} isn't signed in"
[ "$(cat /var/lib/flint/user)" = {user} ] || bad "the account isn't on record"
id -nG {user} | grep -qw sudo || bad "{user} has no admin rights"
[ "$(readlink -f /etc/localtime)" = /usr/share/zoneinfo/{zone} ] || bad "the time zone is $(readlink /etc/localtime)"
# The whole stick is usable from the first desktop, without reading or wiping the
# rest of it first (decision D1): nothing to wait for.
used() {{ btrfs filesystem show --raw / | awk '$1 == "devid" {{print $4}}'; }}
[ "$(cat /var/lib/flint/tail-state)" = clean ] || bad "the rest of the stick counts as $(cat /var/lib/flint/tail-state)"
systemctl is-enabled --quiet flint-grow.service && bad "flint-grow is switched on though the whole stick is in use"
[ "$(used)" -gt "{(size - 4) * GiB}" ] || bad "the file system has only $(used) bytes of a {size} GiB stick"
disk=$(/usr/lib/flint/own-disk)
sgdisk --verify "$disk" | grep -q 'No problems found' || bad "the partition table has problems"
btrfs scrub start -B / | grep -iE '^Error summary: *no errors found' || bad "the file check found errors"
for unit in sddm NetworkManager; do systemctl is-active --quiet $unit || bad "$unit doesn't run"; done
systemctl --failed --no-legend --plain
for u in $(systemctl --failed --plain --no-legend | awk '{{print $1}}'); do
    echo "--- why $u failed:"; journalctl -q -b -u "$u" -o short-monotonic --no-pager | tail -n 20
done
""", timeout=2100)
    for line in out.splitlines():
        if line.startswith("BAD: "):
            note(line[5:])
    vm.python("""
hdr = fl.header(fl.device())
kdfs = [s['kdf'] for s in hdr['keyslots'].values()]
wanted = fl.params()
memory = int(wanted[wanted.index('--pbkdf-memory') + 1])
assert len(kdfs) == 1 and kdfs[0]['type'] == 'argon2id' and kdfs[0]['memory'] == memory, f'keyslots: {kdfs}'
assert not hdr['config'].get('requirements'), f"left over: {hdr['config']['requirements']}"
ks = fl.read_keyslots()
assert ks and not fl.keyslots_match(ks, fl.device(), hdr), f'keyslots.json: {ks}'
with open('/proc/self/mounts') as f: assert ' / btrfs ' in f.read()
""", timeout=300)
