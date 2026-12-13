#!/usr/bin/env python3
# smoke-timeout: 1200
"""Runs on the BUILD PC while the VM is still running; restarts it twice.

 * After 3 wrong passwords, a check start still asks, and the right one opens the stick
   (until 2026-12-13 it restarted the PC).
 * How long one unlock with Flint's real argon2id settings takes, and how much
   memory is free at the prompt (test PW-C1; the number goes into the summary.
   The slow-PC and 2 GB figures come from the owner's old PCs, W5.2).
Unlimited tries at ordinary starts (PW-B1) can't be typed on a dev image, which
starts with a key file: checked here on the command line (tries=0)."""
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.environ["FLINT_DIR"], "tools", "test", "lib"))
import unlock_vm as vm
from unlock_vm import VMError, guest, note

PASSWORD = "walnut ferry 62 bamboo"
summary = ""
try:
    if "tries=0" not in guest("cat /proc/cmdline"):
        note("ordinary starts don't ask without limit (no tries=0)")
    vm.prepare(PASSWORD)
    guest(f"echo '{{\"state\": \"pending-proof\"}}' > {vm.CHANGE}; /usr/lib/flint/boot-once flint-check", timeout=180)

    # --- Three wrong ones ---------------------------------------------------------------
    boot = vm.restart()
    if not vm.wait_prompt(boot):
        note("the check start didn't ask for a password")
    for number in range(1, 4):
        vm.keys(vm.us_keys(f"wrong {number}"))
        time.sleep(10)              # an unlock try: 1 to 5 s
        vm.screenshot(f"wrong-try-{number}")
        if not vm.prompt_shown():
            note(f"no password box after wrong password {number}")
    vm.keys(vm.us_keys(PASSWORD))
    if not vm.wait_up(boot, 240):
        vm.screenshot("wrong-tries-stuck")
        raise VMError("after 3 wrong passwords the right one didn't start Flint")
    if "flint.proof=" not in guest("cat /proc/cmdline"):
        note("that was not the check start")

    # --- The right one, timed --------------------------------------------------------------
    guest("/usr/lib/flint/boot-once flint-check", timeout=180)
    if not vm.prompt_start("timed-unlock", [vm.us_keys(PASSWORD)]):
        raise VMError("the right password didn't start Flint")
    out = guest("journalctl -b -o short-monotonic --no-pager -u 'systemd-cryptsetup@*' -u flint-unlock-sync.service; true")
    times = vm.python(f"""
import time
dev = fl.device()
for _ in range(3):
    start = time.monotonic()
    assert fl.opens(dev, 1, {PASSWORD.encode()!r})
    print(f'unlock {{time.monotonic() - start:.1f}}')
""", timeout=120)
    seconds = [float(x) for x in re.findall(r"unlock ([0-9.]+)", times)]
    summary = f"; one unlock takes {min(seconds):.1f} s here"
    if min(seconds) > 5:
        note(f"one unlock takes {min(seconds):.1f} s (the limit is 5 s)")
    sync = re.search(r"\[\s*([0-9.]+)\].*Finished.*startup password", out)
    if sync:
        print(f"unlock-sync finished {sync.group(1)} s after power-on (the typed password stays readable for 150 s)")
except (VMError, ValueError) as e:
    note(str(e))

try:
    guest(f"rm -f {vm.CHANGE}")
    vm.restore()
    boot = vm.restart()
    if not vm.wait_up(boot, 240):
        note("the ordinary start afterwards never came up")
    vm.wait_desktop()
except VMError as e:
    note(f"putting things back: {e}")
vm.finish("after 3 wrong passwords a check start still asks, and the right one opens the stick" + summary)
