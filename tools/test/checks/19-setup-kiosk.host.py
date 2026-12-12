#!/usr/bin/env python3
# smoke-timeout: 5400
# smoke-stage: 2 first setup through the real screens on a fresh stick (about 30 minutes)
"""Runs on the BUILD PC, after the VM has stopped; starts its own VM (about 30
minutes; only in mode uefi-sb, the screens are the same in all).

First setup on a fresh stick as a person does it: only with the keyboard, through
the real screens, up to the desktop (test HO-11; first-boot-handover.md §6, §7.1):

  the screens come up by themselves, alone, and with the right keyboard
  Alt+Tab, Alt+F2, the Windows key, Ctrl+Alt+T, Ctrl+Alt+F2 to F6 lead nowhere
  killed screens come back at the same place within seconds
  a password typed on the screens works at the start-up prompt

How it looked is in kiosk-*.png in the results folder: look through them."""
import os
import sys
import time

if os.environ["FLINT_MODE"] != "uefi-sb":
    print("only in mode uefi-sb")
    sys.exit(77)
sys.path.insert(0, os.path.join(os.environ["FLINT_DIR"], "tools", "test", "lib"))
import setup_vm as sv
import unlock_vm as vm
from setup_vm import look, wait_for
from unlock_vm import VMError, guest, note, vmctl

PASSWORD = "lazy yodel 58 zebra"            # y and z are swapped on German keyboards
USER = "quillon"


def german(text):
    return vm.us_keys(text.translate(str.maketrans("yzYZ", "zyZY")))


def press(*combos):
    """Keys, without the Enter that vm.keys() adds."""
    with vmctl.QMP(vm.MODE) as q:
        for combo in combos:
            vmctl.press(q, combo)


def picture(name):
    time.sleep(2)
    vm.screenshot(f"kiosk-{name}")


def screens(seconds=60):
    """Wait until the screens run and have a window; their process ID."""
    return guest(f"""for i in $(seq {seconds}); do
    pid=$(pgrep -u flint-setup -f '^[^ ]*python3 /usr/lib/flint/flint-setup-ui' | head -n 1)
    if [ -n "$pid" ] && systemctl is-active --quiet flint-setup-ui \\
            && [ "$(ps -o etimes= -p "$pid")" -ge 4 ]; then echo "$pid"; exit 0; fi
    sleep 1
done
systemctl status flint-setup-ui --no-pager; journalctl -b -u flint-setup-ui --no-pager | tail -n 30; exit 1""",
                 timeout=seconds + 20).splitlines()[-1]


def alone():
    """Nothing but the window manager and the screens; a session that may switch off."""
    out = guest("""ps -u flint-setup -o comm= | sort | uniq -c
session=$(loginctl list-sessions --no-legend | awk '$3 == "flint-setup" && $4 == "seat0" {print $1; exit}')
loginctl show-session "$session" -p Active -p Type -p Class -p VTNr
pgrep -a agetty; pgrep -x -a "konsole|krunner|plasmashell|dolphin|kded6"; exit 0""")
    print(out)
    for wanted in ("kwin_wayland", "Active=yes", "Type=wayland", "VTNr=1"):
        if wanted not in out:
            note(f"the setup session lacks {wanted}")
    for bad in ("agetty", "konsole", "krunner", "plasmashell", "dolphin"):
        if bad in out:
            note(f"{bad} runs during setup")


def nothing_else():
    """HO-11: the shortcuts that open something on a desktop."""
    before = guest("ps -u flint-setup -o comm= | sort -u")
    press("alt-tab", "alt-f2", "meta_l", "ctrl-alt-t", "meta_l-e", "meta_l-r", "alt-f4", "ctrl-esc")
    time.sleep(3)
    picture("after-shortcuts")
    after = guest("ps -u flint-setup -o comm= | sort -u")
    if set(after.split()) - set(before.split()):
        note(f"shortcuts start something: {sorted(set(after.split()) - set(before.split()))}")
    for number in range(2, 7):
        press(f"ctrl-alt-f{number}")
        time.sleep(2)
        if guest("pgrep -a -x 'agetty|login' || true"):
            note(f"Ctrl+Alt+F{number} offers a sign-in")
    press("ctrl-alt-f1")
    time.sleep(2)
    if guest("cat /sys/class/tty/tty0/active") != "tty1":
        note("Ctrl+Alt+F1 doesn't lead back to the screens")


def killed(where):
    old = screens()
    begun = time.monotonic()
    guest(f"kill -KILL {old}")
    new = screens()
    print(f"{where}: the screens were back after about {time.monotonic() - begun:.0f} s")
    if new == old:
        note("the screens could not be killed, so this proves nothing")


def keyboard_of_the_screens():
    out = guest("tr '\\0' '\\n' < /proc/$(pgrep -u flint-setup -x kwin_wayland | head -n 1)/environ "
                "| grep XKB_DEFAULT_LAYOUT")
    if out != "XKB_DEFAULT_LAYOUT=de":
        note(f"the screens' keyboard: {out}")


try:
    image = sv.factory_image(64)
    sv.start(image)
    vmctl.agent_wait(vm.MODE, 240)
    guest("systemctl unmask flint-setup-ui.service && systemctl start flint-setup-ui.service")
    screens()
    sv.wait_engine("the first start")
    alone()
    picture("1-language")
    nothing_else()

    press("ctrl-a")                                     # whatever the shortcuts typed
    vm.keys(vm.us_keys("german"))                       # ...and Enter
    time.sleep(3)
    picture("2-country")
    press("ret")
    wait_for(lambda p: p["Locale"] == "de_DE.UTF-8" and not p["Job"], 120, "the language")
    time.sleep(6)
    picture("3-keyboard")
    press("ret")
    wait_for(lambda p: p["Keyboard"] == "de:" and not p["Job"], 120, "the keyboard")
    time.sleep(3)
    screens()                                           # they start again with the new keyboard
    keyboard_of_the_screens()
    time.sleep(3)
    press(*german("yz"))
    picture("4-try-keyboard-says-yz")
    killed("while trying the keyboard")
    time.sleep(3)
    press("ret")
    time.sleep(2)
    press(*german(PASSWORD), "tab", "tab", "tab", *german(PASSWORD))
    picture("5-password")
    press("ret")
    picture("6-check")
    boot = sv.boot_id()
    press("ret")
    wait_for(lambda p: p["Phase"] in ("preparing", "proof-pending"), 60, "'Restart now'")
    picture("7-getting-ready")
    sv.wait_gone(boot, 900, "getting ready for the password check")
    sv.type_password("kiosk-check", boot, german(PASSWORD))
    if look() is None:
        sv.wait_engine("after the check")

    screens()
    time.sleep(3)
    press(*vm.us_keys("Quillon"))
    picture("8-name")
    press("ret")
    picture("9-place")
    press("ret")
    picture("10-look")
    press("right", "ret")                               # light, and "Next"
    picture("11-privacy")
    press("ret")
    wait_for(lambda p: p["PersonalGiven"], 30, "the answers")
    picture("12-waiting")
    killed("while securing")
    time.sleep(4)
    if not look()["PersonalGiven"]:
        note("the answers were forgotten when the screens ended")
    wait_for(lambda p: p["Phase"] == "grown" and not p["Job"], 3600, "securing and growing")
    picture("13-all-set")
    boot = sv.boot_id()
    press("ret")
    wait_for(lambda p: p["Job"] == "finish" or p["Phase"] != "grown", 60, "'Restart into my desktop'")
    sv.wait_gone(boot, 300, "finishing")
    sv.type_password("kiosk-desktop", boot, german(PASSWORD))
    vm.wait_desktop()
    time.sleep(20)
    picture("14-desktop")
    out = guest("cat /var/lib/flint/user; getent passwd flint-setup; "
                "readlink -f /etc/localtime; pgrep -u flint-setup -l; exit 0").splitlines()
    print(*out, sep="\n")
    if out[0] != USER or len(out) != 2 or out[1] != "/usr/share/zoneinfo/Europe/Berlin":
        note(f"after setup: {out}")
except (VMError, ValueError, IndexError, KeyError, TypeError, OSError) as e:
    vm.screenshot("kiosk-stopped")
    note(f"{type(e).__name__}: {e}")
finally:
    sv.clean_up()
vm.finish("setup done with the keyboard alone through the real screens; nothing else can be opened; "
          "killed screens come back at the same place")
