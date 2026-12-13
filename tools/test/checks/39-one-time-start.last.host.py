#!/usr/bin/env python3
# smoke-timeout: 900
"""Runs on the BUILD PC while the VM is still running. It restarts the VM twice
and leaves it running for the checks after it.

Does a start-up entry chosen with boot-once (packages/flint-boot) start exactly
once (first-boot-handover.md §8.3, updates-and-recovery.md §7.7; tests HO-4 and
UP-26)? It uses "flint-check", the entry that tries a changed password: it adds
a password to the stick (the VM's throwaway copy), restarts, types the password
at the real prompt, and looks at what was started. The restart after that must
be a normal one."""
import importlib.util
import os
import shlex
import sys
import time

FLINT_DIR = os.environ["FLINT_DIR"]
MODE = os.environ["FLINT_MODE"]
RESULTS = os.environ["FLINT_RESULTS"]
PASSWORD = "start-me-once-7"        # typed as on a US keyboard, which dev images use
KEY = "/etc/flint/factory.key"

spec = importlib.util.spec_from_file_location("vmctl", os.path.join(FLINT_DIR, "tools", "vm-ctl.py"))
vmctl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vmctl)
VMError = vmctl.VMError
problems = []


def done(status, text):
    print(text)
    sys.exit(status)


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


def guest(script, timeout=60):
    status, out, err = vmctl.agent_run(MODE, script, timeout=timeout)
    text = (out + err).decode("utf-8", "replace").strip()
    print(text)
    if status != 0:
        raise VMError(f"a command in the VM ended with status {status}: {text.splitlines()[-1] if text else '?'}")
    return out.decode("utf-8", "replace").strip()


def screenshot(name):
    try:
        vmctl.qmp(MODE, "screendump", {"filename": os.path.join(RESULTS, f"{name}.png"), "format": "png"})
    except VMError as e:
        print(f"no screenshot: {e}")


def restart():
    """Restart from inside, as Flint itself does. Returns the old boot's ID."""
    boot = guest("cat /proc/sys/kernel/random/boot_id")
    guest("systemd-run --quiet --on-active=1 systemctl reboot")
    return boot


def answering(old_boot):
    """Is the system up again after a restart?"""
    try:
        status, out, _ = vmctl.agent_run(MODE, "cat /proc/sys/kernel/random/boot_id", timeout=5, connect_wait=0)
    except VMError:
        return False
    return status == 0 and out.strip() and out.decode().strip() != old_boot


def wait_up(old_boot, seconds):
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        if answering(old_boot):
            return True
        time.sleep(2)
    return False


def cmdline():
    return guest("cat /proc/cmdline").split()


def chosen():
    return guest("grub-editenv /boot/grub/grubenv list | sed -n 's/^next_entry=//p'")


LUKS = "$(readlink -f \"$(/usr/lib/flint/own-disk --part 4)\")"
try:
    guest(f"""set -e
[ -e {KEY} ] || {{ echo 'this image has no factory key to add a password with'; exit 1; }}
printf %s {shlex.quote(PASSWORD)} > /run/flint-test.pass
cryptsetup luksAddKey --batch-mode --pbkdf pbkdf2 --pbkdf-force-iterations 1000 \
    --key-file {KEY} "{LUKS}" /run/flint-test.pass
rm /run/flint-test.pass
echo '{{"state": "pending-proof"}}' > /var/lib/flint/password-change.json
chmod 0600 /var/lib/flint/password-change.json
/usr/lib/flint/boot-once flint-check""", timeout=120)
    if chosen() != "flint-check":
        note("boot-once didn't choose flint-check")

    # --- The chosen start: it must ask for the password -------------------------------
    boot = restart()
    up = False
    for attempt in range(1, 4):
        # The prompt is there about 20 s after the restart; a start that needs
        # no password would be up after about 45 s.
        up = wait_up(boot, 80 if attempt == 1 else 5)
        if up:
            if attempt == 1:
                note("the start chosen with boot-once didn't ask for the password")
            break
        screenshot(f"one-time-start-{attempt}")
        print(f"typing the password (attempt {attempt})", flush=True)
        with vmctl.QMP(MODE) as q:
            vmctl.type_text(q, PASSWORD + "\n")
        up = wait_up(boot, 60)
        if up:
            break
    if not up:
        screenshot("one-time-start-failed")
        done(1, "the start chosen with boot-once never came up (see one-time-start-*.png)")
    options = cmdline()
    if "flint.proof=change" not in options:
        note("the entry chosen with boot-once was not the one that started")
    if not any(o.startswith("rd.luks.options=") and "tries=0" in o for o in options):
        note("the one-time start doesn't limit the password tries")
    if any(o.startswith("rd.luks.key=") for o in options):
        note("the one-time start can use a key file")
    if chosen():
        note("the choice is still there after the one-time start")

    # --- The next start is the normal one ------------------------------------------------
    guest("rm /var/lib/flint/password-change.json; update-grub 2>&1 | tail -n 3", timeout=120)
    boot = restart()
    if not wait_up(boot, 240):
        screenshot("one-time-start-after-failed")
        done(1, "the start after the one-time one never came up")
    if any(o.startswith("flint.proof=") for o in cmdline()):
        note("the one-time entry started twice")

    # --- As it was: the password removed, the desktop up, flint-unplugd on duty --------------
    guest(f"""set -e
printf %s {shlex.quote(PASSWORD)} | cryptsetup luksRemoveKey --batch-mode "{LUKS}" -
for i in {{1..120}}; do
    systemctl is-active --quiet flint-unplugd && systemctl is-active --quiet graphical.target && exit 0
    sleep 1
done
echo 'the system did not finish starting'; exit 1""", timeout=150)
except VMError as e:
    note(str(e))

if problems:
    done(1, "; ".join(problems))
done(0, "boot-once started flint-check once, with the password typed at the prompt; the next start was normal")
