#!/usr/bin/python3
# smoke-timeout: 900
"""First setup on sticks that aren't as they should be (package flint-firstboot;
first-boot-handover.md §4.4 S3a, §4.5, §4.8; tests HO-3 (end), HO-10, HO-13):

  - fake sticks: some start again from the beginning behind their real end, some
    forget what is written there; capacity-probe must notice, and must not
    accuse a genuine one, nor one with a place that can't be read or written
  - a used stick: setup gives the file system the whole stick at once, and next
    to nothing is read or written for it (decision D1: no job ever reads or
    writes the whole stick; in trial 1 one did, for over an hour)
  - a stick with a place that failed once: Flint stops before it, and stick-grow
    gets the rest at the next start; if it keeps failing, the person is told and
    it stops trying; never is such a stick called a fake
  - stick-grow starts while the tidying-up after setup still runs: neither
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

    # One bad spot (here 32 MiB that fail on every try) is no proof of a fake.
    def spot(loop, at=5 * GiB, size=32 * MiB):
        return [f"0 {at // 512} linear {loop} 0", f"{at // 512} {size // 512} error",
                f"{(at + size) // 512} {(shown - at - size) // 512} linear {loop} {(at + size) // 512}"]
    try_one("a genuine stick with a bad spot", shown, spot, 3)
    # Between two of stride's samples: only the sentinels' own place fails.
    answer = try_one("a genuine stick with a bad block", shown,
                     lambda loop: spot(loop, 5 * GiB, 4096), 0)
    if answer[0] != 3 or f"at={5 * GiB}" not in answer[1]:
        note(f"a bad block: capacity-probe sentinel says '{answer[1]}'")


# --- A used stick, and one with a bad spot -------------------------------------------------------------

def leftovers(offset, length):
    with open(stick.disk, "r+b") as f:
        f.seek(offset)
        while length > 0:
            part = min(length, 4 * MiB)
            f.write((PATTERN * (part // len(PATTERN) + 1))[:part])
            length -= part


def traffic():
    """(bytes read, bytes written) on the make-believe stick since it was plugged in."""
    with open(f"/sys/class/block/{os.path.basename(stick.loop)}/stat", encoding="ascii") as f:
        numbers = f.read().split()
    return int(numbers[2]) * 512, int(numbers[6]) * 512


def set_up(size, tail=None, probe_as=None):
    """A stick of `size` bytes that has come through setup; `tail` fills what lies
    behind the image. Returns what the growing read and wrote."""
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
    real_probe = steps.probe
    if probe_as:
        steps.probe = probe_as
    os.sync()
    before = traffic()
    try:
        steps.grow(state, PASSWORD, ss.no_progress)
    finally:
        steps.probe = real_probe
    os.sync()
    after = traffic()
    if state.phase != "grown":
        note(f"phase {state.phase} at the end of setup")
    stick.state().set(phase="done")         # as the tidying-up leaves it
    return after[0] - before[0], after[1] - before[1]


def look_whole(what):
    if steps.btrfs_bytes() // 4096 != steps.device_bytes(ss.MAPPER) // 4096:
        note(f"{what}: the file system doesn't use the whole stick")
    if stick.state().get("tail_state") != "clean":
        note(f"{what}: tail '{stick.state().get('tail_state')}'")
    with open(ss.TOP + "/root/file", "rb") as a, open(stick.etc + "/file", "rb") as b:
        if a.read() != b.read():
            note(f"{what}: a file changed")


def used_stick():
    read, written = set_up(900 * MiB, leftovers)
    look_whole("a used stick, at the end of setup")
    print(f"giving the file system the whole stick: {read // MiB} MiB read, {written // MiB} MiB written")
    # 16 MiB areas are remembered, then 4 KiB in every 16 MiB; the rest is records.
    if read > 150 * MiB or written > 40 * MiB:
        note(f"growing read {read // MiB} and wrote {written // MiB} MiB: it must never go through the whole stick")
    stick.power_off()


def grower_here(told):
    """stick-grow, working on the make-believe stick."""
    grower = program("stick-grow")
    grower.tell = lambda headline, words: told.append(headline) or True
    grower.log = lambda text: print(text, flush=True)
    grower.setup_state.active = lambda: False
    real_state = setup_state_class
    # (setup_state is shared with scratch_stick, whose stick.state() passes the path.)
    grower.setup_state.State = lambda path=None: real_state(path or stick.state_file)
    real_run, switched_off = grower.subprocess.run, []

    def pretend(args, **kw):
        if args[:2] == ["systemctl", "disable"]:
            switched_off.append(args[2])
            return subprocess.CompletedProcess(args, 0, "", "")
        return real_run(args, **kw)
    # (Its own copy of the module's name, so nothing else is redirected.)
    grower.subprocess = type("subprocess", (), {"run": staticmethod(pretend), "DEVNULL": subprocess.DEVNULL,
                                                "SubprocessError": subprocess.SubprocessError})
    return grower, switched_off


def bad_spot():
    """A place 3.5 GiB into the encrypted area failed while setup looked."""
    size = 5 * GiB
    real_probe, failing = steps.probe, [True]

    def stumbling(kind, *args):
        if failing[0] and kind == "stride":
            return {"verdict": "unsure", "at": str(steps.raw_start(stick.part(4)) + 3 * GiB + 512 * MiB)}
        return real_probe(kind, *args)
    set_up(size, probe_as=stumbling)
    state = stick.state()
    if state.get("tail_state") != "partial" or steps.btrfs_bytes() != 2 * GiB:
        note(f"a bad spot: tail '{state.get('tail_state')}', btrfs uses {steps.btrfs_bytes()} bytes, not 2 GiB")
    steps.probe = stumbling
    try:
        # It keeps failing: three looks, then one plain notice, and that's it.
        told = []
        grower, switched_off = grower_here(told)
        for look in (1, 2, 3):
            if switched_off:
                note(f"stick-grow gave up before look {look}")
            grower.main()
        if told != ["Part of your stick can't be used"] or not switched_off:
            note(f"a spot that keeps failing: notices {told}, switched off: {bool(switched_off)}")
        if stick.state().get("tail_state") != "partial":
            note(f"a spot that keeps failing: tail '{stick.state().get('tail_state')}'")
        # It was only a stumble: the next start gets everything.
        stick.state().set(grow_tries="0", partial_told="")
        failing[0] = False
        told.clear()
        grower.main()
        look_whole("a spot that failed once")
        if told != ["All space is available"]:
            note(f"a spot that failed once: notices {told}")
        # A stick set up by an older Flint, whose rest was waiting to be wiped.
        stick.state().set(tail_state="dirty", grow_tries="0")
        grower.main()
        look_whole("a stick from before decision D1")
    finally:
        steps.probe = real_probe
    stick.power_off()


# --- stick-grow and the tidying-up at the same time ----------------------------------------------------

def housekeeping():
    """setup_steps.housekeeping with stand-ins for all it would do to the VM."""
    stick.make(160, 300 * MiB, file_system=False)
    stick.state().set(phase="finalized", tail_state="partial")
    growers = []

    def pretend(args, **_):
        args = [str(a) for a in args]
        if args[0] == "systemctl" and "flint-grow.service" in args:
            print(" ".join(args), flush=True)
            if args[1] == "start" or "--now" in args:
                growers.append(stick.state())
                if growers[-1].phase != "done":
                    note(f"stick-grow is started while the phase is {growers[-1].phase}")
            else:
                # The worst case: one that has read the file before "done" is there.
                growers.append(stick.state())
        return subprocess.CompletedProcess(args, 0, "", "")
    kept = fl.run, fl.remove_file, steps.tool, steps.mount_own_boot
    fl.run, fl.remove_file = pretend, lambda path: None
    steps.tool, steps.mount_own_boot = lambda args, timeout=0: None, lambda: None
    try:
        steps.housekeeping(stick.state())
    finally:
        fl.run, fl.remove_file, steps.tool, steps.mount_own_boot = kept
    if len(growers) != 2:
        note(f"stick-grow is switched on and started in {len(growers)} steps, not 2")
    for number, grower in enumerate(growers, 1):
        grower.set(**{f"field_{number}": number})
    after = stick.state()
    if after.phase != "done" or after.get("field_1") != "1":
        note(f"after tidying up and growing at the same time the phase is {after.phase}")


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
    for part in (finisher, housekeeping, fakes, used_stick, bad_spot):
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
print("fake sticks are noticed and genuine ones aren't accused; a used stick is whole at the end of setup, "
      "without going through it; a bad spot costs only what lies behind it; "
      "a re-encryption cut in its last moment is repaired")
