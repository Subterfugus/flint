#!/usr/bin/env python3
# smoke-timeout: 7200
# smoke-stage: 2 first setup on a stick as fresh as a release image (20 to 40 minutes per mode)
"""Runs on the BUILD PC, after the VM has stopped; starts its own VMs (20 to 40
minutes per mode, and up to 25 GiB of temporary files in out/vm).

The whole of first setup on a stick in the state of a release image, done
through the engine as the setup screens do it, with the password typed at the
real prompt (first-boot-handover.md; tests HO-0 to HO-9, HO-12, HO-16):

  every mode   setup starts instead of the desktop; language, keyboard, password
               check, re-encryption, growing, account, restart into the desktop;
               then nothing of setup or the public key is left, and nothing
               personal can be found with the old, public encryption key
  uefi-sb      64 GiB, German keyboard; three wrong passwords at the check
  uefi         32 GiB; power cuts and a restart in every part of setup
  bios         256 GiB; the engine crashes after the typed password has expired

How long each part took is in setup-times.txt in the results folder. For the
long runs before a release (HO-2, HO-3): FLINT_SETUP_CUTS=10 and
FLINT_SETUP_RESTARTS=10 in the environment (about two hours more)."""
import os
import random
import sys
import time

sys.path.insert(0, os.path.join(os.environ["FLINT_DIR"], "tools", "test", "lib"))
import setup_vm as sv
import unlock_vm as vm
from setup_vm import ask, look, wait_for
from unlock_vm import MODE, VMError, guest, note, vmctl

PASSWORD = "lazy yodel 58 zebra"            # y and z are swapped on German keyboards
USER, FULL_NAME, ZONE = "quillon", "Quillon Vexwright", "Pacific/Chatham"
ANSWERS = {"full_name": FULL_NAME, "user_name": USER, "timezone": ZONE, "look": "light",
           "country": "DE", "text_size": "large", "high_contrast": True}
READER = MODE == "uefi"                     # the screen reader in one mode only: it talks
if READER:
    ANSWERS["screen_reader"] = True
CANARY = "CANARY-" + "".join(random.choices("abcdefghjkmnpqrstuvwxyz", k=24))
SIZE = {"uefi-sb": 64, "uefi": 32, "bios": 256}[MODE]
GERMAN = MODE == "uefi-sb"
CUTS = int(os.environ.get("FLINT_SETUP_CUTS", "2"))
RESTARTS = int(os.environ.get("FLINT_SETUP_RESTARTS", "1"))
seed = int(os.environ.get("FLINT_SETUP_SEED", "0")) or random.randrange(1, 10**6)
random.seed(seed)
print(f"FLINT_SETUP_SEED={seed} repeats the same moments", flush=True)

keys = vm.us_keys(PASSWORD.translate(str.maketrans("yz", "zy")) if GERMAN else PASSWORD)
image = ""


def cut(where, boot=None):
    """Pull the plug, and start again. Returns the ID of the start that ended
    (`boot`, when the system may be ending by itself and not answer any more)."""
    boot = boot or sv.boot_id()
    print(f"-- power cut: {where}", flush=True)
    sv.power_cut()
    sv.start(image, keep=True)
    return boot


def personal():
    """As the screens: the answers are only in memory, so after each start again."""
    problem = ask("SetPersonal", "a{sv}", ANSWERS)
    if problem:
        note(f"SetPersonal: {problem}")


def first_start():
    """HO-12: setup instead of the desktop, whatever the default is."""
    sv.start(image)
    sv.vmctl.agent_wait(MODE, 240)
    now = sv.wait_engine("the first start")
    if now["Phase"] != "factory" or now["UnlockedBy"] != "key" or now["DiskSize"] != SIZE * sv.GiB:
        note(f"the first start: {now}")
    guest("""systemctl is-active flint-setup.target
for unit in sddm NetworkManager graphical.target; do
    ! systemctl is-active --quiet $unit || { echo "$unit runs during setup"; exit 1; }
done
for i in $(seq 30); do
    grub-editenv /boot/grub/grubenv list | grep -q flint_tries= || exit 0
    sleep 1
done
echo "a start into setup counts as failed"; exit 1""", timeout=60)
    for user in ("nobody", "systemd-network"):
        if not ask("SetLocale", "s", "de_DE.UTF-8", user=user):
            note(f"the account {user} may use the setup engine")
    for method, signature, args, wanted in (
            ("SetLocale", "s", ["xx_XX.UTF-8"], "BadValue: locale"),
            ("SetKeyboard", "ss", ["ru", ""], "BadValue: keyboard-latin"),
            ("PrepareCheck", "ay", [PASSWORD], "WrongPhase: factory"),
            ("Finish", "", [], "WrongPhase: factory")):
        problem = ask(method, signature, *args)
        if problem != wanted:
            note(f"{method} {args}: '{problem}', not '{wanted}'")
    # What was written while the key was public, to find again at the end (or not).
    guest(f"printf %s {CANARY} > /var/lib/flint/canary; sync")
    # Everything that is needed to read the stick's old state later.
    public = guest(r"""set -e
map=$(findmnt -n -v -o SOURCE --mountpoint /)
cd "$(mktemp -d -p /run)"
cryptsetup luksDump --batch-mode --dump-volume-key --volume-key-file key \
    --key-file /etc/flint/factory.key "$(/usr/lib/flint/own-disk --part 4 --ignore-boot)" > /dev/null
table=$(dmsetup table "$map")
set -- $table
echo "$1 $2 $3 $4 $(od -An -v -tx1 key | tr -d ' \n') $6 $8"
rm key; cat /etc/machine-id""", timeout=90).splitlines()
    return public[-2], public[-1]


def search(public, needles, on_the_stick):
    """HO-0: what can someone read who has the public key and this stick?
    Returns the needles they find. `on_the_stick`: also look at the raw stick."""
    start, size, kind, cipher, key, iv, offset = public.split()
    patterns = "\n".join(needles)
    # (tr: so that empty areas don't count as one endless line.)
    out = guest(f"""set -e
cat > /run/flint-needles <<'FLINT_NEEDLES'
{patterns}
FLINT_NEEDLES
part=$(readlink -f "$(/usr/lib/flint/own-disk --part 4 --ignore-boot)")
disk=$(readlink -f "$(/usr/lib/flint/own-disk --ignore-boot)")
echo "{start} {size} {kind} {cipher} {key} {iv} $part {offset} 1 sector_size:4096" \\
    | dmsetup create --readonly flint-old-key
trap 'dmsetup remove --retry flint-old-key' EXIT
echo "== old key"
tr '\\0' '\\n' < /dev/mapper/flint-old-key | grep -a -o -h -F -f /run/flint-needles | sort | uniq -c || true
if [ {int(on_the_stick)} = 1 ]; then
    echo "== raw"
    head -c {16 * sv.GiB} "$disk" | tr '\\0' '\\n' | grep -a -o -h -F -f /run/flint-needles | sort | uniq -c || true
fi
rm /run/flint-needles""", timeout=1800)
    return {n for n in needles if n in out}


def check_start_options():
    """HO-4: the one-time start for the check, and only that one."""
    guest("""for option in flint.proof=handover tries=0; do
    grep -q "$option" /proc/cmdline || { echo "the check start lacks $option"; exit 1; }
done
! grep -q 'rd.luks.key=' /proc/cmdline || { echo "the check start had the public key"; exit 1; }
! grub-editenv /boot/grub/grubenv list | grep next_entry=. || { echo "the next start would be a check, too"; exit 1; }""")


def three_wrong_passwords(boot):
    """HO-5, since 2026-12-13: wrong passwords at setup's check. The box comes back
    after every one, with "not right" under it, and the PC never restarts by itself
    (on a real PC a restart lands wherever the firmware starts, usually not the
    stick). Turning it off and on goes back to setup, nothing lost, "Try again"
    works. Written 2026-12-13 for the next round with VMs: not run yet."""
    if vm.wait_up(boot, 40):
        note("the check start didn't ask for a password")
        return boot
    starts = sv.firmware_starts()
    for number in (1, 2, 3, 4):
        vm.keys(vm.us_keys(f"plonk vortex {number}"))
        time.sleep(2)               # (the box goes away as soon as Enter is pressed)
        end = time.monotonic() + 30 * vm.SLOW
        while time.monotonic() < end and not vm.prompt_shown():
            time.sleep(1)
        vm.screenshot(f"check-after-{number}-wrong")
        if sv.firmware_starts() != starts:
            note(f"the check start restarted the PC after wrong password {number}")
            break
        if not vm.prompt_shown():
            note(f"no password box after wrong password {number}")
    # The way back to setup: off and on (the box says so after the third).
    vmctl.qmp(MODE, "system_reset", {})
    if not vm.wait_up(boot, 180):
        raise VMError("no start after turning the PC off and on at the check")
    now = sv.wait_engine("after wrong passwords and off and on")
    if now["Phase"] != "proof-failed" or now["UnlockedBy"] != "key":
        note(f"after wrong passwords and off and on: {now}")
    # Now the old key still reads everything, so this also proves the search.
    found = search(public, [CANARY, PASSWORD, "plonk vortex"], on_the_stick=True)
    if CANARY not in found:
        note("the search with the public key finds nothing at all: it proves nothing")
    if found - {CANARY}:
        note("a typed password is on the stick")
    boot = sv.boot_id()
    problem = ask("RetryCheck")
    if problem:
        raise VMError(f"RetryCheck: {problem}")
    return sv.wait_gone(boot, 300, "trying the check again")


def cut_between_the_ids():
    """The worst moment while the stick gets its own IDs: the encrypted partition
    has its new one, and the menu still names the old one. The first start waits
    in vain and restarts by itself, the second one must work."""
    boot = guest("""set -e
f=/usr/lib/flint/setup_steps.py
cp -a $f $f.orig
sed -i 's|^\\( *\\)fl.rename_file(cfg + ".flint-ids", cfg)$|\\1open("/proc/sysrq-trigger", "w").write("b")|' $f
! cmp -s $f $f.orig
sync
systemctl restart flint-setupd.service
cat /proc/sys/kernel/random/boot_id""").splitlines()[-1]
    sv.wait_engine("after restarting the engine")
    begun = time.monotonic()
    problem = ask("PrepareCheck", "ay", PASSWORD)
    if problem:
        raise VMError(f"PrepareCheck: {problem}")
    if not vm.wait_up(boot, 1200):
        raise VMError("a cut between the two IDs: the stick doesn't start again")
    print(f"-- cut between the two IDs: setup is back after {time.monotonic() - begun:.0f} s", flush=True)
    now = sv.wait_engine("after a cut between the two IDs")
    if now["Phase"] != "preparing":
        note(f"after a cut between the two IDs: {now}")
    print(guest("""set -e
grep -c 'rd.luks.uuid=${flint_id}' /boot/grub/grub.cfg
mv /usr/lib/flint/setup_steps.py.orig /usr/lib/flint/setup_steps.py
systemctl restart flint-setupd.service"""))
    sv.wait_engine("after restarting the engine")


def to_the_check():
    if GERMAN:
        sv.choose("de_DE.UTF-8", "de", "")
    else:
        sv.choose("en_US.UTF-8", "us,ru", ",")
    if MODE == "uefi":
        # Cut while the start-up files are made. The password is in memory only,
        # so it has to be chosen again.
        problem = ask("PrepareCheck", "ay", PASSWORD)
        if problem:
            raise VMError(f"PrepareCheck: {problem}")
        wait_for(lambda p: p["LastProgress"][0] == "start-files", 300, "preparing")
        time.sleep(random.uniform(0, 20))
        boot = cut("while preparing the check")
        if vm.wait_up(boot, 60):
            now = sv.wait_engine("after a cut while preparing")
            if now["Phase"] not in ("preparing", "proof-failed"):
                note(f"after a cut while preparing: {now}")
        else:
            # It was already about to restart into the check.
            sv.type_password("cut-while-preparing", boot, keys)
            return None
    else:
        cut_between_the_ids()
    boot = sv.check_password(PASSWORD)
    return three_wrong_passwords(boot) if GERMAN else boot


STAGES = ("removing-key", "securing", "securing-end", "checking", "testing-stick", "growing")


def reached(stage, fraction=0.0):
    """Is the engine at this point of securing, or already past it?"""
    def look_at(p):
        now, done, _ = p["LastProgress"]
        if p["Phase"] in ("grown", "configured"):
            return True
        if p["Job"] != "secure" or now not in STAGES:
            return False
        return STAGES.index(now) > STAGES.index(stage) or (now == stage and done >= fraction) \
            or (now == stage and fraction == 0.0)
    return look_at


def interrupted():
    """HO-2, HO-3, HO-8: cuts and restarts from the first removed key to the end
    of growing. After each, the password typed at the prompt goes on with it."""
    moments = [("removing-key", 0.0, "cut")]
    marks = sorted(random.uniform(0.02, 0.95) for _ in range(CUTS + RESTARTS))
    restarts = set(random.sample(range(CUTS + RESTARTS), RESTARTS))
    moments += [("securing", m, "restart" if i in restarts else "cut") for i, m in enumerate(marks)]
    moments += [("securing-end", 0.0, "cut"), ("testing-stick", 0.0, "cut"), ("growing", 0.0, "cut")]
    done = 0
    for number, (stage, fraction, how) in enumerate(moments, 1):
        now = wait_for(reached(stage, fraction), 3600, f"waiting for {stage}")
        if now["Phase"] in ("grown", "configured"):
            print(f"{stage}: over before it could be interrupted")
            continue
        done += 1
        if how == "cut":
            time.sleep(random.uniform(0, 0.5))
            boot = cut(f"{stage} {now['LastProgress'][1]:.2f}")
        else:
            boot, starts, begun = sv.boot_id(), sv.firmware_starts(), time.monotonic()
            print(f"-- restart: {stage} {now['LastProgress'][1]:.2f}", flush=True)
            try:
                problem = ask("Restart", patience=15)
            except VMError:
                problem = ""        # it restarted before the answer came back
            if problem:
                note(f"Restart: {problem}")
            while sv.firmware_starts() == starts and time.monotonic() - begun < 300:
                time.sleep(0.5)
            took = time.monotonic() - begun
            print(f"the restart took {took:.0f} s")
            if took > 60:
                vm.screenshot(f"restart-{number}-slow")
                note(f"a restart while securing took {took:.0f} s")
        sv.type_password(f"interrupted-{number}", boot, keys)
        after = sv.wait_engine("after an interruption")
        if after["UnlockedBy"] != "password" or after["NeedsPassphrase"]:
            note(f"after an interruption: {after}")
        print(guest("journalctl -b --no-pager -o cat | grep -E 'luks-finish:|^setup: |journal' | head -n 8 || true"))
    return done


def crash():
    """HO-7: the typed password has expired in the kernel, the engine ends:
    then the screens ask for it once more."""
    guest("""for i in $(seq 100); do
    systemd-run --quiet --wait --property=KeyringMode=shared keyctl search @u user cryptsetup || exit 0
    sleep 2
done
echo "the kernel still has the typed password after 200 s"; exit 1""", timeout=300)
    guest("systemctl kill --signal=KILL flint-setupd.service")
    time.sleep(5)
    now = wait_for(lambda p: p["NeedsPassphrase"], 60, "asking for the password once more")
    if now["PersonalGiven"]:
        note("the answers survived a crash, so they were written down somewhere")
    problem = ask("Finish")
    if not problem.startswith("NotReady"):
        note(f"Finish without the password: '{problem}'")
    if ask("SupplyPassphrase", "ay", "not this one", wait=120) != "wrong":
        note("a wrong password was accepted")
    problem = ask("SupplyPassphrase", "ay", PASSWORD, wait=120)
    if problem or look()["NeedsPassphrase"]:
        note(f"SupplyPassphrase: '{problem}'")


def finish():
    personal()
    boot = sv.boot_id()
    problem = ask("Finish")
    if problem:
        raise VMError(f"Finish: {problem}")
    if MODE == "uefi":
        wait_for(lambda p: p["LastProgress"][0] in ("account", "finishing"), 60, "finishing")
        time.sleep(random.uniform(0, 4))
        sv.type_password("cut-while-finishing", cut("while making the account", boot), keys)
        boot = sv.boot_id()
        # (The test agent answers before this start has reached its target.)
        if guest("readlink /run/systemd/generator.early/default.target || true", timeout=20) == "":
            return None             # setup was already over: this is the desktop
        try:
            now = sv.wait_engine("after a cut while finishing", seconds=60)
        except VMError:
            now = None              # it has finished by itself and is restarting
        # (With the account made, the engine does the rest by itself.)
        if now and now["Phase"] == "grown":
            personal()
            problem = ask("Finish")
            if problem:
                raise VMError(f"Finish after a cut: {problem}")
    return sv.wait_gone(boot, 900, "finishing (with the start-up files made again)")


try:
    image = sv.factory_image(SIZE)
    public, machine_id = first_start()
    begun = time.monotonic()
    boot = to_the_check()
    if boot:
        sv.type_password("check", boot, keys)
        check_start_options()
    now = sv.wait_engine("after the check")
    if now["UnlockedBy"] != "password" or now["NeedsPassphrase"]:
        note(f"after the right password: {now}")
    personal()
    if MODE == "uefi":
        if interrupted() < 3:
            note("setup was too quick to be interrupted three times")
    now = wait_for(lambda p: p["Phase"] == "grown" and not p["Job"], 7200, "securing and growing")
    if now["TailState"] != "unread":
        note(f"a new stick counts as '{now['TailState']}'")
    if MODE == "bios":
        crash()
    boot = finish()
    if boot:
        sv.type_password("desktop", boot, keys)
    print(f"setup took {(time.monotonic() - begun) / 60:.0f} minutes")
    sv.check_finished(USER, ZONE, SIZE, machine_id)
    vm.screenshot("after-setup")
    guest(f"""sudo -u {USER} tee /home/{USER}/canary > /dev/null <<< PRIVATE-{CANARY}; sync
grep -q '^LANG={'de_DE' if GERMAN else 'en_US'}' /home/{USER}/.config/plasma-localerc
grep -q '^LayoutList={'de' if GERMAN else 'us,ru'}$' /home/{USER}/.config/kxkbrc
grep -q '^font=Noto Sans,13,' /home/{USER}/.config/kdeglobals
grep -qx 'high_contrast=yes' /var/lib/flint/first-login/{USER}.conf
{"grep -qx 'Enabled=true' /home/" + USER + "/.config/kaccessrc" if READER else
 "! grep -qs 'Enabled=true' /home/" + USER + "/.config/kaccessrc"}
! grep -rqsF {CANARY} /var/log""")
    # The file from the first start is still there, but the old key must not
    # read it any more.
    guest(f"grep -qx {CANARY} /var/lib/flint/canary")
    found = search(public, [CANARY, PASSWORD, USER, FULL_NAME], on_the_stick=True)
    if found:
        note(f"readable without the password: {', '.join(sorted(found))}")
    # The start-up files were made again without the public key: do they work?
    sv.type_password("last", vm.restart(), keys)
    vm.wait_desktop()
    with open(os.path.join(vm.RESULTS, "setup-times.txt"), "w", encoding="utf-8") as f:
        for stage, (first, last) in sv.times.items():
            f.write(f"{stage:16} {last - first:6.0f} s\n")
except (VMError, ValueError, IndexError, KeyError, TypeError, OSError) as e:
    vm.screenshot("setup-stopped")
    note(f"{type(e).__name__}: {e}")
finally:
    sv.clean_up()
vm.finish("set up a fresh stick at the real prompt"
          + {"uefi-sb": ", after three wrong passwords", "uefi": ", with power cuts and a restart on the way",
             "bios": ", with a crash of the engine"}[MODE]
          + "; nothing readable with the public key, nothing left of setup")
