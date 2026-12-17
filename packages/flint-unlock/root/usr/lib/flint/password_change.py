"""Flint: changing the password, and the recovery key, without ever risking
the way in (docs/design/password-and-unlock.md §9, §10, §17).

The idea: the new password gets a keyslot of its own next to the old one. Both
open the stick until the new one has been typed at a real start-up prompt.
Only then is the old one removed. /var/lib/flint/password-change.json says how
far a change got, and settle() finishes or undoes it at the next start.

States in the journal:
  adding         the new keyslot is being made; nobody was told it works
  added          it works and is listed; the account and keyboard are following
  pending-proof  all prepared; waits for the new password at a start-up prompt
  finishing      the new password was typed at start-up; the old one is going
  undoing        the user (or a fault) went back; the new one is going

Used by unlock-sync (at start-up) and unlock-helper (for the Password app).
"""
import contextlib
import hmac
import os
import re
import secrets
import subprocess

import flint_luks as fl
import password_rules
from flint_luks import LuksError, log

JOURNAL = "/var/lib/flint/password-change.json"
RECOVERY_FILE = "/var/lib/flint/recovery-key"
RECOVERY_TRIES = "/var/lib/flint/recovery-tries"    # how often its last group was typed wrong
TRIES = 3
BOOT_KEYBOARD = "/usr/lib/flint/boot-keyboard"
BOOT_ONCE = "/usr/lib/flint/boot-once"

# Letters that sit in the same place on QWERTY, QWERTZ and AZERTY keyboards.
MODHEX = "cbdefghijklnrtuv"


class Refused(Exception):
    """The request can't be done. `code` is a D-Bus error name's last part."""

    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


def tool(*args, timeout=900):
    """Run one of Flint's own commands; LuksError with its last line if it fails."""
    return fl.run(list(args), timeout=timeout)


def read_journal():
    """The unfinished change, or None.

    A journal without both keyslot numbers isn't ours to act on: nothing can
    be finished or undone from it, so no keyslot is ever touched because of it."""
    j = fl.read_json(JOURNAL)
    if j is None or not isinstance(j.get("old"), int) or not isinstance(j.get("new"), int):
        return None
    if j["old"] == j["new"] or j.get("state") not in (
            "adding", "added", "pending-proof", "finishing", "undoing"):
        return None
    return j


def write_journal(j, state):
    j["state"] = state
    fl.write_json(JOURNAL, j)


def boot_keyboard_now():
    """(layout, variant) that the start-up prompt uses by default."""
    return tuple((tool(BOOT_KEYBOARD, "current", timeout=30).stdout.strip() + ":").split(":")[:2])


def keyboard_of_this_start():
    """(layout, variant) the password was typed on at this start."""
    found = None
    for a in fl.kernel_args():
        if a.startswith("flint.kbd="):
            found = a.split("=", 1)[1]      # the last one counts
    if found is None:
        return boot_keyboard_now()
    return tuple((found + ":").split(":")[:2])


def arm_check_start():
    """Next start only: ask with the new keyboard and the "type the new one" hint."""
    tool(BOOT_ONCE, "flint-check", timeout=300)


def disarm():
    try:
        tool(BOOT_ONCE, "--clear", timeout=300)
    except LuksError as e:
        log(f"password change: {e}")    # harmless: the entry only adds a hint


# --- The change itself (Password app) ---------------------------------------------------

def change(user, current, new, layout, variant, recovery_start=False, progress=lambda stage: None, proof=b""):
    """Prepare a password change. Afterwards both passwords open the stick.

    Without the current password only after a start with the recovery key, and
    then `proof` must show that whoever asks has that key: see prove_recovery_key().
    The caller holds the LUKS lock. Raises Refused (nothing changed) or
    LuksError (undone again, or finished undoing at the next start)."""
    dev = fl.device()
    ks, hdr = checked_keyslots(dev)
    unfinished = read_journal()
    if (ks["pending"] or unfinished) and not recovery_start:
        raise Refused("AlreadyPending", "A password change is already waiting for a restart.")
    old = ks["password"]
    progress("checking")
    if recovery_start and not current:
        # Started with the recovery key. The typed one leaves the keyring after
        # a moment, so the copy Flint keeps is what opens the header.
        key, key_slot = prove_recovery_key(dev, ks, proof), ks["recovery"]
        if not fl.opens(dev, key_slot, key):
            raise Refused("WrongPassword", "The recovery key can't be used for this.")
        if unfinished:
            # Neither the old nor the waiting new password was remembered:
            # drop the waiting one and start afresh.
            undo(dev, unfinished, key, key_slot, user, None)
            ks, hdr = checked_keyslots(dev)
    elif unfinished:
        raise Refused("AlreadyPending", "A password change is already waiting for a restart.")
    else:
        key, key_slot = current, old
        if not fl.opens(dev, old, current):
            raise Refused("WrongPassword", "That isn't your current password.")
    if fl.opens(dev, old, new):
        raise Refused("SamePassword", "That's already your password. Choose a different one.")

    old_layout, old_variant = boot_keyboard_now()
    new_keyboard = (layout, variant) != (old_layout, old_variant)
    j = {"old": old, "new": fl.free_slot(hdr), "layout": layout, "variant": variant,
         "old_layout": old_layout, "old_variant": old_variant}
    write_journal(j, "adding")
    try:
        progress("adding")
        fl.add_slot(dev, j["new"], new, key, key_slot)
        fl.set_priority(dev, j["new"], "prefer")
        fl.set_priority(dev, old, "normal")
        ks["pending"] = {"old": old, "new": j["new"]}
        fl.write_keyslots(ks)
        write_journal(j, "added")
        if new_keyboard:
            progress("keyboard")
            tool(BOOT_KEYBOARD, "pending", layout, variant)
        progress("finishing")
        fl.set_account_password(user, new)
        try:
            arm_check_start()
        except LuksError:
            # Without the one-time entry the next start is an ordinary one.
            # That's fine, unless the password needs the new keyboard.
            if new_keyboard:
                raise
            log("password change: no one-time start-up entry; the normal one works too")
        write_journal(j, "pending-proof")
    except (LuksError, OSError, subprocess.SubprocessError) as e:
        log(f"password change: {e}; undoing it")
        # Undo with what the caller gave us. After a recovery start only the
        # recovery key is in hand; the old password's keyslot stays either way.
        undo(dev, j, key, key_slot, user, current or None)
        raise LuksError("The password couldn't be changed. Your old password is still the one to use.") from e
    fl.run_hooks("password-pending")


def use_new_password():
    """The old password was used at the last start: ask for the new one next time."""
    j = read_journal()
    if j is None or j["state"] not in ("pending-proof", "finishing"):
        raise Refused("NotPending", "There is no password change waiting.")
    write_journal(j, "pending-proof")
    arm_check_start()


def keep_old(user, old_password):
    """Go back to the old password (the caller holds the lock)."""
    j = read_journal()
    if j is None:
        raise Refused("NotPending", "There is no password change waiting.")
    dev = fl.device()
    if j["old"] not in fl.slots(fl.header(dev)) or not fl.opens(dev, j["old"], old_password):
        raise Refused("WrongPassword", "That isn't your old password.")
    undo(dev, j, old_password, j["old"], user, old_password)
    fl.run_hooks("password-kept")


def undo(dev, j, key, key_slot, user, account_password):
    """Remove the new keyslot and everything prepared for it. Repeatable.

    `key` opens `key_slot`, which isn't the new one."""
    write_journal(j, "undoing")
    fl.set_priority(dev, j["old"], "prefer")
    fl.kill_slot(dev, j["new"], key_slot, key)
    if account_password:
        fl.set_account_password(user, account_password)
    tool(BOOT_KEYBOARD, "abort")
    if (j.get("old_layout"), j.get("old_variant")) != boot_keyboard_now() and j.get("old_layout"):
        # The new keyboard was already the default (power went while finishing).
        tool(BOOT_KEYBOARD, "set", j["old_layout"], j.get("old_variant") or "")
    ks = fl.read_keyslots()
    if ks is not None:
        ks["pending"] = None
        fl.write_keyslots(ks)
    fl.remove_file(JOURNAL)
    disarm()


def finish(dev, j, user, password):
    """The new password was just typed at a start-up prompt. Repeatable."""
    write_journal(j, "finishing")
    wanted = (j.get("layout") or "", j.get("variant") or "")
    kept_keyboard = ""
    if wanted[0] and wanted != boot_keyboard_now():
        if keyboard_of_this_start() == wanted:
            # First, so that from here on every start uses a keyboard on which
            # the password that stays was really typed.
            tool(BOOT_KEYBOARD, "commit")
        else:
            # Typed with the old keyboard (an ordinary start): that's the one
            # it's proven on, so that's the one that stays.
            tool(BOOT_KEYBOARD, "abort")
            kept_keyboard = password_rules.layout_name(*boot_keyboard_now())
    else:
        tool(BOOT_KEYBOARD, "abort")
    fl.kill_slot(dev, j["old"], j["new"], password)
    fl.set_priority(dev, j["new"], "prefer")
    fl.set_account_password(user, password)
    ks = fl.read_keyslots() or fl.new_keyslots(fl.luks_uuid(dev), j["new"])
    if ks["password"] != j["new"]:
        ks["generation"] += 1
    ks["password"], ks["pending"] = j["new"], None
    fl.write_keyslots(ks)
    fl.remove_file(JOURNAL)
    disarm()
    fl.run_hooks("password")
    fl.set_flag("change-finished", kept_keyboard)


# --- At every start (unlock-sync) -----------------------------------------------------------

def settle(user, typed):
    """Match everything to the password typed at this start.

    `typed` is that password, or None if it isn't known (it expired, or
    nobody typed one). The caller holds the LUKS lock."""
    for flag in ("change-unused", "change-finished", "change-undone", "recovery-boot",
                 "keyslots-mismatch", "password-matched"):
        fl.clear_flag(flag)
    ks = fl.read_keyslots()
    if ks is None:
        log("unlock-sync: no list of keyslots, so there's nothing to match")
        if os.path.exists(fl.Paths.keyslots):
            fl.set_flag("keyslots-mismatch")
        return
    j = read_journal()
    if typed is None:
        log("unlock-sync: the password typed at start-up isn't known; nothing to do"
            + (" (a password change is still waiting)" if j else ""))
        return
    # The everyday case: nothing is unfinished and the account matches.
    busy = j or ks["pending"] or ks["discard"] or os.path.exists(RECOVERY_FILE + ".new")
    if not busy and fl.account_has_password(user, typed):
        return

    dev = fl.device()
    hdr = fl.header(dev)
    wrong = fl.keyslots_match(ks, dev, hdr, extra=(j["old"], j["new"]) if j else ())
    if wrong:
        log(f"unlock-sync: {wrong}; changing nothing")
        fl.set_flag("keyslots-mismatch")
        return
    if j is None and ks["pending"]:
        # The journal is removed last, so this only happens if someone deleted it.
        pending = ks["pending"]
        j = {"old": pending["old"], "new": pending["new"], "state": "pending-proof"}

    candidates = [j["new"], j["old"]] if j else [ks["password"]]
    if ks["recovery"] is not None:
        # A recovery key is recognisable, so try its keyslot first then.
        if looks_like_recovery_key(typed):
            candidates.insert(0, ks["recovery"])
        else:
            candidates.append(ks["recovery"])
    opened = fl.which_slot(dev, typed, candidates)
    if opened is None:
        log("unlock-sync: what was typed opens no keyslot on the list; changing nothing")
        return
    if opened == ks["recovery"]:
        log("unlock-sync: started with the recovery key; the password stays as it is")
        fl.remove_file(RECOVERY_TRIES)      # (all of it was typed, so it's there)
        fl.set_flag("recovery-boot")
    elif j is None:
        if not fl.account_has_password(user, typed):
            fl.set_account_password(user, typed)
            fl.set_flag("password-matched")     # not silently (audit G10)
            log("unlock-sync: account password re-synced with the start-up password")
    elif opened == j["new"]:
        finish(dev, j, user, typed)
        log("unlock-sync: the new password is now the only one")
    elif j["state"] in ("pending-proof", "finishing"):
        # Both still work. The account follows the one that was typed, so the
        # lock screen takes it, and the Password app asks what to do.
        fl.set_account_password(user, typed)
        fl.set_flag("change-unused")
        log("unlock-sync: started with the old password; the new one still waits")
    else:
        undo(dev, j, typed, opened, user, typed)
        fl.run_hooks("password-kept")
        fl.set_flag("change-undone")
        log("unlock-sync: undid a password change that power loss had interrupted")
    settle_recovery(dev, opened, typed)


def settle_recovery(dev, opened, typed):
    """Finish making or removing a recovery key that power loss interrupted."""
    ks = fl.read_keyslots()
    if ks is None:
        return
    new_file = RECOVERY_FILE + ".new"
    if os.path.exists(new_file):
        with open(new_file, "rb") as f:
            key = f.read()
        if ks["recovery"] is not None and key and fl.which_slot(dev, key, [ks["recovery"]]) is not None:
            fl.rename_file(new_file, RECOVERY_FILE)
        else:
            fl.remove_file(new_file)
    if ks["recovery"] is None:
        fl.remove_file(RECOVERY_FILE)
    if opened in ks["discard"] or opened not in fl.slots(fl.header(dev)):
        return      # can't prove that another way in stays; next time
    for slot in list(ks["discard"]):
        if slot not in (ks["password"], ks["recovery"]):
            fl.kill_slot(dev, slot, opened, typed)
    if ks["discard"]:
        ks["discard"] = []
        fl.write_keyslots(ks)
        refresh_hints()
        fl.run_hooks("recovery-key")


# --- The recovery key --------------------------------------------------------------------------

def make_recovery_text():
    """24 letters in six groups of four: 96 random bits."""
    return " ".join("".join(secrets.choice(MODHEX) for _ in range(4)) for _ in range(6))


def looks_like_recovery_key(typed):
    return len(typed) == 29 and typed.count(b" ") == 5


def recovery_key(ks):
    if ks["recovery"] is None:
        return None
    try:
        with open(RECOVERY_FILE, "rb") as f:
            return f.read() or None
    except OSError:
        return None


def wrong_tries():
    """How often the last group was typed wrong, over all starts."""
    try:
        with open(RECOVERY_TRIES, encoding="ascii") as f:
            return int(f.read())
    except FileNotFoundError:
        return 0
    except (OSError, ValueError):
        return TRIES


def whole_key_needed(ks):
    """Isn't the last group enough to show that someone has the recovery key?"""
    return ks is not None and ks["recovery"] is not None and (wrong_tries() >= TRIES or recovery_key(ks) is None)


def prove_recovery_key(dev, ks, typed):
    """Does whoever asks have the recovery key in front of them? Returns the key.

    An unlocked screen must not be enough to set a new password, or to say that
    the key was written down. Its last group is enough (4 letters, compared with
    the copy Flint keeps), but only for three wrong tries, counted before each
    look and across restarts. Then it takes the whole key, and its own keyslot
    says whether it's right."""
    if ks["recovery"] is None:
        raise Refused("NoRecoveryKey", "There is no recovery key.")
    letters = re.sub(rb"[\s-]", b"", typed).lower()
    if len(letters) > 4:
        key = b" ".join(letters[i:i + 4] for i in range(0, len(letters), 4))
        if len(letters) != 24 or not fl.opens(dev, ks["recovery"], key):
            raise Refused("WrongRecoveryKey", "That isn't your recovery key. It has 24 letters, in 6 groups of 4.")
        fl.remove_file(RECOVERY_TRIES)
        return key
    if not letters:
        raise Refused("WrongRecoveryKey", "Type the last group of your recovery key.")
    saved, tries = recovery_key(ks), wrong_tries()
    if saved is None or tries >= TRIES:
        raise Refused("WholeKeyNeeded", "Please type your whole recovery key, all 6 groups.")
    fl.write_file(RECOVERY_TRIES, f"{tries + 1}\n", 0o600)
    if not hmac.compare_digest(saved.split(b" ")[-1], letters):
        if tries + 1 >= TRIES:
            raise Refused("WholeKeyNeeded", "That isn't the last group of your recovery key. To be sure that it's you, "
                          "Flint now needs the whole key, all 6 groups.")
        raise Refused("WrongRecoveryKey", "That isn't the last group of your recovery key. Look at the paper you "
                      "wrote it on: it's the last 4 letters.")
    fl.remove_file(RECOVERY_TRIES)
    return saved


def checked_keyslots(dev):
    """keyslots.json and the header, if they agree; else Refused."""
    ks = fl.read_keyslots()
    if ks is None:
        raise Refused("NotReady", "This stick wasn't set up by Flint's first setup, so its password can't be changed here.")
    hdr = fl.header(dev)
    j = read_journal()
    wrong = fl.keyslots_match(ks, dev, hdr, extra=(j["old"], j["new"]) if j else ())
    if wrong:
        log(f"keyslots: {wrong}")
        fl.set_flag("keyslots-mismatch")
        raise Refused("Unexpected", "Flint found something unexpected about how your stick is locked. "
                      "Your files are fine. Back up Flint now, and don't change your password "
                      "until this message goes away.")
    return ks, hdr


def need_password(dev, ks, current):
    if not fl.opens(dev, ks["password"], current):
        raise Refused("WrongPassword", "That isn't your current password.")


def create_recovery_key(current):
    """Make a recovery key (replacing an older one) and return it."""
    dev = fl.device()
    ks, hdr = checked_keyslots(dev)
    if ks["pending"]:
        raise Refused("AlreadyPending", "Restart Flint to finish changing your password first.")
    need_password(dev, ks, current)
    key, slot, older = make_recovery_text(), fl.free_slot(hdr), ks["recovery"]
    # Listed as "to be removed" until it's complete: see settle_recovery().
    ks["discard"] = sorted({*ks["discard"], slot})
    fl.write_keyslots(ks)
    try:
        fl.add_slot(dev, slot, key.encode(), current, ks["password"])
        fl.write_file(RECOVERY_FILE + ".new", key, 0o600)
    except (LuksError, OSError):
        fl.kill_slot(dev, slot, ks["password"], current)
        fl.remove_file(RECOVERY_FILE + ".new")
        ks["discard"] = [n for n in ks["discard"] if n != slot]
        fl.write_keyslots(ks)
        raise
    ks["recovery"], ks["recovery_confirmed"] = slot, False
    ks["discard"] = [n for n in ks["discard"] if n != slot]
    if older is not None:
        ks["discard"].append(older)
    # Counted in the same write that makes it this stick's key: the spares have
    # another one (or none) from now on, even if the power goes before the
    # hooks below tell Back up Flint (first-use review, finding 2).
    count_recovery_change(ks)
    fl.write_keyslots(ks)
    fl.rename_file(RECOVERY_FILE + ".new", RECOVERY_FILE)
    fl.remove_file(RECOVERY_TRIES)
    empty_discard(dev, ks, current)
    refresh_hints()
    fl.run_hooks("recovery-key")
    return key


def confirm_recovery_key(typed):
    """The user typed the last group: they have the key on paper."""
    ks = fl.read_keyslots()
    if ks is None or ks["recovery"] is None:
        raise Refused("NoRecoveryKey", "There is no recovery key.")
    prove_recovery_key(fl.device(), ks, typed)
    ks["recovery_confirmed"] = True
    fl.write_keyslots(ks)


def remove_recovery_key(current):
    dev = fl.device()
    ks, _ = checked_keyslots(dev)
    if ks["recovery"] is None:
        raise Refused("NoRecoveryKey", "There is no recovery key.")
    need_password(dev, ks, current)
    ks["discard"] = sorted({*ks["discard"], ks["recovery"]})
    ks["recovery"], ks["recovery_confirmed"] = None, True
    count_recovery_change(ks)
    fl.write_keyslots(ks)
    fl.remove_file(RECOVERY_FILE)
    fl.remove_file(RECOVERY_TRIES)
    empty_discard(dev, ks, current)
    refresh_hints()
    fl.run_hooks("recovery-key")


def count_recovery_change(ks):
    """One more recovery key made, replaced or removed (keyslots.json's
    "recovery_generation"). Holds no part of any key."""
    count = ks.get("recovery_generation")
    ok = isinstance(count, int) and not isinstance(count, bool) and count >= 0
    ks["recovery_generation"] = (count if ok else 0) + 1


def empty_discard(dev, ks, current):
    for slot in ks["discard"]:
        fl.kill_slot(dev, slot, ks["password"], current)
    ks["discard"] = []
    fl.write_keyslots(ks)


def refresh_hints():
    """The start-up prompt mentions the recovery key only if there is one."""
    with contextlib.suppress(LuksError):
        tool(BOOT_KEYBOARD, "hints")
