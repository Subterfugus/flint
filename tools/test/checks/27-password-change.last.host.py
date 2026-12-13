#!/usr/bin/env python3
# smoke-timeout: 2400
"""Runs on the BUILD PC while the VM is still running; restarts the VM about
six times (15 to 25 minutes) and leaves it as it was.

A password change the way a person does it, on the real stick, with passwords
typed at the real prompt (password-and-unlock.md §9, §10; tests PW-CH2, PW-CH3,
PW-R1, PW-S1, PW-S2, LA-1 for German):
  1. us -> German keyboard and a new password: typed on the one-time entry
     flint-check, then only the new one opens the stick
  2. another change, but the old password typed: both stay, then back to the old
  3. a recovery key, typed at the prompt while a change waits, then a new
     password without knowing the old one
All of it with the time zone of Los Angeles: the PC's clock shows local time,
and correcting it must not make the typed password run out.
Power cuts at every step: 23-password-change-powercuts.py."""
import os
import sys

sys.path.insert(0, os.path.join(os.environ["FLINT_DIR"], "tools", "test", "lib"))
import unlock_vm as vm
from unlock_vm import VMError, guest, helper, note, python

FIRST = "marble tulip 31 cargo"
SECOND = "lazy yodel 58 zebra"          # y and z are swapped on German keyboards
THIRD = "copper violin 44 meadow"


def german(text):
    """The physical keys for this text on a German keyboard."""
    return vm.us_keys(text.translate(str.maketrans("yz", "zy")))


def opens(password):
    out = python(f"print('slots', [n for n in fl.slots(fl.header(fl.device())) "
                 f"if fl.opens(fl.device(), n, {password.encode()!r})])", timeout=180)
    return "[]" not in out.splitlines()[-1]


def expect(what, yes=(), no=(), account=None, pending=False, layout=None):
    for password in yes:
        if not opens(password):
            note(f"{what}: '{password}' doesn't open the stick")
    for password in no:
        if opens(password):
            note(f"{what}: '{password}' still opens the stick")
    if account and "account True" not in python(
            f"print('account', fl.account_has_password('flint', {account.encode()!r}))"):
        note(f"{what}: the account has another password")
    status, error = helper("Status")
    if error:
        note(f"{what}: Status: {error}")
        return {}
    if bool(status["pending"]) != pending:
        note(f"{what}: pending is {status['pending']}")
    if status["mismatch"]:
        note(f"{what}: it reports a mismatch")
    if layout and status["layout"] != layout:
        note(f"{what}: the start-up keyboard is {status['layout']}")
    return status


def change(current, new, layout):
    answer, error = helper("ChangePassword", "ayayssbay", current, new, layout, "", False, "")
    if error or answer != "restart-needed":
        note(f"ChangePassword: {answer} {error}")


def wait_sync():
    guest("systemctl is-active --quiet graphical.target || sleep 20; "
          "journalctl -b -u flint-unlock-sync.service -o short-monotonic --no-pager | tail -n 4")


zone = ""
try:
    vm.prepare(FIRST)
    zone = guest("readlink /etc/localtime; ln -sfn /usr/share/zoneinfo/America/Los_Angeles "
                 "/etc/localtime").split()[0]
    expect("after setup", yes=[FIRST], account=FIRST, layout="us")

    # Refusals first: they must not change anything.
    for args, code in (((b"wrong one 12".decode(), SECOND, "us", "", False), "WrongPassword"),
                       ((FIRST, "password1", "us", "", False), "BadPassword"),
                       ((FIRST, "Elchgrüße 77 Schnee", "us", "", False), "BadPassword"),
                       ((FIRST, SECOND, "ru", "", False), "BadPassword"),
                       ((FIRST, FIRST, "us", "", False), "SamePassword")):
        _, error = helper("ChangePassword", "ayayssbay", *args, "")
        if not error.startswith(code):
            note(f"ChangePassword {args[1]!r} on {args[2]}: {error or 'accepted'}, not {code}")
    expect("after the refusals", yes=[FIRST], no=[SECOND], account=FIRST)

    # --- 1. A new password and a new keyboard -----------------------------------------------
    change(FIRST, SECOND, "de")
    expect("before the restart", yes=[FIRST, SECOND], account=SECOND, pending=True, layout="us")
    if not vm.prompt_start("change-keyboard", [german(SECOND)]):
        note("the new password on the German keyboard didn't start Flint")
        raise VMError("stopped after the first change")
    options = guest("cat /proc/cmdline")
    for wanted in ("flint.proof=change", "flint.kbd=de", "tries=0"):
        if wanted not in options:
            note(f"the one-time start lacks {wanted}")
    wait_sync()
    status = expect("after the new password", yes=[SECOND], no=[FIRST], account=SECOND, layout="de")
    if status.get("generation") != 2:
        note(f"the generation is {status.get('generation')}, not 2")
    guest("test -e /run/flint/change-finished && ! test -e /var/lib/flint/password-change.json "
          "&& grep -q 'flint.kbd=de ' /boot/grub/grub.cfg")

    # --- 2. The old password typed instead -------------------------------------------------------
    change(SECOND, THIRD, "de")
    if not vm.prompt_start("change-unused", [german(SECOND)]):
        raise VMError("the old password didn't start Flint during a change")
    wait_sync()
    status = expect("after the old password", yes=[SECOND, THIRD], account=SECOND, pending=True)
    if not status.get("change_unused"):
        note("a start with the old password isn't noticed")
    _, error = helper("KeepOldPassword", "ay", SECOND)
    if error:
        note(f"KeepOldPassword: {error}")
    expect("after going back", yes=[SECOND], no=[THIRD], account=SECOND)

    # --- 3. The recovery key ---------------------------------------------------------------------------
    key, error = helper("CreateRecoveryKey", "ay", SECOND)
    if error:
        raise VMError(f"CreateRecoveryKey: {error}")
    _, error = helper("ConfirmRecoveryKey", "ay", "zzzz")
    if not error.startswith("WrongRecoveryKey"):
        note(f"a wrong last group confirms the recovery key: {error or 'accepted'}")
    _, error = helper("ConfirmRecoveryKey", "ay", key.split(" ")[-1])
    if error:
        note(f"ConfirmRecoveryKey: {error}")
    change(SECOND, THIRD, "de")
    # Two wrong tries before, to see the hints (look at the screenshots).
    if not vm.prompt_start("recovery-key", [vm.us_keys("nope nope"), vm.us_keys("nope again"),
                                            vm.us_keys(key)]):
        raise VMError("the recovery key didn't start Flint")
    wait_sync()
    status = expect("after the recovery key", yes=[key], account=THIRD, pending=True)
    if not status.get("recovery_start"):
        note("a start with the recovery key isn't noticed")
    # An unlocked screen isn't enough: it takes the last group of the key.
    for proof in ("", "zzzz"):
        _, error = helper("ChangePassword", "ayayssbay", "", FIRST, "us", "", False, proof)
        if not error.startswith("WrongRecoveryKey"):
            note(f"a new password after a recovery start, with '{proof}' as the last group: {error or 'accepted'}")
    _, error = helper("ChangePassword", "ayayssbay", "", FIRST, "us", "", False, key.split(" ")[-1])
    if error:
        note(f"a new password after the recovery key: {error}")
    if not vm.prompt_start("after-recovery", [vm.us_keys(FIRST)]):
        raise VMError("the password chosen after the recovery key didn't start Flint")
    wait_sync()
    expect("in the end", yes=[FIRST, key], no=[SECOND, THIRD], account=FIRST, layout="us")
    _, error = helper("RemoveRecoveryKey", "ay", FIRST)
    if error:
        note(f"RemoveRecoveryKey: {error}")
    expect("without the recovery key", yes=[FIRST], no=[key])
except (VMError, ValueError, IndexError) as e:
    vm.screenshot("password-change-stopped")
    note(str(e))

try:
    if zone:
        guest(f"ln -sfn {zone} /etc/localtime")
    vm.restore()
    boot = vm.restart()
    if not vm.wait_up(boot, 240):
        note("the ordinary start afterwards never came up")
    vm.wait_desktop()
except VMError as e:
    note(f"putting things back: {e}")
vm.finish("changed the password and keyboard, went back, and used a recovery key, all typed at the real prompt")
