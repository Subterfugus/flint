#!/usr/bin/env python3
# smoke-timeout: 10800
# smoke-stage: 2 starts from a finished spare (about an hour, 40 GB)
"""Runs on the BUILD PC, after the VM has stopped; starts its own VMs (about an
hour; only in "uefi-sb" and "bios" mode; needs about 40 GB of room in out/vm).

A spare stick for real (package flint-backup; docs/design/backup.md §15, tests
BK-1, BK-3, BK-25 to BK-28):
  1. back up to an empty USB stick. It's pulled out in the middle: the PC must
     stay on (flint-unplugd watches only Flint's own stick), and the next try
     must finish the spare. Then the spare switches itself off
  2. start from the spare alone, with the password typed at the real prompt
  3. running from it, with the main stick plugged in: start-up files deleted,
     then both start-up partitions wiped; repaired both times. Copy its files
  4. the repaired main stick starts, and the spare, which was used meanwhile,
     gets a new backup. It's remembered that the spare started well"""
import json
import os
import subprocess
import sys
import time

FLINT_DIR = os.environ["FLINT_DIR"]
sys.path[:0] = [os.path.join(FLINT_DIR, "tools", "test", "lib"),
                os.path.join(FLINT_DIR, "packages", "flint-unplugd", "test")]
import setup_vm as sv
import unlock_vm as vm
import vmstick
from unlock_vm import MODE, VMError, guest, note

PASSWORD = "marble tulip 31 cargo"
MARK = "/home/flint/Documents/for the spare.txt"
OTHER = "other-dev"                 # QEMU's name for the second stick
usb = vmstick.VM()


def client(code, seconds=600):
    """Run Python with the service's client in the VM. It prints its answer last."""
    out = guest("python3 - <<'FLINT_EOF'\nimport json, sys, time\n"
                "sys.path[:0] = ['/run/flint-check-49', '/usr/lib/flint']\n"
                f"import backup_client as c\nPASSWORD = {PASSWORD.encode()!r}\n"
                "def only():\n"
                "    'The number of the one other stick.'\n"
                "    found = c.sticks(60)\n"
                "    assert len(found) == 1, f'expected one other stick: {found}'\n"
                "    return found[0]['id']\n"
                f"{code}\nFLINT_EOF", timeout=seconds)
    return json.loads(out.splitlines()[-1])


def send_client():
    with open(os.path.join(FLINT_DIR, "tools", "test", "lib", "backup_client.py"), encoding="utf-8") as f:
        text = f.read()
    guest(f"mkdir -p /run/flint-check-49\ncat > /run/flint-check-49/backup_client.py <<'FLINT_EOF'\n{text}\nFLINT_EOF")


def started(name):
    """The desktop is up, from one stick, and nothing failed."""
    vm.wait_desktop()
    sv.mine()
    failed = guest("systemctl --failed --no-legend --plain")
    if failed:
        note(f"{name}: {failed.splitlines()[0]}")
        print(guest(WHY_FAILED), flush=True)
    send_client()
    if guest("id -un 1000") != "flint" or not guest(f"cat '{MARK}'"):
        note(f"{name}: the user or their files are missing")


# What the journal says about each failed unit (plymouth-start failed now and then).
WHY_FAILED = """for u in $(systemctl --failed --plain --no-legend | awk '{print $1}'); do
    echo "--- why $u failed:"; journalctl -q -b -u "$u" -o short-monotonic --no-pager | tail -n 20
done
coredumpctl list --no-pager 2>/dev/null | tail -n 5; true"""


def still_on(boot, what):
    """The PC must not switch itself off when the spare goes."""
    time.sleep(12)
    if not sv.pid() or sv.boot_id() != boot:
        raise VMError(f"{what}: the PC switched itself off")
    guest("systemctl is-active flint-unplugd")


def switch_off(name):
    guest("systemd-run --quiet --on-active=1 systemctl poweroff")
    sv.wait_off(240)
    return sv.keep_disk(name)


def first_backup(spare):
    """Step 1."""
    sv.start(sv.IMAGE)
    sv.vmctl.agent_wait(MODE, 300)
    vm.wait_desktop()
    vm.prepare(PASSWORD)
    guest(f"runuser -u flint -- mkdir -p /home/flint/Documents; echo hello > '{MARK}'; chown flint: '{MARK}'; sync")
    started("the main stick")
    boot = sv.boot_id()
    usb.plug(spare, device=OTHER, bootindex=None)
    stage = client("""
stick = only()
facts = c.job('Inspect', stick, PASSWORD, False)
import dbus
c.service().Start(stick, facts['token'], dbus.ByteArray(PASSWORD), signature='ssay')
for _ in range(1800):
    now = c.state()['job']
    if not now['running'] or (now['stage'] == 'copy' and now['done'] > 300 << 20): break
    time.sleep(1)
print(json.dumps([now['stage'], now['running'], now['error']]))""", 2000)
    if stage[0] != "copy" or not stage[1]:
        note(f"the backup never got to copying: {stage}")
    print("pulling the spare out while it's written to", flush=True)
    usb.unplug(OTHER)
    error = client("""
for _ in range(300):
    now = c.state()['job']
    if not now['running']: break
    time.sleep(1)
print(json.dumps((now['error'] or {}).get('code', 'none') if not now['running'] else 'still running'))""")
    if error != "gone":
        note(f"the spare was pulled out, and the backup says '{error}'")
    still_on(boot, "pulling out the spare during a backup")
    guest("! ls /dev/mapper/flint-backup-* 2>/dev/null && ! grep -q /run/flint/backup/ /proc/self/mounts "
          "|| { echo 'the pulled-out spare is still mounted'; exit 1; }")
    usb.plug(spare, device=OTHER, bootindex=None)
    facts, result = client("print(json.dumps(c.back_up(only(), PASSWORD)))", 7300)
    if facts["plan"] != "resume":
        note(f"after the interruption the plan is {facts['plan']} ({facts['kind']})")
    if not result["switched_off"]:
        note("the finished spare didn't switch itself off")
    still_on(boot, "switching off the finished spare")
    usb.unplug(OTHER)
    still_on(boot, "pulling out the finished spare")
    return switch_off("main")


def start_spare(spare):
    """Step 2."""
    sv.start(spare)
    sv.type_password("spare", "", vm.us_keys(PASSWORD))
    started("the spare")
    guest("""for i in $(seq 420); do
    [ -s /var/lib/flint/spare-proven ] && [ ! -e /var/lib/flint/backup/boot-pending ] && break
    sleep 1
done
cat /var/lib/flint/spare-proven
[ ! -e /var/lib/flint/backup/boot-pending ] || { echo "the spare didn't make its own start-up menu"; exit 1; }
/usr/lib/flint/check-grub-cfg /boot/grub/grub.cfg
! grep -E 'flint-undo|rd.luks.key|flint[.]gen=|[.]flint-staging-' /boot/grub/grub.cfg
[ -z "$(ls -d /boot/.flint-staging-* 2>/dev/null)" ]
# The first start used the menu the backup wrote, which names the copy; the
# initramfs has the step that puts that copy in place, and it ran.
grep -q 'flint[.]gen=[0-9]' /proc/cmdline || { echo "the spare's first start didn't use the copied menu"; exit 1; }
lsinitrd "/boot/initrd.img-$(uname -r)" | grep -q 'usr/lib/flint/flint-spare-switch' \
    || { echo "the initramfs has no flint-spare-switch"; exit 1; }
journalctl -b -o cat -u flint-spare.service | grep -q 'copy as a whole' \
    || { echo "flint-spare.service didn't run in the initramfs"; exit 1; }
! journalctl -b -o cat -u flint-spare.service | grep -q 'flint-spare-switch: ' \
    || { journalctl -b -o cat -u flint-spare.service; exit 1; }""", timeout=450)
    if not client("print(json.dumps(c.state()['here']))"):
        note("Flint doesn't know that it runs from a spare")


DAMAGE = """
import subprocess, os
import flint_sticks as fs
found = [d for d, why in fs.candidates() if why is None]
assert len(found) == 1 and found[0].layout and found[0].name != fs.own().name, found
disk = found[0]
def run(*a): subprocess.run(a, check=True)
where = '/run/flint-check-49/other'
os.makedirs(where, exist_ok=True)
"""
DELETE = DAMAGE + """
run('mount', disk.part(2), where)
os.unlink(where + '/EFI/BOOT/BOOTX64.EFI')
run('umount', where)
run('mount', disk.part(3), where)
image = sorted(n for n in os.listdir(where) if n.startswith('initrd.img-'))[-1]
with open(f'{where}/{image}', 'r+b') as f:
    f.seek(1 << 20)
    f.write(b'damaged' * 1000)
os.truncate(where + '/grub/grub.cfg', 100)
run('umount', where)
print('0')"""
WIPE = DAMAGE + """
for n in (2, 3):
    with open(disk.part(n), 'r+b') as f:
        for _ in range(16): f.write(bytes(1 << 20))
        os.fsync(f.fileno())
run('udevadm', 'settle')
print('0')"""


def repair_main(main):
    """Step 3."""
    boot = sv.boot_id()
    usb.plug(main, device=OTHER, bootindex=None)
    answer = client("print(json.dumps(c.job('CheckStick', only(), PASSWORD)))")
    if answer["result"] != "ok":
        note(f"nothing is wrong with the main stick, but: {answer}")
    for name, damage in (("files deleted", DELETE), ("partitions wiped", WIPE)):
        client(damage)
        answer = client("print(json.dumps(c.job('CheckStick', only(), PASSWORD)))")
        if answer["result"] != "repair":
            note(f"{name}: the check says {answer}")
        lost = client("print(json.dumps(c.job('RepairStick', only(), PASSWORD)))", 3700)["lost"]
        if lost:
            note(f"{name}: kernels lost though this stick has them: {lost}")
        answer = client("print(json.dumps(c.job('CheckStick', only(), PASSWORD)))")
        if answer["result"] != "ok":
            note(f"{name}: after the repair the check says {answer}")
    answer = client("print(json.dumps(c.job('CopyFiles', only(), PASSWORD)))", 3700)
    guest(f"cmp '{MARK}' \"{answer['folder']}/Documents/for the spare.txt\" && rm -rf '/root/Rescued files'")
    usb.unplug(OTHER)
    still_on(boot, "pulling out the other stick")
    return switch_off("spare-used")


def main_again(main, spare):
    """Step 4."""
    # (The start after a repair asks for the password, also on a dev image: the
    # spare's programs made its start-up files, without the dev image's key.)
    sv.start(main)
    sv.type_password("main", "", vm.us_keys(PASSWORD))
    started("the repaired main stick")
    guest("""for i in $(seq 420); do [ -e /var/lib/flint/backup/boot-pending ] || break; sleep 1; done
[ ! -e /var/lib/flint/backup/boot-pending ] || { echo "the repaired stick didn't make its own start-up menu"; exit 1; }
/usr/lib/flint/check-grub-cfg /boot/grub/grub.cfg""", timeout=450)
    usb.plug(spare, device=OTHER, bootindex=None)
    facts, result = client("print(json.dumps(c.back_up(only(), PASSWORD)))", 7300)
    print(result)
    if facts["plan"] != "replace" or not facts["used"]:
        note(f"the spare was used, but the plan is {facts['plan']} ({facts['kind']})")
    if not facts.get("proven"):
        note("it isn't remembered that the spare started well")


if MODE not in ("uefi-sb", "bios"):
    print("only run for uefi-sb and bios")
    sys.exit(77)
try:
    if not sv.IMAGE:
        raise VMError("smoke.py didn't say which image to start (FLINT_IMAGE)")
    empty = os.path.join(sv.VMDIR, f"setup-{MODE}-spare.qcow2")
    sv.made.append(empty)
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", empty, "40G"], check=True)
    main_stick = first_backup(empty)
    start_spare(empty)
    used = repair_main(main_stick)
    main_again(main_stick, used)
except (VMError, ValueError, IndexError, KeyError, TypeError, OSError, subprocess.SubprocessError) as e:
    vm.screenshot("spare-stopped")
    note(f"{type(e).__name__}: {e}")
finally:
    sv.clean_up()
vm.finish("a spare made with one interruption starts with the password, repairs the main stick twice and saves its "
          "files; pulling the spare never switches the PC off")
