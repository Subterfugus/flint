#!/usr/bin/python3
# smoke-timeout: 2400
# smoke-stage: 2 a long run of power cuts through first setup (up to 40 minutes)
"""Cuts the power before every single step of first setup's dangerous half:
giving the stick its own IDs and the password, removing the public key,
re-encrypting, and filling the stick (package flint-firstboot, setup_steps.py;
first-boot-handover.md §4, §5; tests HO-2, HO-8, HO-17).

On a small make-believe stick in memory (tools/test/lib/scratch_stick.py), with
the real cryptsetup, sgdisk, partx and btrfs. After every cut: is there still a
way in, would GRUB still find its files, and does setup get to its end?
The same on a whole stick, with real restarts: 14-first-setup.host.py."""
import filecmp
import os
import subprocess
import sys
import threading
import time
import traceback

sys.path.insert(0, os.path.join(os.environ["FLINT_REPO"], "tools", "test", "lib"))
import scratch_stick as ss
from scratch_stick import Cut, FACTORY, GiB, MAPPER, PowerCut, fl, steps

PASSWORD, EARLIER = b"old horse 81 tusk", b"something else 9"
SIZE = 6 * GiB
stick = ss.Stick()
problems = []


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


def opens(key):
    done = ss.real_run(["cryptsetup", "open", "--test-passphrase", "--key-file", fl.Secret(key), stick.part(4)],
                       timeout=600, ok=(0, 1, 2))
    return done.returncode == 0


def every_cut(what, saved, work, look):
    """work() with the power cut before its 1st, 2nd, 3rd... action."""
    number = 0
    while True:
        number += 1
        stick.load(saved)
        stick.plug_in()
        Cut.at, Cut.count = number, 0
        try:
            work()
        except PowerCut:
            where = f"{what}, cut before action {number} ({Cut.last})"
        else:
            Cut.at = None
            look(f"{what}, not cut", "")
            print(f"{what}: cut before each of {number - 1} actions", flush=True)
            return
        Cut.at = None
        stick.power_off()
        stick.plug_in()
        try:
            look(where, Cut.last)
        except (fl.LuksError, steps.StepError, steps.Damaged, OSError, ValueError) as e:
            note(f"{where}: {type(e).__name__}: {e}")
        if number > 200:
            raise ValueError(f"{what} doesn't come to an end")


# --- The password and the IDs (phase A) -------------------------------------------------------

def prepare(password=PASSWORD):
    state = stick.state()
    if state.phase == "proof-pending":          # as flint-setupd does after a start with the key
        state.set(phase="proof-failed")
    steps.prepare_check(state, password, ss.no_progress)


def look_prepared(where, action):
    steps.unmount_boot()        # (after a run that wasn't cut, setup still has it open)
    if not opens(FACTORY):
        note(f"{where}: the public key doesn't open the stick any more, and nobody knows a password")
    why = stick.start_fails()
    if action == "rename grub.cfg":
        # The one known gap: between the encrypted partition's new ID and the
        # swapped menu. If this start works after all, so much the better.
        print(f"{where}: {why or 'it would even start'} (known; write Flint to the stick again)")
    elif why:
        note(f"{where}: the next start fails: {why}")
    prepare()
    steps.unmount_boot()
    state = stick.state()
    why = stick.start_fails()
    if why:
        note(f"{where}, then done again: {why}")
    if state.phase != "proof-pending" or state.get("ids_done") != "yes":
        note(f"{where}, then done again: phase {state.phase}, IDs {state.get('ids_done')}")
    if fl.luks_uuid(stick.part(4)) in (ss.LUKS_OLD, "") \
            or steps.file_system_id(stick.part(3)) in (ss.BOOT_OLD, ""):
        note(f"{where}, then done again: the stick still has an old ID")
    if fl.slots(fl.header(stick.part(4))) != [0, 1] or not opens(PASSWORD) or opens(EARLIER):
        note(f"{where}, then done again: the keyslots are wrong")


# --- From the password that works to a full stick (phases P, S, G) --------------------------------------

def secure_and_grow():
    stick.unlock(PASSWORD)
    state = stick.state()
    if state.phase == "proof-ok":
        steps.remove_factory_key(state, PASSWORD, ss.no_progress)
    if state.phase in ("factory-slot-removed", "reencrypting"):
        steps.secure(state, PASSWORD, ss.no_progress)
    if state.phase == "reencrypted":
        steps.grow(state, PASSWORD, ss.no_progress)


def look_grown(where, action):
    if not opens(PASSWORD):
        # As at the prompt: luks-finish runs before it.
        ss.sh(steps.LIB + "/luks-finish", "finish", stick.part(4), ok=(0, 1))
        if not opens(PASSWORD):
            note(f"{where}: LOCKED OUT")
            return
    if action:
        secure_and_grow()
    state = stick.state()
    hdr = fl.header(stick.part(4))
    if state.phase != "grown":
        note(f"{where}: ends in phase {state.phase}")
    if opens(FACTORY) or len(fl.slots(hdr)) != 1 or steps.in_progress(hdr):
        note(f"{where}: the public key still opens the stick, or something is left over")
    if steps.data_digest(hdr)["salt"] == state.get("vk_digest"):
        note(f"{where}: the data is still under the public key")
    if not filecmp.cmp(ss.TOP + "/root/file", stick.etc + "/file", shallow=False):
        note(f"{where}: a file changed")
    mapped = steps.device_bytes(MAPPER)
    offset = int(hdr["segments"]["0"]["offset"])
    if mapped != steps.device_bytes(stick.part(4)) - offset or mapped < SIZE - GiB:
        note(f"{where}: the encrypted area has {mapped} bytes")
    if state.get("tail_state") != "blank" or steps.btrfs_bytes() // 4096 != mapped // 4096:
        note(f"{where}: tail '{state.get('tail_state')}', btrfs uses {steps.btrfs_bytes()} of {mapped} bytes")
    report = ss.sh("sgdisk", "--verify", stick.loop)
    if "No problems found" not in report:
        note(f"{where}: sgdisk: {report.strip()}")
    start, _, guid = steps.partition_facts(stick.loop, 4)
    if start % 2048 or guid != state.get("guid_p4"):
        note(f"{where}: partition 4 is misplaced or has another ID")
    with open(steps.FSTAB, encoding="utf-8") as f:
        table = f.read()
    for number in (2, 3):
        if "PARTUUID=" + steps.partition_facts(stick.loop, number)[2] not in table:
            note(f"{where}: fstab doesn't name partition {number}")


def stopped_in_the_middle():
    """Re-encryption stopped again and again by a shutdown, at other moments."""
    stick.load("proof-ok")
    stops = 0
    for delay in (0.03, 0.06, 0.1, 0.15, 0.2, 0.3, 0.4, 0.6):
        stick.plug_in()
        over = threading.Event()
        timer = threading.Thread()

        def stop(wait, over=over):
            """`wait` seconds after cryptsetup has really started. Again and again:
            a signal in its first moments is forgotten."""
            what = f"^cryptsetup reencrypt .*{stick.part(4)}$"
            while not over.is_set():
                if subprocess.run(["pgrep", "-f", what], capture_output=True, check=False).returncode == 0:
                    over.wait(wait)
                    while not over.is_set():
                        subprocess.run(["pkill", "-TERM", "-f", what], check=False)
                        time.sleep(0.005)
                time.sleep(0.005)

        def reencrypt(*args, wait=delay):
            nonlocal timer
            timer = threading.Thread(target=stop, args=(wait,))
            timer.start()
            ss.real_reencrypt(*args)
        steps.reencrypt = reencrypt
        try:
            secure_and_grow()
            break
        except steps.StepError as e:
            stops += 1
            print(f"stopped after {delay} s: {e}", flush=True)
            if not opens(PASSWORD):
                note(f"stopped after {delay} s of re-encryption: LOCKED OUT")
                return
        finally:
            over.set()
            if timer.ident:
                timer.join()
            steps.reencrypt = stick.reencrypt
        stick.power_off()
    else:
        stick.plug_in()
        secure_and_grow()
    print(f"re-encryption was stopped {stops} times")
    if not stops:
        note("re-encryption was never stopped, so this wasn't tested")
    look_grown("re-encryption stopped in the middle", "")
    if stops and stick.state().number("interruptions") < 1:
        note("the interruptions weren't counted, so the files weren't checked")


def cut_in_the_first_seconds():
    """A keyslot with a new key that no data uses yet: what a cut in the first
    seconds of re-encryption leaves. It must not be taken for "done"."""
    stick.load("proof-ok")
    stick.plug_in()
    stick.unlock(PASSWORD)
    state = stick.state()
    steps.remove_factory_key(state, PASSWORD, ss.no_progress)
    state.set(vk_digest=steps.data_digest(fl.header(stick.part(4)))["salt"], phase="reencrypting")
    with open(ss.TOP + "/volume-key", "wb") as f:
        f.write(os.urandom(64))
    ss.real_run(["cryptsetup", "luksAddKey", "--batch-mode", "--unbound", "--key-size", "512",
                 "--volume-key-file", ss.TOP + "/volume-key", *ss.CHEAP.split(),
                 stick.part(4), fl.Secret(PASSWORD)], timeout=600)
    if len(steps.unused_slots(fl.header(stick.part(4)))) != 1:
        note("the keyslot without data isn't recognised")
    stick.power_off()
    stick.plug_in()
    secure_and_grow()
    look_grown("cut in the first seconds of re-encryption", "")


try:
    ss.open_scratch()
    stick.make(24, 256 * ss.MiB, file_system=False)
    # A password of an earlier try is already there: it must disappear.
    stick.plug_in()
    fl.add_slot(stick.part(4), 3, EARLIER, FACTORY, 0)
    stick.power_off()
    stick.save("fresh")
    every_cut("check the password", "fresh", prepare, look_prepared)
    stick.power_off()

    stick.make(160, SIZE)
    stick.plug_in()
    prepare()
    stick.state().set(phase="proof-ok")
    stick.power_off()
    stick.save("proof-ok")
    every_cut("secure and grow", "proof-ok", secure_and_grow, look_grown)
    stopped_in_the_middle()
    stick.power_off()
    cut_in_the_first_seconds()
except (fl.LuksError, steps.StepError, steps.Damaged, OSError, ValueError) as e:
    traceback.print_exc()
    note(f"stopped: {type(e).__name__}: {e}")
finally:
    ss.close_scratch()

if problems:
    print(f"{len(problems)} problem(s), the first: {problems[0]}"[:300])
    sys.exit(1)
print("power cut before every single step: always a way in, and setup always reaches its end")
