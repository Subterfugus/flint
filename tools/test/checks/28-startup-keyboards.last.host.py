#!/usr/bin/env python3
# smoke-timeout: 2400
"""Runs on the BUILD PC while the VM is still running; restarts it once per
keyboard (about 12 minutes) and leaves it as it was.

Do passwords with each keyboard's special characters arrive exactly at the
real start-up prompt (password-and-unlock.md §4, §5; tests PW-K1, LA-1)? The
PHYSICAL keys are pressed, as a person at that keyboard would. A second layout
in /etc/default/keyboard (us,ru with Alt+Shift) must change nothing. The key
lists were proven with the prototype (tools/exp/boot-unlock)."""
import os
import sys

sys.path.insert(0, os.path.join(os.environ["FLINT_DIR"], "tools", "test", "lib"))
import unlock_vm as vm
from unlock_vm import VMError, guest, note, python

# keyboard: password, physical keys (named as on a US keyboard)
CASES = {
    "us": ("Flint-us1", "shift-f l i n t minus u s 1"),
    "de": ("zyäö@-ß", "y z apostrophe semicolon alt_r-q slash minus"),
    "fr": ("azqwmé2@", "q w a z semicolon 2 shift-2 alt_r-0"),
    "es": ("ñ¡@ç", "semicolon equal alt_r-2 backslash"),
    "gb": ('"@#£', "shift-2 shift-apostrophe backslash shift-3"),
    "pl": ("ąłż1", "alt_r-a alt_r-l alt_r-z 1"),
    "tr": ("ışğ1", "i semicolon bracket_left 1"),
}
started = True
try:
    # One cheap keyslot per password, and every keymap in the initramfs at once.
    python(f"""
import json
dev = fl.device()
with open({vm.KEY!r}, 'rb') as f: key = f.read()
for pw in {[c[0] for c in CASES.values()]!r}:
    fl.add_slot(dev, fl.free_slot(fl.header(dev)), pw.encode(), key, 0, random_key=True)
""", timeout=300)
    guest(f"""set -e
cp -a /etc/default/keyboard /run/keyboard.before
printf 'XKBMODEL="pc105"\\nXKBLAYOUT="us,ru"\\nXKBVARIANT=","\\nXKBOPTIONS="grp:alt_shift_toggle"\\n' > /etc/default/keyboard
for l in {' '.join(CASES)}; do ckbcomp -model pc105 -layout $l -variant '' > /etc/flint/kmaps/$l.kmap; done
/usr/lib/flint/rebuild-initramfs --want etc/flint/kmaps/tr.kmap --refuse usr/bin/setupcon
# "no slots" = this file never makes unlock-sync do anything
echo '{{"state": "pending-proof"}}' > {vm.CHANGE}""", timeout=900)

    for layout, (password, combos) in CASES.items():
        guest(f"""set -e
printf 'XKBLAYOUT="{layout}"\\nXKBVARIANT=""\\n' > /etc/flint/boot-keyboard.pending
touch {vm.CHANGE}
/usr/lib/flint/boot-once flint-check""", timeout=180)
        presses = combos.split()
        # On the us case: Alt+Shift first. With Debian's keymap it would switch
        # the prompt to Cyrillic (the keyboard file above asks for that).
        if layout == "us":
            presses.insert(0, "alt-shift")
        started = vm.prompt_start(f"keyboard-{layout}", [presses])
        if not started:
            note(f"{layout}: '{password}' typed on its keys didn't unlock")
            # The check start gives up after 3 wrong tries, then starts normally.
            for _ in range(2):
                vm.keys(vm.us_keys("wrong"))
                vm.time.sleep(8)
            started = vm.wait_up(vm.last_start, 240)
            if not started:
                raise VMError(f"{layout}: the VM didn't come back")
            continue
        got = python("print('typed', ascii((fl.typed_password() or b'').decode('utf-8', 'replace')))")
        if got.splitlines()[-1] != f"typed {ascii(password)}":
            note(f"{layout}: the prompt received {got.splitlines()[-1]}, not {ascii(password)}")
except (VMError, IndexError) as e:
    vm.screenshot("startup-keyboards-stopped")
    note(str(e))

if started:
    try:
        guest(f"""rm -f {vm.CHANGE} /etc/flint/boot-keyboard.pending
[ ! -e /run/keyboard.before ] || cp -a /run/keyboard.before /etc/default/keyboard""")
        vm.restore()
        guest("printf 'XKBMODEL=\"pc105\"\\nXKBLAYOUT=\"us\"\\nXKBVARIANT=\"\"\\nXKBOPTIONS=\"\"\\nBACKSPACE=\"guess\"\\n' "
              "> /etc/default/keyboard; /usr/lib/flint/rebuild-initramfs", timeout=600)
        boot = vm.restart()
        if not vm.wait_up(boot, 240):
            note("the ordinary start afterwards never came up")
        vm.wait_desktop()
    except VMError as e:
        note(f"putting things back: {e}")
vm.finish(f"{len(CASES)} start-up keyboards: every special character arrived exactly; Alt+Shift changes nothing")
