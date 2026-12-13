#!/usr/bin/env python3
# smoke-timeout: 21600
# smoke-needs: slow-stick
"""Runs on the BUILD PC, after the VM has stopped; starts its own VM (2 to 3 hours,
up to 30 GiB in out/vm).

What the owner went through on the first real PC (2026-12-12, points 4 and 5),
with a stopwatch: a 115 GB stick that was used before, as slow as a cheap flash
drive, in the state of a release image. First setup, the first desktop, the
first quarter of an hour, the makers' apps, Brave. It fails when

  making the whole stick usable takes longer than a minute in setup, or
  setup as a whole takes longer than lib/limits.py allows
  the desktop comes too late after the password
  the stick's room can't be used two minutes after the first desktop (D1)
  the stick is read or written more than the first minutes need: a job that
  goes through the whole stick shows here, whatever its name is
  a click or a small save takes too long while all that goes on
  the makers' apps don't arrive, or Brave is slow once they have (they come from
  their makers' own servers here, 600 MB: this stick doesn't count as a test image)

Every number is in first-day.txt in the results folder."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.environ["FLINT_DIR"], "tools", "test", "lib"))
import limits
import log_watch
import setup_vm as sv
import unlock_vm as vm
from setup_vm import ask, wait_for
from unlock_vm import MODE, VMError, guest, note, vmctl

PASSWORD, USER = "walnut ferry 62 bamboo", "quillon"
ANSWERS = {"full_name": "Quillon Vexwright", "user_name": USER, "timezone": "Europe/Berlin", "look": "light",
           "country": "DE"}
SIZE = 107                      # GiB: what a stick sold as 115 GB has
GB = 10 ** 9
numbers = []


def number(words, value, limit=""):
    """Write a number down, and fail if it's over its limit."""
    print(f"** {words}: {value:.1f}" + (f" (limit {limits.LIMITS[limit]})" if limit else ""), flush=True)
    numbers.append(f"{words:60} {value:8.1f}" + (f"   limit {limits.LIMITS[limit]}" if limit else ""))
    late = limits.over(limit, value) if limit else ""
    if late:
        note(late)


def wait_for_desktop(begun, seconds=900):
    """Until the desktop is drawn (the picture with the turning wheel has gone)."""
    while time.monotonic() - begun < seconds:
        try:
            status, _, _ = vmctl.agent_run(
                MODE, f"pgrep -u {USER} -x plasmashell && ! pgrep -x ksplashqml", timeout=10, connect_wait=20)
        except VMError:
            status = 1
        if status == 0:
            return time.monotonic() - begun
        time.sleep(1)
    raise VMError(f"no desktop {seconds} s after the password")


def room():
    total, free = guest("df -B1 --output=size,avail / | tail -n 1").split()[-2:]
    return int(total), int(free)


try:
    image = sv.factory_image(SIZE, used=True)
    sv.start(image)
    vmctl.agent_wait(MODE, 900)
    sv.wait_engine("the first start", 120)
    total, free = room()
    number("free before setup, GB", free / GB)

    # --- Setup --------------------------------------------------------------------------
    sv.choose("en_US.UTF-8", "us", "")
    begun = time.monotonic()
    boot = sv.check_password(PASSWORD)
    number("getting ready for the password check, minutes", (time.monotonic() - begun) / 60)
    sv.type_password("slow-check", boot, vm.us_keys(PASSWORD))
    sv.wait_engine("after the check", 120)
    problem = ask("SetPersonal", "a{sv}", ANSWERS)
    if problem:
        note(f"SetPersonal: {problem}")
    wait_for(lambda p: p["Phase"] == "grown" and not p["Job"], 5400, "securing and growing")
    for stage, limit in (("securing", ""), ("testing-stick", "setup_stick_test_s"), ("growing", "setup_growing_s")):
        first, last = sv.times.get(stage, (0, 0))
        number(f"setup, '{stage}', seconds", max(0, last - first), limit)
    boot = sv.boot_id()
    problem = ask("Finish")
    if problem:
        raise VMError(f"Finish: {problem}")
    sv.wait_gone(boot, 900, "finishing")

    # --- The first desktop --------------------------------------------------------------------
    if not vm.wait_prompt(boot):
        raise VMError("the start after setup didn't ask for a password")
    read_0, written_0 = sv.disk_use()
    vm.keys(vm.us_keys(PASSWORD))
    entered = time.monotonic()
    number("first desktop after the password, seconds", wait_for_desktop(entered), "password_to_desktop_s")
    desktop_at = time.monotonic()
    number("setup in all, minutes", (desktop_at - begun) / 60, "setup_total_min")
    vm.screenshot("first-day-desktop")

    while time.monotonic() - desktop_at < limits.LIMITS["usable_after_s"]:
        time.sleep(2)
    total, free = room()
    number("the stick's room on the first desktop, GB", total / GB)
    number("free on the first desktop, GB", free / GB)
    if total < limits.LIMITS["usable_share"] * SIZE * sv.GiB:
        note(f"{limits.LIMITS['usable_after_s']} s after the first desktop only {total / GB:.0f} GB "
             f"of the {SIZE * sv.GiB / GB:.0f} GB stick can be used")

    # --- The first quarter of an hour, with someone using it ----------------------------------------
    where = sv.put_checks(USER)
    print("first minutes: " + sv.run_check(where, "97-click-to-window.py", 1200,
                                           "FLINT_CLICK_ONLY=dolphin,systemsettings,discover"))
    vm.screenshot("first-day-minutes")
    while time.monotonic() - desktop_at < 900:
        time.sleep(5)
    read_1, written_1 = sv.disk_use()
    number("read from the stick until then, GB", (read_1 - read_0) / GB, "first_quarter_hour_read_gb")
    number("written to the stick until then, GB", (written_1 - written_0) / GB, "first_quarter_hour_written_gb")
    print(guest("""echo 'busiest on the stick since the start (read, written, program):'
for p in /proc/[0-9]*; do
    awk -v n="$(tr '\\0' ' ' < $p/cmdline 2> /dev/null | cut -c1-70)" \\
        '/^read_bytes/ {r = $2} /^write_bytes/ {w = $2} END {if (r + w > 50e6) printf "%6d MB %6d MB  %s\\n", r/1e6, w/1e6, n}' \\
        $p/io 2> /dev/null
done | sort -k3 -n -r | head -n 12
echo 'background jobs that ran:'
journalctl -b -o cat --no-pager _SYSTEMD_UNIT=init.scope | grep -E '^Finished ' | tail -n 40"""))

    # --- The makers' apps, then Brave -----------------------------------------------------------------
    with open(os.path.join(vm.FLINT_DIR, "tools", "test", "lib", "wait-first-apps.sh"), encoding="utf-8") as f:
        waiter = f.read()
    status, out, _ = vmctl.agent_run(MODE, f"set -- 5400\n{waiter}", timeout=5460)
    print(out.decode("utf-8", "replace"))
    if status != 0:
        note("the makers' apps aren't there an hour and a half after the first desktop")
    else:
        number("the makers' apps are there after, minutes", (time.monotonic() - desktop_at) / 60)
        print("with everything there: " + sv.run_check(where, "97-click-to-window.py", 1500))

    # --- An ordinary start of the second day -------------------------------------------------------------
    boot = vm.restart()
    if vm.wait_prompt(boot):
        vm.keys(vm.us_keys(PASSWORD))
        number("an ordinary desktop after the password, seconds", wait_for_desktop(time.monotonic()),
               "password_to_desktop_s")
    _, out, _ = vmctl.agent_run(MODE, "journalctl --no-pager -b -1; journalctl --no-pager -b", timeout=300)
    with open(os.path.join(vm.RESULTS, "first-day-journal.txt"), "wb") as f:
        f.write(out)
    for what, line in log_watch.bad(out.decode("utf-8", "replace")):
        note(f"{what}: {line[:160]}")
except (VMError, ValueError, IndexError, KeyError, TypeError, OSError) as e:
    vm.screenshot("first-day-stopped")
    note(f"{type(e).__name__}: {e}")
finally:
    with open(os.path.join(vm.RESULTS, "first-day.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(numbers) + "\n")
    sv.clean_up()
vm.finish("setup and the first day on a slow 115 GB stick stay within the limits (first-day.txt)")
