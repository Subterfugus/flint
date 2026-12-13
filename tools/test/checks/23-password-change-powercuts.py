#!/usr/bin/python3
# smoke-timeout: 1500
"""Cuts the power at every step of a password change, of finishing it, of going
back, and of making a recovery key, and looks at what is left (package
flint-unlock, password_change.py; password-and-unlock.md §9, §10, §17; tests
PW-CH1, PW-CH2, PW-S3).

It works on a small encrypted file in /run, not on the stick. "Power cut" here
means: the program stops right before its N-th outside action (a cryptsetup
call that changes something, a file written, a command run), and whatever came
after never happened. The same with the real stick and real restarts:
27-password-change.last.host.py."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, "/usr/lib/flint")
import flint_luks as fl
import password_change as pc

OLD, NEW, WRONG = b"old horse 81 tusk", b"new kettle 47 parade", b"something else 9"
# Cheap keys: this is about the order of the steps, and there are hundreds.
CHEAP = "--pbkdf pbkdf2 --pbkdf-force-iterations 1000"

top = tempfile.mkdtemp(prefix="flint-change-", dir="/run")
problems = []


class PowerCut(BaseException):
    """Not an Exception, so no "except" in the code under test can catch it."""


class World:
    """The outside world: what the code did to it, and when the power goes."""
    cut_at = None
    actions = 0
    account = OLD
    keyboard = ("us", "")
    pending_keyboard = None
    armed = False
    started_with = ("us", "")


def act(what):
    World.actions += 1
    if World.cut_at is not None and World.actions >= World.cut_at:
        raise PowerCut(what)


def tool(*args, timeout=0):
    """Stands in for boot-keyboard and boot-once."""
    name, args = os.path.basename(args[0]), args[1:]
    if args[0] == "current":
        return subprocess.CompletedProcess(args, 0, ":".join(World.keyboard) + "\n", "")
    act(f"{name} {args}")
    if name == "boot-once":
        World.armed = args[0] != "--clear"
    elif args[0] == "pending":
        World.pending_keyboard = (args[1], args[2])
    elif args[0] == "commit":
        if World.pending_keyboard is None:
            raise fl.LuksError("no keyboard is waiting")
        World.keyboard, World.pending_keyboard = World.pending_keyboard, None
    elif args[0] == "abort":
        World.pending_keyboard = None
    elif args[0] == "set":
        World.keyboard = (args[1], args[2])
    return subprocess.CompletedProcess(args, 0, "", "")


real_run, real_write, real_remove = fl.run, fl.write_file, fl.remove_file


def run(args, **kw):
    if args[0] == "cryptsetup" and args[1] in ("luksAddKey", "luksKillSlot", "config"):
        act(args[1])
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
    os.replace(old, new)


def set_account_password(user, password):
    if World.account != password:
        act("chpasswd")
        World.account = password


fl.run, fl.write_file, fl.remove_file, fl.rename_file = run, write_file, remove_file, rename_file
fl.set_account_password = set_account_password
fl.account_has_password = lambda user, password: World.account == password
pc.tool = tool
pc.keyboard_of_this_start = lambda: World.started_with
pc.password_rules.layout_name = lambda layout, variant="": layout
fl.log = pc.log = lambda text: None
P = fl.Paths
P.device = f"{top}/stick"
P.params = f"{top}/params"
P.state_dir = P.run_dir = top
P.keyslots = f"{top}/keyslots.json"
P.lock, P.backup_lock, P.hooks = f"{top}/lock", f"{top}/backup.lock", f"{top}/hooks"
pc.JOURNAL, pc.RECOVERY_FILE = f"{top}/password-change.json", f"{top}/recovery-key"
pc.RECOVERY_TRIES = f"{top}/recovery-tries"
with open(P.params, "w", encoding="utf-8") as f:
    f.write(f'FLINT_PBKDF_ARGS="{CHEAP}"\nFLINT_RANDOM_KEY_PBKDF_ARGS="{CHEAP}"\n')

KEEP = ("stick", "keyslots.json", "password-change.json", "recovery-key", "recovery-key.new",
        "recovery-tries")


def fresh():
    """A finished stick with the old password in keyslot 1."""
    World.cut_at, World.actions = None, 0
    World.account, World.keyboard, World.started_with = OLD, ("us", ""), ("us", "")
    World.pending_keyboard, World.armed = None, False
    for name in os.listdir(top):
        if name not in ("params", "stick.master"):
            os.unlink(f"{top}/{name}")
    shutil.copyfile(f"{top}/stick.master", P.device)
    ks = fl.new_keyslots(real_run(["cryptsetup", "luksUUID", P.device]).stdout.strip(), 1)
    real_write(P.keyslots, json.dumps(ks), 0o600)


def save():
    return ({n: open(f"{top}/{n}", "rb").read() for n in KEEP if os.path.exists(f"{top}/{n}")},
            {k: getattr(World, k) for k in ("account", "keyboard", "pending_keyboard", "armed", "started_with")})


def load(state):
    files, world = state
    for n in KEEP:
        if os.path.exists(f"{top}/{n}"):
            os.unlink(f"{top}/{n}")
    for n, data in files.items():
        with open(f"{top}/{n}", "wb") as f:
            f.write(data)
    for k, v in world.items():
        setattr(World, k, v)
    World.cut_at, World.actions = None, 0


def working():
    """Which of the passwords open the stick right now."""
    present = fl.slots(fl.header(P.device))
    return {name for name, pw in (("old", OLD), ("new", NEW))
            if any(fl.opens(P.device, n, pw) for n in present)}


def start(typed, keyboard=None):
    """The next start-up, with this password typed on this keyboard."""
    World.started_with = keyboard or World.keyboard
    pc.settle("someone", typed)


def settled(where, password, others=()):
    """Everything must agree on one password now. `others`: more keyslots allowed."""
    ks, present = fl.read_keyslots(), fl.slots(fl.header(P.device))
    found = []
    if os.path.exists(pc.JOURNAL):
        found.append("the journal is still there")
    if ks is None or ks["pending"] or ks["discard"]:
        found.append("keyslots.json isn't settled")
    elif not fl.opens(P.device, ks["password"], password):
        found.append("keyslots.json names the wrong keyslot")
    elif set(present) - {ks["password"], ks["recovery"]}:
        found.append(f"keyslots left over: {present}")
    if World.account != password:
        found.append("the account has another password")
    if World.pending_keyboard:
        found.append("a keyboard is still waiting")
    if fl.has_flag("keyslots-mismatch"):
        found.append("it reports a mismatch")
    for text in found:
        problems.append(f"{where}: {text}")


def every_cut(name, prepare, action, after):
    """Run `action`, cut at step 1, 2, 3...; look at each result with `after`."""
    cut = 0
    while True:
        cut += 1
        prepare()
        World.actions, World.cut_at = 0, cut
        finished = False
        try:
            action()
            finished = True
        except PowerCut:
            pass
        except (fl.LuksError, pc.Refused) as e:
            problems.append(f"{name}, cut {cut}: {e}")
        World.cut_at = None
        state = save()
        after(f"{name}, cut before step {cut}", state)
        if finished:
            print(f"{name}: {cut - 1} steps", flush=True)
            return
        if cut > 60:
            problems.append(f"{name}: never finishes")
            return


def refused(work, code, what):
    try:
        work()
        problems.append(f"{what}: accepted")
    except pc.Refused as e:
        if e.code != code:
            problems.append(f"{what}: refused with {e.code}, not {code}")


def pending(keyboard=("de", "")):
    fresh()
    pc.change("someone", OLD, NEW, *keyboard)


try:
    with open(f"{top}/pw", "wb") as f:
        f.write(OLD)
    with open(f"{top}/stick.master", "wb") as f:
        f.truncate(24 << 20)
    subprocess.run(["cryptsetup", "luksFormat", "--batch-mode", "--type", "luks2", *CHEAP.split(),
                    "--luks2-keyslots-size", "4m", "--key-slot", "1", f"{top}/stick.master", f"{top}/pw"],
                   check=True)

    # --- No cut at all: change, start with the new password ------------------------------
    pending()
    if working() != {"old", "new"} or not World.armed:
        problems.append("after a change, both passwords must work and the check start must be chosen")
    start(NEW, ("de", ""))
    settled("a change without trouble", NEW)
    if working() != {"new"} or World.keyboard != ("de", "") or not fl.has_flag("change-finished"):
        problems.append("a finished change must leave only the new password, with the new keyboard")
    if fl.read_keyslots()["generation"] != 2:
        problems.append("the generation must go up by one")

    # --- The new password typed at an ordinary start (old keyboard): that one stays -------
    pending()
    start(NEW, ("us", ""))
    settled("new password, old keyboard", NEW)
    if World.keyboard != ("us", ""):
        problems.append("the start-up keyboard became one the password was never typed on")

    # --- The old password used: both stay; then go back (PW-CH2) -----------------------------
    pending()
    start(OLD)
    if working() != {"old", "new"} or not fl.has_flag("change-unused") or World.account != OLD:
        problems.append("a start with the old password must keep both and say so")
    pc.use_new_password()
    try:
        pc.keep_old("someone", WRONG)
        problems.append("going back accepted a wrong password")
    except pc.Refused:
        pass
    pc.keep_old("someone", OLD)
    settled("going back", OLD)

    # --- Refusals change nothing ------------------------------------------------------------
    for current, new, code in ((WRONG, NEW, "WrongPassword"), (OLD, OLD, "SamePassword")):
        fresh()
        try:
            pc.change("someone", current, new, "us", "")
            problems.append(f"a change that must be refused ({code}) wasn't")
        except pc.Refused as e:
            if e.code != code:
                problems.append(f"refused with {e.code}, not {code}")
        settled(f"refused: {code}", OLD)

    # --- passwd in a terminal: put back, and said so once (audit G10) -------------------------------
    fresh()
    World.account = b"changed with passwd"
    for flagged in (True, False):
        start(OLD)
        settled("after passwd in a terminal", OLD)
        if fl.has_flag("password-matched") != flagged:
            problems.append(f"password-matched must be {flagged} after passwd in a terminal")

    # --- A wrong list of keyslots: hands off (PW-S3) ---------------------------------------------
    pending()
    ks = fl.read_keyslots()
    ks["password"] = ks["pending"]["old"] = 9
    fl.write_json(P.keyslots, ks)
    fl.remove_file(pc.JOURNAL)
    before = fl.slots(fl.header(P.device))
    start(NEW)
    if not fl.has_flag("keyslots-mismatch") or fl.slots(fl.header(P.device)) != before:
        problems.append("a wrong keyslots.json must be reported, and no keyslot touched")

    # --- Cuts. After each: a password works, and the next start settles everything ---------------------
    def look(where, state, first=("old", "new"), recovery=False):
        works = working()
        if not works & set(first):
            problems.append(f"{where}: LOCKED OUT (no password opens the stick)")
            return
        # The keyboards the next start can ask with, as the cut left them (taken
        # once here: each try below changes World before load() resets it).
        keyboards = {World.keyboard, World.pending_keyboard or World.keyboard}
        for name, password in (("old", OLD), ("new", NEW)):
            if name not in works:
                continue
            for keyboard in keyboards:
                load(state)
                start(password, keyboard)
                at = f"{where}, then the {name} password on {keyboard[0]}"
                if not working():
                    problems.append(f"{at}: LOCKED OUT")
                elif fl.has_flag("change-unused"):
                    if working() != {"old", "new"}:
                        problems.append(f"{at}: says both work, but they don't")
                    pc.keep_old("someone", password)
                    settled(at + ", then going back", password)
                else:
                    settled(at, password)
                    if World.keyboard != keyboard and name == "new":
                        problems.append(f"{at}: the keyboard is now {World.keyboard[0]}")
        # And with nothing known about what was typed: nothing may change.
        load(state)
        pc.settle("someone", None)
        if working() != works:
            problems.append(f"{where}: an unknown password changed the keyslots")

    every_cut("change the password", fresh, lambda: pc.change("someone", OLD, NEW, "de", ""), look)
    every_cut("finish the change", pending, lambda: start(NEW, ("de", "")), look)

    def unused():
        pending()
        start(OLD)
    every_cut("go back to the old password", unused, lambda: pc.keep_old("someone", OLD), look)

    # --- The recovery key ----------------------------------------------------------------------------------
    fresh()
    first = pc.create_recovery_key(OLD).encode()
    ks = fl.read_keyslots()
    groups = first.split(b" ")
    if len(first) != 29 or len(groups) != 6 or any(len(g) != 4 for g in groups) \
            or set(first) - set(b" " + pc.MODHEX.encode()):
        problems.append(f"the recovery key looks wrong: {len(first)} characters")
    if not fl.opens(P.device, ks["recovery"], first) or ks["recovery_confirmed"]:
        problems.append("the recovery key doesn't open its keyslot, or counts as confirmed too early")
    for typed, code in ((b"", "WrongRecoveryKey"), (b"zzzz", "WrongRecoveryKey")):
        refused(lambda t=typed: pc.confirm_recovery_key(t), code, f"confirming the recovery key with {typed!r}")
    if fl.read_keyslots()["recovery_confirmed"]:
        problems.append("the recovery key counts as written down though its last group was never typed")
    pc.confirm_recovery_key(groups[-1].upper() + b" ")
    if not fl.read_keyslots()["recovery_confirmed"]:
        problems.append("confirming the recovery key isn't remembered")
    with_key = save()

    # Started with it: the password is unknown, and a new one can be chosen.
    start(first)
    if not fl.has_flag("recovery-boot") or World.account != OLD:
        problems.append("a start with the recovery key must be noted and leave the account alone")
    # ... but only by someone who has that key: an unlocked screen isn't enough.
    def new_password(proof):
        pc.change("someone", b"", NEW, "us", "", recovery_start=True, proof=proof)
    recovery_start = save()
    refused(lambda: new_password(b""), "WrongRecoveryKey", "a new password after a recovery start, with no proof")
    refused(lambda: new_password(b"zzzz"), "WrongRecoveryKey", "a wrong last group")
    refused(lambda: new_password(groups[0]), "WrongRecoveryKey", "the first group instead of the last")
    refused(lambda: new_password(b"zzzz"), "WholeKeyNeeded", "the third wrong last group")
    refused(lambda: new_password(groups[-1]), "WholeKeyNeeded", "the right last group after three wrong ones")
    refused(lambda: new_password(first[:-1] + b"z"), "WrongRecoveryKey", "a whole key that is wrong")
    if not pc.whole_key_needed(fl.read_keyslots()):
        problems.append("the window isn't told to ask for the whole recovery key")
    if working() != {"old"} or pc.read_journal():
        problems.append("a refused proof changed something")
    new_password(first.upper().replace(b" ", b"  "))        # (as someone may type it)
    start(NEW)
    settled("new password after the whole recovery key", NEW)
    if pc.wrong_tries():
        problems.append("the wrong tries are still counted after the right key")
    load(recovery_start)
    new_password(groups[-1])
    start(NEW)
    settled("new password after the recovery key", NEW)
    if not fl.opens(P.device, fl.read_keyslots()["recovery"], first):
        problems.append("the recovery key must survive a password change")
    # Both passwords forgotten while a change waits: the recovery key still helps.
    load(with_key)
    pc.change("someone", OLD, WRONG, "us", "")
    start(first)
    new_password(groups[-1])
    start(NEW)
    settled("recovery key during a waiting change", NEW)

    def look_recovery(where, state):
        start(OLD)
        settled(where, OLD)
        ks = fl.read_keyslots()
        saved = pc.recovery_key(ks)
        if (ks["recovery"] is None) != (not os.path.exists(pc.RECOVERY_FILE)):
            problems.append(f"{where}: the saved recovery key and the keyslots disagree")
        elif saved and not fl.opens(P.device, ks["recovery"], saved):
            problems.append(f"{where}: the saved recovery key doesn't open the stick")
        if os.path.exists(pc.RECOVERY_FILE + ".new"):
            problems.append(f"{where}: a half-made recovery key is left over")
        if saved and saved != first and ks["recovery_confirmed"]:
            problems.append(f"{where}: a new recovery key nobody saw counts as written down")

    every_cut("make a recovery key", fresh, lambda: pc.create_recovery_key(OLD), look_recovery)
    every_cut("replace a recovery key", lambda: load(with_key), lambda: pc.create_recovery_key(OLD), look_recovery)
    every_cut("remove a recovery key", lambda: load(with_key), lambda: pc.remove_recovery_key(OLD), look_recovery)
finally:
    shutil.rmtree(top, ignore_errors=True)

for p in problems:
    print("PROBLEM:", p)
if problems:
    print(f"{len(problems)} problem(s), the first: {problems[0]}"[:300])
    sys.exit(1)
print("power cut before every single step: always a working password, and the next start settles everything")
