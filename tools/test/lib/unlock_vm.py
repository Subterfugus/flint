"""Shared by the checks that restart the VM and type passwords at the real
start-up prompt (27, 28, 29 *.last.host.py). They run on the BUILD PC.

A dev image starts by itself with the public factory key. These checks give it
a password as first setup would (prepare()), use the one-time entry
"flint-check", which has no key file, to get a real prompt, and put everything
back at the end (restore()). Only the VM's throwaway copy changes."""
import importlib.util
import json
import os
import sys
import time

FLINT_DIR = os.environ["FLINT_DIR"]
MODE = os.environ["FLINT_MODE"]
RESULTS = os.environ["FLINT_RESULTS"]

spec = importlib.util.spec_from_file_location("vmctl", os.path.join(FLINT_DIR, "tools", "vm-ctl.py"))
vmctl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vmctl)
VMError = vmctl.VMError
problems = []
# The stick is slow on purpose (smoke.py --run slow): everything takes longer.
SLOW = 3 if os.environ.get("FLINT_STICK", "off") not in ("", "off") else 1
last_start = ""         # the ID of the start before the newest restart

KEY = "/etc/flint/factory.key"
CHANGE = "/var/lib/flint/password-change.json"


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


def finish(text):
    if problems:
        print("; ".join(problems)[:600])
        sys.exit(1)
    print(text)
    sys.exit(0)


def guest(script, timeout=60, ok=True):
    """Run a script as root in the VM; its output. `ok`: it must succeed."""
    status, out, err = vmctl.agent_run(MODE, script, timeout=timeout)
    text = (out + err).decode("utf-8", "replace").strip()
    if text:
        print(text, flush=True)
    if ok and status != 0:
        raise VMError(f"a command in the VM ended with status {status}: "
                      f"{text.splitlines()[-1] if text else 'no output'}")
    return out.decode("utf-8", "replace").strip()


with open(os.path.join(FLINT_DIR, "tools", "test", "lib", "failed-units.sh"), encoding="utf-8") as _f:
    FAILED_UNITS = _f.read()    # the shell function failed_units, to go before a script


def python(code, timeout=120, ok=True):
    """Run Python in the VM, as a service that may read the typed password."""
    return guest("systemd-run --quiet --wait --pipe --collect -p KeyringMode=shared "
                 "python3 - <<'FLINT_EOF'\nimport sys\nsys.path.insert(0, '/usr/lib/flint')\n"
                 f"import flint_luks as fl\nimport password_change as pc\n{code}\nFLINT_EOF", timeout, ok)


def screenshot(name):
    try:
        vmctl.qmp(MODE, "screendump", {"filename": os.path.join(RESULTS, f"{name}.png"), "format": "png"})
    except VMError as e:
        print(f"no screenshot: {e}")


def restart():
    """Restart from inside, as Flint itself does. Returns the old start's ID."""
    global last_start
    last_start = guest("cat /proc/sys/kernel/random/boot_id")
    guest("systemd-run --quiet --on-active=1 systemctl reboot")
    return last_start


def answering(old_boot):
    try:
        status, out, _ = vmctl.agent_run(MODE, "cat /proc/sys/kernel/random/boot_id", timeout=5, connect_wait=0)
    except VMError:
        return False
    return status == 0 and bool(out.strip()) and out.decode().strip() != old_boot


def wait_up(old_boot, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if answering(old_boot):
            return True
        time.sleep(2)
    return False


def prompt_shown():
    """Is the start-up picture's password box on the screen? Looked for in the
    middle of the picture: the box's light edge above and below its dark inside
    (the colours of flint-theme's start-up picture; check 31 looks at those)."""
    picture = os.path.join(RESULTS, "prompt-now.ppm")
    try:
        vmctl.qmp(MODE, "screendump", {"filename": picture, "format": "ppm"})
        with open(picture, "rb") as f:
            magic, width, height, _ = (f.readline() + f.readline() + f.readline()).split()
            data = f.read()
    except (VMError, OSError, ValueError):
        return False
    finally:
        if os.path.exists(picture):
            os.remove(picture)
    width, height = int(width), int(height)
    if magic != b"P6" or len(data) < width * height * 3:
        return False

    def like(y, colour):
        at = (y * width + width // 2) * 3
        return all(abs(a - b) <= 10 for a, b in zip(data[at:at + 3], colour))

    # An edge, at least 20 rows of inside, an edge. (The sentence under the box
    # can have the edge's colour somewhere too: only a whole box counts.)
    inside = None
    for y in range(height // 2, height * 3 // 4):
        if like(y, (0x8A, 0x7F, 0x77)):
            if inside is not None and inside >= 20:
                return True
            inside = 0
        elif inside is not None:
            inside = inside + 1 if like(y, (0x2E, 0x2A, 0x27)) else None
    return False


def wait_prompt(old_boot, seconds=120):
    """Until the start after `old_boot` asks for a password. True: it does;
    False: the system came up without asking.

    Without the drawn password box after `seconds` the check FAILS: the person
    would see a line of plain text on an empty screen. (It used to pass, and the
    first real PC showed exactly that, 2026-12-12.) The answer is True then as
    well, so that the rest of the check still runs: typing works there too."""
    end = time.monotonic() + seconds * SLOW
    while time.monotonic() < end:
        if answering(old_boot):
            return False
        if prompt_shown():
            time.sleep(1)
            return True
        time.sleep(1)
    name = f"no-password-box-{len(problems) + 1}"
    screenshot(name)
    note(f"the password prompt has no box: plain text, or an empty screen (see {name}.png)")
    return True


def keys(combos):
    """Press physical keys (named as on a US keyboard), then Enter."""
    with vmctl.QMP(MODE) as q:
        for combo in combos:
            vmctl.press(q, combo)
        vmctl.press(q, "ret")


def us_keys(text):
    """The physical keys that type this text on a US keyboard."""
    return [vmctl._PLAIN.get(c, c) if not c.isupper() else f"shift-{c.lower()}" for c in text]


def prompt_start(name, tries):
    """Restart to the prompt and type each of `tries` (lists of keys) in turn.

    True when the system came up. The next one is only typed when the one
    before didn't start it within 45 s (on a slow PC an unlock takes a few)."""
    boot = restart()
    if not wait_prompt(boot):
        note(f"{name}: the start didn't ask for a password")
        return True
    screenshot(f"{name}-prompt")
    for number, combos in enumerate(tries, 1):
        keys(combos)
        last = number == len(tries)
        if wait_up(boot, (150 if last else 12) * SLOW):
            return True
        screenshot(f"{name}-after-try-{number}")
    return False


def prepare(password):
    """What first setup leaves: a password in a keyslot, and a user on record.

    The factory key's keyslot stays (as a "pairing" key, so that keyslots.json
    describes the header), because ordinary starts of the dev image use it."""
    python(f"""
dev = fl.device()
with open({KEY!r}, 'rb') as f: key = f.read()
hdr = fl.header(dev)
assert fl.slots(hdr) == [0], f'unexpected keyslots {{fl.slots(hdr)}}'
fl.add_slot(dev, 1, {password.encode()!r}, key, 0)
ks = fl.new_keyslots(fl.luks_uuid(dev), 1)
ks['pairing'] = [0]
fl.write_keyslots(ks)
fl.write_file('/var/lib/flint/user', 'flint\\n')
fl.set_account_password('flint', {password.encode()!r})
""", timeout=180)


def restore():
    """As it was: only the factory key, account password "flint", US keyboard."""
    python(f"""
import os
dev = fl.device()
with open({KEY!r}, 'rb') as f: key = f.read()
for n in fl.slots(fl.header(dev)):
    if n != 0: fl.kill_slot(dev, n, 0, key)
fl.set_priority(dev, 0, 'normal')
fl.set_account_password('flint', b'flint')
for p in (fl.Paths.keyslots, '/var/lib/flint/user', pc.JOURNAL, pc.RECOVERY_FILE): fl.remove_file(p)
for p in ('change-unused', 'change-finished', 'change-undone', 'recovery-boot', 'keyslots-mismatch'): fl.clear_flag(p)
""", timeout=180)
    guest("/usr/lib/flint/boot-keyboard set us && /usr/lib/flint/boot-once --clear", timeout=180)


def helper(method, signature="", *args, timeout=1200):
    """Call org.flint.Unlock1 in the VM. Returns (answer, error name)."""
    out = guest(f"""python3 - <<'FLINT_EOF'
import dbus, json
helper = dbus.Interface(dbus.SystemBus().get_object('org.flint.Unlock1', '/org/flint/Unlock1',
                        introspect=False), 'org.flint.Unlock1')
args = [dbus.ByteArray(a.encode()) if isinstance(a, str) and s == 'a' else a
        for a, s in zip({list(args)!r}, {signature.replace('ay', 'a')!r})]
try:
    answer = helper.{method}(*args, signature={signature!r}, timeout={timeout})
    if isinstance(answer, dict):
        answer = {{str(k): (str(v) if isinstance(v, str) else int(v)) for k, v in answer.items()}}
    print(json.dumps([answer, '']))
except dbus.DBusException as e:
    print(json.dumps([None, e.get_dbus_name().rpartition('.')[2] + ': ' + e.get_dbus_message()]))
FLINT_EOF""", timeout=timeout + 10)
    return json.loads(out.splitlines()[-1])


def wait_desktop():
    """The checks after this one expect the desktop and flint-unplugd."""
    guest(f"""for i in {{1..{150 * SLOW}}}; do
    systemctl is-active --quiet flint-unplugd && systemctl is-active --quiet graphical.target && exit 0
    sleep 1
done
echo 'the system did not finish starting'; exit 1""", timeout=180 * SLOW)
