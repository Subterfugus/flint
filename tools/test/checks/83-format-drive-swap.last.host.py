#!/usr/bin/env python3
# smoke-timeout: 600
"""Runs on the BUILD PC while the VM is still running (a ".last.host" check).

Format drive must only ever erase the stick its questions were about. This uses
its real windows, with keys pressed on the VM's keyboard, and two USB sticks of
the same size, model and serial number, in the same port:
  1. the stick is swapped while "Everything will be erased" is on the screen:
     the window closes by itself, a message says why, the other stick is untouched
  2. the same, but Format drive doesn't get to see the swap before "Erase and
     format" is pressed (it is held still meanwhile): it must find out by
     itself before it changes anything
  3. nobody swaps anything: the stick is formatted
Check 83-help-and-explainer formats without the windows."""
import hashlib
import os
import re
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.environ["FLINT_DIR"], "packages/flint-unplugd/test"))
import vmstick                                                   # noqa: E402
from vmstick import failed, passed, VMError                      # noqa: E402

SIZE = 64 * 1024 * 1024
SERIAL = "flint-swap"           # the same for both sticks
TOOL = "/usr/lib/flint/format-drive"
RESULTS = os.environ["FLINT_RESULTS"]

vm = vmstick.VM()
problems = []
same_name = 0


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


def free_port():
    """A USB port nothing is plugged into: port 4 on a fresh VM. When a check
    before this one (52) plugged a stick into the last free port, QEMU put a
    hub there by itself, which stays: then a port of that hub (4.1 ...).
    Both sticks go into this one."""
    listing = vm.qmp("human-monitor-command", {"command-line": "info usb"})
    print(listing.strip(), flush=True)
    used = set(re.findall(r"Port ([0-9.]+),", listing))
    hubs = re.findall(r"Port ([0-9.]+), [^\n]*Product QEMU USB Hub", listing)
    for port in ("4", "3", *(f"{hub}.{n}" for hub in hubs for n in range(1, 9))):
        if port not in used:
            return port
    raise VMError("no free USB port")


PORT = None


def plug(image):
    """Always into the same USB port, so that the PC can't tell the two sticks apart."""
    global PORT
    PORT = PORT or free_port()
    vm.nodes += 1
    node = f"swap{os.getpid()}n{vm.nodes}"
    vm.qmp("blockdev-add", {"driver": "raw", "node-name": node,
                            "file": {"driver": "file", "filename": image}})
    vm.qmp("device_add", {"driver": "usb-storage", "bus": "xhci.0", "port": PORT, "drive": node,
                          "id": "swap-dev", "serial": SERIAL, "removable": True})
    vm.plugged["swap-dev"] = node
    name = vm.run(f"for i in {{1..30}}; do n=$(lsblk -dnro NAME,SERIAL | awk '$2 == \"{SERIAL}\" {{print $1}}'); "
                  "[ -n \"$n\" ] && udevadm settle && echo $n && exit 0; sleep 1; done; "
                  "echo 'the stick never showed up'; exit 1").splitlines()[-1]
    return name


def content(image):
    with open(image, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def window(kind, seconds, gone=False):
    """Wait until Format drive shows this kind of window (or has closed it)."""
    vm.run(f"for i in {{1..{seconds * 2}}}; do pgrep -a -x kdialog | grep -q -e '--{kind}' "
           f"{'||' if gone else '&&'} exit 0; sleep 0.5; done; pgrep -a -x kdialog; "
           f"echo 'Format drive: --{kind} {'stayed open' if gone else 'never came'}'; exit 1", timeout=seconds + 20)
    if not gone:
        time.sleep(1.5)                 # until it is drawn
        vm.run(FOCUS)                   # and listens to the keyboard


# Started here without a click, the window gets no activation token, so KWin
# doesn't give it the keyboard (started from Files, it would): give it the
# keyboard the way a click on it would.
FOCUS = r"""f=$(mktemp /tmp/flint-focus-XXXXXX.js); chmod 644 "$f"
echo 'for (const w of workspace.windowList()) if (w.caption.indexOf("Format drive") >= 0) workspace.activeWindow = w;' > "$f"
mapfile -d '' e < /proc/$(pgrep -o -x plasmashell)/environ
u=$(ps -o user= -p $(pgrep -o -x plasmashell))
k() { runuser -u "$u" -- env -i "${e[@]}" busctl --user "$@"; }
name=flint-focus-$RANDOM
id=$(k call org.kde.KWin /Scripting org.kde.kwin.Scripting loadScript ss "$f" "$name" | awk '{print $2}')
k call org.kde.KWin "/Scripting/Script$id" org.kde.kwin.Script run > /dev/null
sleep 0.5
k call org.kde.KWin /Scripting org.kde.kwin.Scripting unloadScript s "$name" > /dev/null
rm -f "$f"
true"""


def press(*combos):
    with vmstick.vmctl.QMP(vm.mode) as q:
        for combo in combos:
            vmstick.vmctl.press(q, combo)


def picture(name):
    vm.qmp("screendump", {"filename": os.path.join(RESULTS, f"format-{name}.png"), "format": "png"})


def open_questions(name):
    """Start Format drive like a click in Files, and answer until the warning."""
    vm.run("loginctl unlock-sessions; "
           "mapfile -d '' e < /proc/$(pgrep -o -x plasmashell)/environ; "
           "u=$(ps -o user= -p $(pgrep -o -x plasmashell)); "
           "runuser -u \"$u\" -- env -i \"${e[@]}\" systemd-run --user --quiet --collect "
           f"--unit=flint-check-format {TOOL} /dev/{name}")
    for kind in ("radiolist", "inputbox"):      # exFAT; the name as suggested
        window(kind, 20)
        press("ret")
    window("warningcontinuecancel", 20)


def refused(case, other, before):
    """It must say why it stopped, and have left the other stick alone."""
    window("error", 20)
    picture(case)
    words = vm.run("pgrep -a -x kdialog")
    if "unplugged or swapped" not in words or "Nothing was erased" not in words:
        note(f"{case}: the message doesn't say what happened")
    press("ret")
    vm.run("for i in {1..20}; do pgrep -x kdialog || exit 0; sleep 0.5; done; echo 'the message stays'; exit 1")
    vm.unplug("swap-dev")
    if content(other) != before:
        note(f"{case}: Format drive wrote to the other stick")


def swap(name, other):
    global same_name
    vm.unplug("swap-dev")
    now = plug(other)
    print(f"the chosen stick was {name}, the other one is {now}")
    same_name += now == name


try:
    with tempfile.TemporaryDirectory(dir=vmstick.VMDIR) as tmp:
        chosen, other = os.path.join(tmp, "chosen.img"), os.path.join(tmp, "other.img")
        for image in (chosen, other):
            with open(image, "wb") as f:
                f.write(os.urandom(1024) * 4096)
                f.truncate(SIZE)
        first, second = content(chosen), content(other)

        print("--- 1. swapped while the warning is on the screen")
        name = plug(chosen)
        open_questions(name)
        picture("warning")
        swap(name, other)
        window("warningcontinuecancel", 5, gone=True)
        refused("swapped", other, second)

        print("--- 2. swapped, and Format drive only looks after \"Erase and format\"")
        name = plug(chosen)
        open_questions(name)
        vm.run(f"pkill -STOP -f '^/usr/bin/python3 {TOOL}'")
        swap(name, other)
        press("ret")
        window("warningcontinuecancel", 10, gone=True)
        vm.run(f"pkill -CONT -f '^/usr/bin/python3 {TOOL}'")
        refused("swapped-unseen", other, second)
        if content(chosen) != first:
            note("the chosen stick was changed before anyone confirmed")

        print("--- 3. nothing swapped")
        name = plug(chosen)
        open_questions(name)
        press("ret")
        window("msgbox", 60)
        picture("done")
        kind = vm.run(f"udevadm settle; blkid -p -o value -s TYPE /dev/{name}1 || true")
        if kind != "exfat":
            note(f"the chosen stick wasn't formatted: '{kind}'")
        press("ret")
        vm.run(f"findmnt -n -o TARGET /dev/{name}1 && umount /dev/{name}1; sleep 1")
        vm.unplug("swap-dev")
except (VMError, OSError) as e:
    try:
        picture("stopped")
        vm.run("pkill -CONT -f format-drive; pkill -x kdialog; true")
        if "swap-dev" in vm.plugged:
            vm.unplug("swap-dev")
    except VMError:
        pass
    failed(f"{e}")
if not same_name:
    note("the other stick never got the first one's name, so this proved little")
if problems:
    failed("; ".join(problems)[:600])
passed("a stick swapped while Format drive asks is never erased, also when the swap goes unseen until "
       "\"Erase and format\"; without a swap the chosen one is formatted")
