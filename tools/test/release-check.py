#!/usr/bin/env python3
"""Goes through the RELEASE image itself, as its first owner does.

Usage:  tools/test/release-check.py [--image out/flint-<version>.img] [options]

Every other test runs on a dev image, which signs in by itself and skips first
setup. So nobody had ever tested what a person gets: the release image of the
first real-PC trial (2026-12-12) was only clicked through by hand, once. This
starts that very file as a 115 GB stick as slow as a cheap flash drive, and

  1. does first setup through the real screens, with the keyboard
  2. types the password at the real prompt (it must be the drawn box)
  3. waits for the desktop, then uses it for a quarter of an hour: Start menu,
     Files, Settings, App Store, by keyboard
  4. switches the PC off, starts it again, types the password, and switches it off
  5. opens the disk with that password (read-only; needs sudo, asks for it
     before the long part starts) and reads Flint's own log of those starts

There is no test agent in a release image, so it looks at the screen only: it
knows the password box, notices when a picture changes and when it stands still,
and counts what the stick reads and writes. What it can't judge is for you: look
through the pictures (NN-*.png), about fifteen.

It takes one to two hours and up to 60 GB in out/. Results: out/test/release-<time>/,
the table in summary.txt. Exit status 1 if anything failed. A release needs a
pass; tools/release/decisions-gate.py looks at the same image from the inside."""
import argparse
import datetime
import glob
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FLINT_DIR = os.path.abspath(os.path.join(HERE, "..", ".."))
PASSWORD = "walnut ferry 62 bamboo"
GB = 10 ** 9

parser = argparse.ArgumentParser(prog="tools/test/release-check.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--image", help="the release image (default: the newest out/flint-<version>.img)")
parser.add_argument("--mode", default="uefi-sb", choices=("uefi-sb", "uefi", "bios"))
parser.add_argument("--stick", default="flash-cheap", help="tools/stick-speed.py list; 'off' = fast")
parser.add_argument("--stick-size", type=int, default=115, metavar="GB")
parser.add_argument("--memory", default="4096", metavar="MB")
parser.add_argument("--minutes", type=int, default=15, help="how long to use the desktop (default 15)")
parser.add_argument("--no-disk", action="store_true", help="leave out step 5, which needs sudo")
parser.add_argument("--keep", action="store_true", help="keep the VM's disk afterwards (for --keep of run-vm.sh)")
args = parser.parse_args()

if not args.image:
    found = sorted(glob.glob(os.path.join(FLINT_DIR, "out", "flint-[0-9]*.img")), key=os.path.getmtime)
    if not found:
        parser.error("no release image in out/: sudo FLINT_DEV=0 ./build.sh, or --image FILE")
    args.image = found[-1]
args.image = os.path.abspath(args.image)
if not os.path.isfile(args.image):
    parser.error(f"no such image: {args.image}")
if "-DEV-" in os.path.basename(args.image):
    parser.error("that is a dev image; this is for release images (smoke.py tests the others)")
results = os.path.join(FLINT_DIR, "out", "test", f"release-{datetime.datetime.now():%Y%m%d-%H%M%S}")
os.makedirs(results)

# What the shared helpers expect.
os.environ.update(FLINT_DIR=FLINT_DIR, FLINT_MODE=args.mode, FLINT_RESULTS=results, FLINT_IMAGE=args.image,
                  FLINT_STICK=args.stick, FLINT_SCREENS="1")
sys.path.insert(0, os.path.join(HERE, "lib"))
import limits      # noqa: E402
import log_watch   # noqa: E402
import setup_vm as sv   # noqa: E402
import unlock_vm as vm  # noqa: E402
from unlock_vm import VMError, vmctl  # noqa: E402

rows, pictures = [], 0
sv.MEMORY = args.memory


def say(text):
    print(f"[{datetime.datetime.now():%H:%M:%S}] {text}", flush=True)


def row(name, good, text):
    rows.append((name, "PASS" if good else "FAIL", text))
    say(f"{rows[-1][1]}  {name}: {text}")


def timed(name, limit, value, unit="s"):
    late = limits.over(limit, value)
    row(name, not late, late or f"{value:.0f} {unit} (limit {limits.LIMITS[limit]})")


def picture(name):
    global pictures
    pictures += 1
    vm.screenshot(f"{pictures:02d}-{name}")


# --- The screen --------------------------------------------------------------------------

def look():
    """The screen as rough gray values, 64 by 36: enough to see that something
    changed, too little to be bothered by a clock."""
    path = os.path.join(results, "now.ppm")
    try:
        vmctl.qmp(args.mode, "screendump", {"filename": path, "format": "ppm"})
        with open(path, "rb") as f:
            _, width, height, _ = (f.readline() + f.readline() + f.readline()).split()
            data = f.read()
    except (VMError, OSError, ValueError):
        return None
    finally:
        if os.path.exists(path):
            os.unlink(path)
    width, height = int(width), int(height)
    if len(data) < width * height * 3:
        return None
    cells = []
    for y in range(36):
        for x in range(64):
            total = count = 0
            for dy in (0.2, 0.5, 0.8):
                for dx in (0.2, 0.5, 0.8):
                    at = (int((y + dy) * height / 36) * width + int((x + dx) * width / 64)) * 3
                    total += data[at] + data[at + 1] + data[at + 2]
                    count += 3
            cells.append(total // count)
    return cells


def differs(a, b, cells=12):
    """Do at least this many of the 2304 places look different?"""
    if a is None or b is None or len(a) != len(b):
        return a is not b
    return sum(abs(x - y) > 12 for x, y in zip(a, b)) >= cells


def change(before, seconds, cells=12):
    """Seconds until the screen no longer looks like `before`; None: it stays."""
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        now = look()
        if now is not None and differs(before, now, cells):
            return time.monotonic() - start
        time.sleep(0.2)
    return None


def still(quiet=6, seconds=180):
    """Until the screen has stood still for `quiet` seconds."""
    start = since = time.monotonic()
    before = look()
    while time.monotonic() - start < seconds:
        time.sleep(1)
        now = look()
        if differs(before, now):
            before, since = now, time.monotonic()
        elif time.monotonic() - since >= quiet:
            return True
    return False


def press(*combos):
    with vmctl.QMP(args.mode) as q:
        for combo in combos:
            vmctl.press(q, combo)


def write(text):
    press(*vm.us_keys(text))


def step(name, *combos, quiet=6):
    """Photograph a setup screen, press the keys that lead on, and wait for the next."""
    picture(name)
    before = look()
    press(*combos)
    if change(before, 60 * vm.SLOW) is None:
        raise VMError(f"setup: nothing happens on the screen '{name}' (see its picture)")
    still(quiet)


def prompt(what, seconds):
    """Until the drawn password box is there. False (and a failed row): plain text,
    or nothing at all."""
    begun = time.monotonic()
    while time.monotonic() - begun < seconds:
        if vm.prompt_shown():
            time.sleep(1)
            picture(f"{what}-password-box")
            row(f"{what}: the password box is drawn", True, f"after {time.monotonic() - begun:.0f} s")
            return True
        time.sleep(1)
    picture(f"{what}-no-password-box")
    row(f"{what}: the password box is drawn", False, f"not seen within {seconds:.0f} s (see the picture)")
    return False


def lead_on_until_prompt(what, seconds):
    """Press Enter whenever the screen stands still for a while, until the PC has
    restarted into the password prompt."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        since, before = time.monotonic(), look()
        while time.monotonic() - since < 40:
            if vm.prompt_shown():
                return prompt(what, 5)
            time.sleep(2)
            now = look()
            if differs(before, now):
                since, before = time.monotonic(), now
            if time.monotonic() > end:
                break
        press("ret")
    return prompt(what, 5)


def sign_in(what):
    """Type the password; seconds until a desktop stands still on the screen."""
    vm.keys(vm.us_keys(PASSWORD))
    entered = time.monotonic()
    gone = look()
    # The box goes, the start-up picture stays for a while, then the desktop comes:
    # bright or colourful, and it fills the screen down to the taskbar. Start-up
    # messages can fill it too, when Plymouth crashes at its end: text on pure
    # black, which no desktop of Flint's is.
    while time.monotonic() - entered < 900:
        now = look()
        if now and differs(gone, now, 700) and not vm.prompt_shown():
            bottom = now[-64:]
            black = sum(value < 8 for value in now) > len(now) // 2
            if not black and max(bottom) - min(bottom) > 25 and still(4, 60):
                took = time.monotonic() - entered - 4
                picture(f"{what}-desktop")
                timed(f"{what}: password to desktop", "password_to_desktop_s", took)
                return
        time.sleep(1)
    picture(f"{what}-no-desktop")
    raise VMError(f"{what}: no desktop within 15 minutes after the password")


def changed_places(a, b):
    if a is None or b is None or len(a) != len(b):
        return -1
    return sum(abs(x - y) > 12 for x, y in zip(a, b))


def open_app(typed):
    """Windows key, type a name, Enter. How long until the first sign, and until the
    window stands still."""
    desktop = before = look()
    press("meta_l")
    menu = change(before, 30)
    if menu is None:
        row(f"'{typed}' from the Start menu", False, "the Start menu doesn't open within 30 s")
        return
    timed(f"Start menu opens (for '{typed}')", "sign_of_life_s", menu)
    write(typed)
    still(3, 30)
    picture(f"search-{typed}")
    before = look()
    start = time.monotonic()
    press("ret")
    if change(before, 10, 60) is None:
        row(f"'{typed}' from the Start menu", False, "nothing happens after Enter")
        return
    still(1, 10)                            # the menu has gone
    before = look()
    # A quick window (Files often) is there already while the menu closes: then
    # the screen no longer looks like the desktop did before the menu opened.
    # Otherwise, wait for one to come.
    if differs(desktop, before, 150):
        opened = time.monotonic() - start
    else:
        came = change(before, limits.LIMITS["any_window_s"], 150)
        opened = None if came is None else time.monotonic() - start
    still(4, 60)
    picture(f"app-{typed}")
    say(f"  ('{typed}': {changed_places(desktop, before)} of 2304 places changed by the time the menu had gone, "
        f"{changed_places(before, look())} after that)")
    row(f"'{typed}' from the Start menu", opened is not None,
        f"a window after about {opened:.0f} s" if opened is not None
        else "no window was seen to open: look at the picture")


def switch_off():
    """The PC's power button; the question it asks is answered with Enter."""
    vmctl.qmp(args.mode, "system_powerdown")
    begun = time.monotonic()
    time.sleep(4)
    picture("power-button")
    while sv.pid() and time.monotonic() - begun < 300:
        try:
            press("ret")
        except VMError:
            pass
        time.sleep(5)
    if sv.pid():
        picture("still-on")
        raise VMError("the PC doesn't switch off within 5 minutes")
    row("switching off", time.monotonic() - begun < 150, f"took {time.monotonic() - begun:.0f} s")


# --- The whole way --------------------------------------------------------------------------

def setup():
    if not still(15, 900):
        raise VMError("the first screen of setup never stands still")
    step("language", "ret")
    step("country", "ret", quiet=10)
    step("keyboard", "ret", quiet=10)
    step("try-keyboard", "ret", quiet=10)
    press(*vm.us_keys(PASSWORD), "tab", "tab", "tab", *vm.us_keys(PASSWORD))
    time.sleep(2)
    step("password", "ret")
    begun = time.monotonic()
    if not lead_on_until_prompt("setup's password check", 1800):
        raise VMError("setup doesn't reach its password check")
    before = look()
    vm.keys(vm.us_keys(PASSWORD))
    change(before, 60)
    time.sleep(20)
    if not still(15, 600):
        raise VMError("no screen after the password check")
    press(*vm.us_keys("Quillon"))
    time.sleep(2)
    step("name", "ret")
    step("place", "ret")
    step("look", "ret")
    step("privacy", "ret")
    picture("setup-securing")
    if not lead_on_until_prompt("after setup", 3 * 3600):
        raise VMError("setup never ends in a restart with the password prompt")
    timed("setup, from the password on", "setup_total_min", (time.monotonic() - begun) / 60, "minutes")


def read_the_disk():
    """Step 5: what Flint itself wrote down."""
    with tempfile.NamedTemporaryFile("w", dir=results, delete=False) as f:
        f.write(PASSWORD)
    try:
        done = subprocess.run(["sudo", "--", "/bin/bash", os.path.join(HERE, "lib", "read-stick.sh"),
                               sv.OVERLAY, f.name, results], check=False)
    finally:
        os.unlink(f.name)
    if done.returncode != 0:
        row("the stick opens with the password", False, "read-stick.sh failed (see above)")
        return
    with open(os.path.join(results, "facts.txt"), encoding="utf-8") as f:
        facts = dict(line.strip().split("=", 1) for line in f if "=" in line)
    with open(os.path.join(results, "journal.txt"), encoding="utf-8", errors="replace") as f:
        journal = f.read()
    row("the stick opens with the password", facts.get("public_key_opens") == "no",
        "and not with the public key any more" if facts.get("public_key_opens") == "no"
        else "but the PUBLIC key opens it too")
    share = int(facts.get("filesystem_bytes") or 0) / int(facts.get("disk_bytes") or 1)
    row("the whole stick can be used", share >= limits.LIMITS["usable_share"] and facts.get("tail_state") == "clean",
        f"{share:.0%} of it, the rest counts as '{facts.get('tail_state')}'")
    row("setup is finished", facts.get("setup_phase") == "done", f"phase {facts.get('setup_phase')}")
    trouble = log_watch.bad(journal)
    row("no trouble in Flint's own log", not trouble and len(journal) > 10000,
        "; ".join(f"{what} ({line[:100]})" for what, line in trouble[:4])
        or (f"{len(journal.splitlines())} lines, {facts.get('starts')} starts" if len(journal) > 10000
            else "the log is empty"))
    failed = sorted({m.group(1) for m in re.finditer(r"systemd\[1\]: (\S+): Failed with result", journal)
                     if not m.group(1).startswith("plymouth")})
    row("no service failed", not failed, ", ".join(failed) or "none")


def main():
    if not args.no_disk and subprocess.run(["sudo", "-v"], check=False).returncode != 0:
        parser.error("step 5 needs sudo; leave it out with --no-disk")
    # (An answer that stays valid for the whole run.)
    awake = None if args.no_disk else subprocess.Popen(
        ["bash", "-c", "while sleep 60; do sudo -n -v || exit; done"], stdin=subprocess.DEVNULL)
    say(f"{os.path.basename(args.image)} in {args.mode}, stick {args.stick}, {args.stick_size} GB; results in {results}")
    try:
        sv.start(args.image, options=["--stick-size", str(args.stick_size), "--used-stick"])
        begun = time.monotonic()
        blank = look()
        if change(blank, 120) is None:
            raise VMError("the screen stays as it is at power-on")
        setup()
        read_0, written_0 = sv.disk_use()
        sign_in("first start")
        desktop_at = time.monotonic()
        for typed in ("files", "settings", "app store"):
            open_app(typed)
        while time.monotonic() - desktop_at < args.minutes * 60:
            time.sleep(30)
        picture(f"after-{args.minutes}-minutes")
        read_1, written_1 = sv.disk_use()
        if args.minutes <= 15:
            timed("read from the stick in that time", "first_quarter_hour_read_gb", (read_1 - read_0) / GB, "GB")
            timed("written to the stick in that time", "first_quarter_hour_written_gb", (written_1 - written_0) / GB, "GB")
        switch_off()

        begun = time.monotonic()
        sv.start(args.image, keep=True)
        if prompt("second start", limits.LIMITS["start_to_prompt_s"] * 3):
            timed("power-on to the password box", "start_to_prompt_s", time.monotonic() - begun)
        sign_in("second start")
        switch_off()
        if not args.no_disk:
            read_the_disk()
    except (VMError, OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        try:
            picture("stopped")
        except (VMError, OSError):
            pass
        row("the whole way through", False, f"{type(e).__name__}: {e}")
    finally:
        if awake:
            awake.terminate()
        if args.keep:
            sv.power_cut()
        else:
            sv.clean_up()
    failed = any(r[1] == "FAIL" for r in rows)
    width = max(len(r[0]) for r in rows) + 2
    text = (f"Flint release check of {os.path.basename(args.image)} ({args.mode}, stick {args.stick}, "
            f"{args.stick_size} GB): {datetime.datetime.now():%Y-%m-%d %H:%M}\n\n"
            + "".join(f"{n:{width}}{r}  {t}\n" for n, r, t in rows)
            + ("" if not args.no_disk else "\nFlint's own log was NOT read (--no-disk).\n")
            + f"\nLook through the pictures in {os.path.relpath(results, FLINT_DIR)}/\n"
            + f"\nOVERALL: {'FAILED' if failed else 'PASSED'}\n")
    with open(os.path.join(results, "summary.txt"), "w", encoding="utf-8") as f:
        f.write(text)
    print("\n" + text)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
