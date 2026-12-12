#!/usr/bin/python3
# smoke-timeout: 900
"""First setup on sticks that aren't as they should be (package flint-firstboot;
first-boot-handover.md §4.4 S3a, §4.5, §4.8; tests HO-3 (end), HO-10, HO-13):

  - fake sticks: some start again from the beginning behind their real end, some
    forget what is written there; capacity-probe must notice, and must not
    accuse a genuine one
  - a used stick: stick-grow overwrites the old contents, also when it's cut
    short, then the file system gets the space
  - a stick that looks new, because setup's few samples all fell on empty places:
    stick-grow finds the old contents between them too, and writes nothing where
    the stick is really empty
  - the cleaner starts while the tidying-up after setup still runs: neither
    undoes what the other wrote into the state file
  - a re-encryption that was cut in its very last moment: luks-finish repairs it,
    and touches nothing else

All on small make-believe sticks in memory (tools/test/lib/scratch_stick.py)."""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.environ["FLINT_REPO"], "tools", "test", "lib"))
import scratch_stick as ss
from scratch_stick import GiB, MiB, PowerCut, fl, setup_state, steps

PASSWORD, OLD = b"old horse 81 tusk", b"something else 9"
PATTERN = b"LEFTOVER-OF-AN-OLD-STICK-"
setup_state_class = setup_state.State
stick = ss.Stick()
problems = []


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


def program(name):
    """One of Flint's programs as a module (they have no .py)."""
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), f"{steps.LIB}/{name}")
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


# --- Fake sticks --------------------------------------------------------------------------------

def probe(*args):
    done = subprocess.run([steps.LIB + "/capacity-probe", *map(str, args)], capture_output=True, text=True,
                          check=False)
    return done.returncode, (done.stdout + done.stderr).strip()


def fakes():
    shown = 8 * GiB
    path = ss.TOP + "/real"
    # A stick with something in all the places the probe knows.
    ss.sh("truncate", "-s", 100 * MiB, path)
    ss.sh("sgdisk", "--clear", "--new=1:0:+1M", "--new=2:0:+8M", "--new=3:0:+8M", "--new=4:0:0", path)
    with open(path, "r+b") as f:
        f.seek(18 * MiB)
        f.write(os.urandom(48 * MiB))

    def try_one(what, real, table, wanted, tail="", fill=b""):
        """`table(loop)`: the lines of a device-mapper table of `shown` bytes."""
        ss.sh("cp", "--sparse=always", path, path + ".try")
        ss.sh("truncate", "-s", real, path + ".try")
        if fill:
            with open(path + ".try", "r+b") as f:
                f.seek(real // 2)
                f.write(fill)
        loop = ss.sh("losetup", "--find", "--show", path + ".try").strip()
        shell = ""
        try:
            subprocess.run(["dmsetup", "create", "flint-fake"], input="\n".join(table(loop)) + "\n",
                           text=True, check=True, capture_output=True)
            # --direct-io=on: the probe reads past the page cache (O_DIRECT); a buffered
            # loop on top would answer its reads from the cache and hide a forgetful stick.
            shell = ss.sh("losetup", "--find", "--show", "--partscan", "--direct-io=on",
                          "/dev/mapper/flint-fake").strip()
            ss.sh("udevadm", "settle")
            status, text = probe("stride", shell)
            print(f"{what}: {text}", flush=True)
            if status != wanted or (tail and f"tail={tail}" not in text):
                note(f"{what}: capacity-probe stride says '{text}'")
            if wanted == 0:
                return probe("sentinel", shell, GiB)
            return None
        finally:
            if shell:
                ss.sh("losetup", "-d", shell, ok=(0, 1))
            for _ in range(20):
                if subprocess.run(["dmsetup", "remove", "flint-fake"], capture_output=True,
                                  check=False).returncode == 0:
                    break
                ss.sh("udevadm", "settle")
            ss.sh("losetup", "-d", loop, ok=(0, 1))
            os.unlink(path + ".try")

    def wraps(real):
        def table(loop):
            lines, at = [], 0
            while at < shown:
                size = min(real, shown - at)
                lines.append(f"{at // 512} {size // 512} linear {loop} 0")
                at += size
            return lines
        return table

    # 1 GiB + 100 MiB: no multiple of any usual step (W0.3 lost a system that way).
    for real in (GiB, GiB + 100 * MiB):
        try_one(f"a stick of {real // MiB} MiB that repeats itself", real, wraps(real), 1)
    answer = try_one("a stick that forgets", GiB, lambda loop: [
        f"0 {GiB // 512} linear {loop} 0", f"{GiB // 512} {(shown - GiB) // 512} zero"], 0, "blank")
    if answer[0] != 1 or "forgets" not in answer[1]:
        note(f"a stick that forgets: capacity-probe sentinel says '{answer[1]}'")
    whole = lambda loop: [f"0 {shown // 512} linear {loop} 0"]
    answer = try_one("a genuine new stick", shown, whole, 0, "blank")
    if answer[0] != 0:
        note(f"a genuine stick: capacity-probe sentinel says '{answer[1]}'")
    try_one("a genuine used stick", shown, whole, 0, "dirty", fill=PATTERN * 2000000)


# --- A used stick -----------------------------------------------------------------------------------

def leftovers(_offset, length):
    with open(stick.disk, "r+b") as f:
        f.seek(_offset)
        while length > 0:
            part = min(length, 4 * MiB)
            f.write((PATTERN * (part // len(PATTERN) + 1))[:part])
            length -= part


def count_leftovers(start, end):
    found = 0
    with open(stick.disk, "rb") as f:
        f.seek(start)
        while start < end:
            data = f.read(min(4 * MiB, end - start))
            found += data.count(PATTERN)
            start += len(data)
    return found


def set_up(size, tail):
    """A stick of `size` bytes that has come through setup; `tail` fills what lies
    behind the image. Returns the first and last byte of partition 4."""
    stick.make(160, size, tail=tail)
    stick.plug_in()
    steps.prepare_check(stick.state(), PASSWORD, ss.no_progress)
    stick.power_off()
    stick.plug_in()
    stick.unlock(PASSWORD)
    state = stick.state()
    state.set(phase="proof-ok")
    steps.remove_factory_key(state, PASSWORD, ss.no_progress)
    steps.secure(state, PASSWORD, ss.no_progress)
    before = steps.btrfs_bytes()
    steps.grow(state, PASSWORD, ss.no_progress)
    if state.phase != "grown":
        note(f"phase {state.phase} at the end of setup")
    if steps.btrfs_bytes() != before:
        note("the file system grew before the rest of the stick was looked at")
    start, last, _ = steps.partition_facts(stick.loop, 4)
    stick.state().set(phase="done")         # as the tidying-up leaves it
    return start * 512, (last + 1) * 512


def cleaner_here(told):
    """stick-grow, working on the make-believe stick."""
    cleaner = program("stick-grow")
    cleaner.GiB = 128 * MiB                 # smaller rounds for a smaller stick
    cleaner.on_battery = lambda: False
    cleaner.tell = lambda headline, words: told.append(headline) or True
    cleaner.log = lambda text: print(text, flush=True)
    cleaner.setup_state.active = lambda: False
    real_state = setup_state_class
    # (setup_state is shared with scratch_stick, whose stick.state() passes the path.)
    cleaner.setup_state.State = lambda path=None: real_state(path or stick.state_file)
    return cleaner


def look_cleaned(start, end, told, first_notice):
    left = count_leftovers(start, end)
    if left:
        note(f"{left} pieces of the old contents are still there")
    if steps.btrfs_bytes() // 4096 != steps.device_bytes(ss.MAPPER) // 4096:
        note("the file system doesn't use the whole stick after cleaning")
    if stick.state().get("tail_state") != "clean" or told != [first_notice, "All space is available"]:
        note(f"at the end: tail '{stick.state().get('tail_state')}', notices {told}")
    with open(ss.TOP + "/root/file", "rb") as a, open(stick.etc + "/file", "rb") as b:
        if a.read() != b.read():
            note("a file changed")


def used_stick():
    start, end = set_up(700 * MiB, leftovers)
    if stick.state().get("tail_state") != "dirty":
        note(f"a used stick: tail '{stick.state().get('tail_state')}'")
    if not count_leftovers(start, end):
        note("the check is blind: no leftovers found before cleaning")

    told = []
    cleaner = cleaner_here(told)
    real_clean, rounds = cleaner.clean, []

    def clean(fd, raw, begin, stop):
        rounds.append((begin, stop))
        if len(rounds) == 2:
            # Cut in the middle of the second round.
            real_clean(fd, raw, begin, begin + (stop - begin) // 2 // MiB * MiB)
            os.close(fd)
            os.close(raw.fd)
            raise PowerCut("cleaning")
        return real_clean(fd, raw, begin, stop)
    cleaner.clean = clean
    try:
        cleaner.main()
        note("the cleaner had nothing to do in a second round")
    except PowerCut:
        pass
    stick.power_off()
    stick.plug_in()
    stick.unlock(PASSWORD)
    if stick.state().get("tail_state") != "dirty":
        note("the cleaner was cut short but says it's done")
    cleaner.main()
    if rounds[2][0] != rounds[1][0]:
        note(f"after a cut the cleaner carried on at {rounds[2][0]}, not at {rounds[1][0]}")
    look_cleaned(start, end, told, "Flint is cleaning your stick")
    stick.power_off()


def almost_new_stick():
    """Old contents only where setup doesn't look: between its samples, one every
    16 MiB, starting right behind the image."""
    behind = []

    def patches(offset, length):
        behind.append(offset)
        with open(stick.disk, "r+b") as f:
            for place, size in ((5 * MiB, 300 << 10), (200 * MiB + 8 * MiB, 8192), (length - 7 * MiB, 100)):
                f.seek(offset + place)
                f.write((PATTERN * (size // len(PATTERN) + 1))[:size])

    # Big enough for one of capacity-probe's own test blocks (at 1 GiB).
    start, end = set_up(1400 * MiB, patches)
    if stick.state().get("tail_state") != "unread":
        note(f"the check is blind: the samples hit the old contents (tail '{stick.state().get('tail_state')}')")
    if not count_leftovers(start, end):
        note("the check is blind: no old contents found before cleaning")
    told, on_battery = [], []
    cleaner = cleaner_here(told)
    cleaner.on_battery = lambda: on_battery.append(1)
    real_pwritev, places = os.pwritev, []

    def pwritev(fd, buffers, offset):
        places.append(offset)
        return real_pwritev(fd, buffers, offset)
    os.pwritev = pwritev
    try:
        cleaner.main()
    finally:
        os.pwritev = real_pwritev
    look_cleaned(start, end, told, "Flint is getting the rest of your stick ready")
    # Three patches and what the image left at its end (its second partition table).
    print(f"writes of up to 4 MiB: {len(places)}")
    if not 3 <= len(places) <= 6:
        note(f"{len(places)} pieces were written, though only 4 weren't empty")
    if on_battery:
        note("a stick that is almost new waits for mains power")
    stick.power_off()


# --- The cleaner and the tidying-up at the same time ----------------------------------------------------

def housekeeping():
    """setup_steps.housekeeping with stand-ins for all it would do to the VM."""
    stick.make(160, 300 * MiB, file_system=False)
    stick.state().set(phase="finalized", tail_state="dirty")
    cleaners = []

    def pretend(args, **_):
        args = [str(a) for a in args]
        if args[0] == "systemctl" and "flint-grow.service" in args:
            print(" ".join(args), flush=True)
            if args[1] == "start" or "--now" in args:
                cleaners.append(stick.state())
                if cleaners[-1].phase != "done":
                    note(f"the cleaner is started while the phase is {cleaners[-1].phase}")
            else:
                # The worst case: one that has read the file before "done" is there.
                cleaners.append(stick.state())
        return subprocess.CompletedProcess(args, 0, "", "")
    kept = fl.run, fl.remove_file, steps.tool, steps.mount_own_boot
    fl.run, fl.remove_file = pretend, lambda path: None
    steps.tool, steps.mount_own_boot = lambda args, timeout=0: None, lambda: None
    try:
        steps.housekeeping(stick.state())
    finally:
        fl.run, fl.remove_file, steps.tool, steps.mount_own_boot = kept
    if len(cleaners) != 2:
        note(f"the cleaner is switched on and started in {len(cleaners)} steps, not 2")
    for number, cleaner in enumerate(cleaners, 1):
        cleaner.set(**{f"clean_to_{number}": number})
    after = stick.state()
    if after.phase != "done" or after.get("clean_to_1") != "1":
        note(f"after tidying up and cleaning at the same time the phase is {after.phase}")


# --- Cut in the last moment of re-encryption ----------------------------------------------------------

def finisher():
    luks_finish = program("luks-finish")
    path = ss.TOP + "/small"

    def opens(key):
        return ss.real_run(["cryptsetup", "open", "--test-passphrase", "--key-file", fl.Secret(key), path],
                           timeout=120, ok=(0, 1, 2)).returncode == 0

    def finish(verb="finish"):
        done = subprocess.run([f"{steps.LIB}/luks-finish", verb, path], capture_output=True, text=True, check=False)
        print((done.stdout + done.stderr).strip(), flush=True)
        return done.returncode

    def stranded():
        """The header as cryptsetup 2.7 leaves it there (seen in W0.3, item 1):
        all data under the new key, but "re-encryption" still on record."""
        ss.sh("truncate", "-s", 0, path)
        ss.sh("truncate", "-s", 40 * MiB, path)
        ss.real_run(["cryptsetup", "luksFormat", "--batch-mode", "--type", "luks2", *ss.RANDOM_KEY.split(),
                     "--key-file", fl.Secret(PASSWORD), path])
        ss.real_run(["cryptsetup", "luksAddKey", "--batch-mode", *ss.RANDOM_KEY.split(),
                     "--key-file", fl.Secret(PASSWORD), "--new-keyfile", fl.Secret(OLD), path])
        if finish() != 1:
            note("luks-finish changed an ordinary stick")
        fd = os.open(path, os.O_RDWR)
        try:
            number, raw, hdr = luks_finish.read_header(fd)
            data, digest = hdr["segments"]["0"], hdr["digests"]["0"]
            hdr["segments"]["1"] = {**data, "flags": ["backup-previous"]}
            hdr["segments"]["2"] = {**data, "flags": ["backup-final"]}
            hdr["digests"]["1"] = {**digest, "segments": ["1"], "keyslots": ["1"]}
            hdr["digests"]["0"] = {**digest, "segments": ["0", "2"], "keyslots": ["0"]}
            hdr["config"]["requirements"] = {"mandatory": ["online-reencrypt-v2"]}
            text = json.dumps(hdr, separators=(",", ":")).encode()
            luks_finish.write_copy(fd, raw, text, number + 1, 0, luks_finish.MAGIC_1)
            luks_finish.write_copy(fd, raw, text, number + 1, len(raw), luks_finish.MAGIC_2)
            return len(raw)
        finally:
            os.close(fd)

    def tear(offset):
        with open(path, "r+b") as f:
            f.seek(offset)
            f.write(os.urandom(4096))

    for what, torn in (("cut at the end", None), ("cut at the end, first copy torn", 0),
                       ("cut at the end, second copy torn", 1)):
        size = stranded()
        if torn is not None:
            tear(torn * size)
        if opens(PASSWORD):
            print(f"{what}: this cryptsetup opens it by itself")
        if finish("check") != 0 or finish() != 0:
            note(f"{what}: luks-finish doesn't repair it")
        if not opens(PASSWORD):
            note(f"{what}: LOCKED OUT")
        if opens(OLD):
            note(f"{what}: the old key still opens it")
        if finish() != 1:
            note(f"{what}: luks-finish isn't done after one run")
        tear(size)          # each copy of the repaired header is good on its own
        if not opens(PASSWORD):
            note(f"{what}: the first copy of the repaired header is bad")
    # The repair itself is cut in the middle of its first write. A good header must
    # be left, above all when only one was good before.
    def half_write(fd, data, offset):
        real_pwrite(fd, data[:4096 + 512], offset)      # into the text, the rest is the old one
        raise PowerCut("luks-finish")
    real_pwrite = os.pwrite
    for what, torn in (("both copies good", None), ("first copy torn", 0), ("second copy torn", 1)):
        size = stranded()
        if torn is not None:
            tear(torn * size)
        os.pwrite = half_write
        try:
            luks_finish.finish(path)
            note(f"repair cut short, {what}: nothing was written")
        except PowerCut:
            pass
        finally:
            os.pwrite = real_pwrite
        if finish() != 0 or not opens(PASSWORD):
            note(f"repair cut short, {what}: LOCKED OUT")
    # Re-encryption that is really still going on is none of its business.
    stranded()
    fd = os.open(path, os.O_RDWR)
    number, raw, hdr = luks_finish.read_header(fd)
    hdr["segments"]["0"]["size"] = str(8 * MiB)
    hdr["segments"]["3"] = {**hdr["segments"]["1"], "offset": str(24 * MiB), "flags": []}
    text = json.dumps(hdr, separators=(",", ":")).encode()
    luks_finish.write_copy(fd, raw, text, number + 1, 0, luks_finish.MAGIC_1)
    luks_finish.write_copy(fd, raw, text, number + 1, len(raw), luks_finish.MAGIC_2)
    os.close(fd)
    if finish() != 1:
        note("luks-finish touched a re-encryption that wasn't finished")
    with open(path, "r+b") as f:
        f.write(bytes(2 * len(raw)))
    if finish() != 2:
        note("luks-finish doesn't report a destroyed header")


try:
    for part in (finisher, housekeeping, fakes, used_stick, almost_new_stick):
        ss.open_scratch()
        try:
            part()
        except (fl.LuksError, steps.StepError, steps.Damaged, OSError, ValueError, KeyError, IndexError,
                TypeError, subprocess.SubprocessError) as e:
            note(f"{part.__name__} stopped: {type(e).__name__}: {e}")
        finally:
            ss.close_scratch()
            stick.loop = ""
finally:
    subprocess.run(["dmsetup", "remove", "flint-fake"], capture_output=True, check=False)

if problems:
    print(f"{len(problems)} problem(s), the first: {problems[0]}"[:300])
    sys.exit(1)
print("fake sticks are noticed and genuine ones aren't accused; a used stick is cleaned, also after a cut, "
      "and so is an almost new one; "
      "a re-encryption cut in its last moment is repaired")
