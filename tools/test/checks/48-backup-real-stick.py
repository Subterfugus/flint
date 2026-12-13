#!/usr/bin/python3
# smoke-timeout: 7200
# smoke-stage: 2 needs a 40 GB spare stick (--disk spare.img:usb); run alone
"""Back up Flint as its window uses it (package flint-backup; docs/design/backup.md
§5, §8, §12; tests BK-1 without the start, BK-7, BK-8, BK-9): the running stick is
backed up to a second USB stick, through org.flint.Backup1. Only with a big
enough extra disk of the kind "usb":

    truncate -s 40G out/test-disks/spare.img
    tools/test/smoke.py --disk out/test-disks/spare.img:usb --disk host.img:nvme

(QEMU throws away what is written to it.) It looks at
  - which sticks are offered: never this PC's own disks, never Flint's own stick
  - what is refused: an unknown stick, one that's in use, a made-up or old answer
    to "Erase it?", a wrong password
  - a first backup and an update, with this stick's real system
The stick isn't switched off at the end (udisks is stopped meanwhile), so that
the checks after this one still see it. 49 tests that, and starting from it."""
import os
import subprocess
import sys
import traceback

sys.path[:0] = ["/usr/lib/flint", os.path.join(os.environ["FLINT_REPO"], "tools/test/lib")]
import backup_client as client
import flint_backup as fb
import flint_luks as fl
import flint_rescue as rescue
import flint_sticks as fs
import password_change as pc

PASSWORD = b"quiet harbor 52 lantern"
FACTORY = "/etc/flint/factory.key"
problems = []


def done(status, text):
    print(text[:300])
    sys.exit(status)


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


def sh(*args):
    subprocess.run(args, check=True, capture_output=True, text=True)


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def expect(code, what, method, *args):
    try:
        client.job(method, *args, seconds=300)
        note(f"{what}: not refused")
    except client.Failed as e:
        if e.code != code:
            note(f"{what}: {e}, not {code}")


def extra_disks():
    """{kernel name: kind} of the disks attached with --disk."""
    kinds = os.environ.get("FLINT_EXTRA_DISKS", "").split()
    out = subprocess.run(["lsblk", "-d", "-n", "-r", "-o", "NAME,SERIAL"], capture_output=True, text=True,
                         check=True).stdout
    found = {}
    for line in out.splitlines():
        name, _, serial = line.partition(" ")
        if serial.startswith("flint-extra"):
            found[name] = kinds[int(serial[len("flint-extra"):]) - 1]
    return found


def prepare(dev, factory):
    """What first setup leaves: a password (lib/unlock_vm.py does the same)."""
    if fl.slots(fl.header(dev)) != [0]:
        raise RuntimeError("the stick has unexpected keyslots; did another check not tidy up?")
    fl.add_slot(dev, 1, PASSWORD, factory, 0)
    ks = fl.new_keyslots(fl.luks_uuid(dev), 1)
    ks["pairing"] = [0]
    fl.write_keyslots(ks)


def restore(dev, factory):
    for pair in fb.Pair.all():
        client.job("Forget", pair.id)
        for end in ("luksheader", "geometry"):
            fl.remove_file(fb.state_file("sticks", f"{pair.id}.{end}"))
    for n in fl.slots(fl.header(dev)):
        if n != 0:
            fl.kill_slot(dev, n, 0, factory)
    for path in (fl.Paths.keyslots, fb.state_file("backup-status.json")):
        fl.remove_file(path)


def choosing(spare, kinds):
    """Which sticks are offered, and what is refused."""
    mine = fs.own()
    offered = {s["id"] for s in client.sticks(wanted=lambda found: any(s["id"] == spare.seq for s in found))}
    if spare.seq not in offered:
        raise RuntimeError("the USB stick isn't offered")
    numbers = {name: read(f"/sys/block/{name}/diskseq") for name in os.listdir("/sys/block")}
    for name, number in numbers.items():
        if number in offered and kinds.get(name) != "usb":
            what = "Flint is running from it" if name == mine.name else kinds.get(name, "not a stick")
            note(f"{name} ({what}) is offered")
    expect("gone", "a stick that isn't there", "Inspect", "999999999", b"", False)
    expect("gone", "Flint's own stick", "Inspect", mine.seq, b"", True)
    expect("gone", "a folder instead of a number", "Inspect", "../" + spare.name, b"", False)
    for name, kind in kinds.items():
        if kind != "usb":
            expect("gone", f"this PC's own disk ({kind})", "Inspect", numbers[name], b"", True)
    # In use: a file system on it is mounted. (The window can close it, with
    # udisks; that is switched off here, so this is the case where closing fails.)
    sh("mkfs.vfat", "-I", "-F", "32", f"/dev/{spare.name}")
    os.makedirs("/run/flint-check-48", exist_ok=True)
    sh("mount", f"/dev/{spare.name}", "/run/flint-check-48")
    try:
        found = client.sticks(wanted=lambda found: any(s["id"] == spare.seq and not s["usable"] for s in found))
        if any(s["usable"] for s in found if s["id"] == spare.seq):
            note("a stick that is open in Files can be chosen")
        expect("in-use", "a stick that is open in Files", "Inspect", spare.seq, b"", True)
    finally:
        sh("umount", "/run/flint-check-48")
        os.rmdir("/run/flint-check-48")
    facts = client.job("Inspect", spare.seq, b"", False)
    if facts["plan"] != "format" or not facts["contents"]:
        note(f"a stick with files on it: {facts}")
    if facts["token"]:
        note("a token to erase a stick, without the password")
    expect("changed", "erasing without a token", "Start", spare.seq, "", PASSWORD)
    facts = client.job("Inspect", spare.seq, PASSWORD, False)
    expect("changed", "a made-up answer", "Start", spare.seq, "format:0:99999999:" + "0" * 64, PASSWORD)
    expect("changed", "an answer to another question", "Start", spare.seq,
           facts["token"].replace("format:", "update:", 1), PASSWORD)
    expect("wrong-password", "a wrong password", "Start", spare.seq, facts["token"], b"not the password")
    expect("need-password", "no password", "Start", spare.seq, facts["token"], b"")
    if fs.Disk(spare.name).layout:
        note("a refused backup changed the stick")


def look_inside(spare):
    """The spare as another PC would see it: with the password alone."""
    disk = fs.Disk(spare.name)
    ident = fb.locked_part(disk)
    with fs.Stick(disk, fs.Job(), "check48", readonly=True) as stick:
        if not stick.unlock(PASSWORD):
            note("the password doesn't open the spare")
            return
        top = stick.mount_top()
        stick.mount_boot()
        stick.mount_esp()
        if read(top + "/@/etc/flint/build-info") != read("/etc/flint/build-info"):
            note("that isn't this Flint on the spare")
        for name in ("etc/fstab", "etc/default/grub.d/20-flint-root.cfg"):
            if fl.luks_uuid(fl.device()) in read(f"{top}/@/{name}"):
                note(f"/{name} on the spare names this stick")
        if "rd.luks.key" in read(stick.boot + "/grub/grub.cfg") or ident not in read(stick.boot + "/grub/grub.cfg"):
            note("the spare's start-up menu isn't its own")
        wrong = rescue.look_at_boot(fs.Job(), stick, top + "/@")
        if wrong:
            note(f"the spare's start-up files: {wrong}")
        if read(top + "/@home/flint-check-48") != read("/home/flint-check-48"):
            note("a new file isn't on the spare")


kinds = extra_disks()
usb = [name for name, kind in kinds.items() if kind == "usb"]
if not usb:
    done(77, "no extra USB stick attached (smoke.py --disk spare.img:usb)")
device = fl.device()
try:
    with open(FACTORY, "rb") as key_file:
        factory_key = key_file.read()
except OSError:
    done(77, "only for dev images (there's no public key)")
target = fs.Disk(usb[0])
needed = fb.space_needed()
if target.size < needed:
    done(77, f"the extra USB stick is too small: {fs.nice_size(target.size)}, needed {fs.nice_size(needed)}")
try:
    sh("systemctl", "mask", "--runtime", "--now", "udisks2.service")
    prepare(device, factory_key)
    choosing(target, kinds)
    for wanted in ("format", "update"):
        with open("/home/flint-check-48", "w", encoding="utf-8") as f:
            f.write(f"before the {wanted}\n")
        facts, result = client.back_up(target.seq, PASSWORD)
        print(f"{wanted}: {facts}\n{result}", flush=True)
        if facts["plan"] != wanted:
            note(f"expected the plan {wanted}, got {facts['plan']} ({facts['kind']})")
        if wanted == "update" and result["bytes"] > 1 << 30:
            note(f"the update sent {fs.nice_size(result['bytes'])}: not only what changed")
        look_inside(target)
    now = client.state()
    if not now["status"]["last_success"] or now["status"]["last_failure"] or len(now["status"]["spares"]) != 1:
        note(f"after two backups the service says {now['status']}")
    if [s["kind"] for s in client.sticks() if s["id"] == target.seq] != ["spare"]:
        note("the spare isn't recognised in the list")
except (client.Failed, fs.Problem, fl.LuksError, OSError, RuntimeError, subprocess.SubprocessError) as e:
    traceback.print_exc()
    note(f"{type(e).__name__}: {e}")
finally:
    try:
        restore(device, factory_key)
    except (client.Failed, fl.LuksError, OSError) as e:
        note(f"tidying up: {e}")
    for path in ("/home/flint-check-48", pc.RECOVERY_FILE):
        fl.remove_file(path)
    subprocess.run(["systemctl", "unmask", "--runtime", "udisks2.service"], capture_output=True, check=False)
    subprocess.run(["systemctl", "start", "udisks2.service"], capture_output=True, check=False)

if problems:
    done(1, f"{len(problems)} problem(s), the first: {problems[0]}")
done(0, "only the USB stick is offered; made-up answers are refused; this system's first backup and an update are right")
