#!/usr/bin/env python3
# smoke-timeout: 900
"""Runs on the BUILD PC, while the VM is still running, after every other check
(a ".last.host" check: it ends the VM, so it must come last).

Pulls the Flint stick out of the running VM, the way a person yanks it out of
a USB port, and checks what flint-unplugd (packages/flint-unplugd) does:

  1. the PC switches off by itself within LIMIT seconds;
  2. before that, the screen shows Flint's text (look at pull-screen.png);
  3. memory is cleared. Marks are planted in a program's memory, in /tmp, in
     /dev/shm and in a file on the stick that was just read, and the stick's
     own key is looked up. The VM's whole memory is saved before the pull, where
     all of them must be found (or the search is worth nothing), and again
     after the power-off, where they must be gone.

Needs as much free space in out/vm as the VM has memory."""
import mmap
import os
import secrets
import sys
import time

sys.path.insert(0, os.path.join(os.environ["FLINT_DIR"], "packages/flint-unplugd/test"))
import vmstick                                                   # noqa: E402
from vmstick import failed, passed, VMError                      # noqa: E402

MODE = os.environ["FLINT_MODE"]
RESULTS = os.environ.get("FLINT_RESULTS") or vmstick.VMDIR
DUMP = os.path.join(vmstick.VMDIR, f"{MODE}.memory")
LIMIT = 30                  # seconds from the pull to the power-off, 3 of them to read the text
PAGES = 8192                # 32 MiB of each mark
# How much of a mark may stay (pages): nearly nothing; of a file on the stick up to
# 3 %, because btrfs keeps the buffers it packs and unpacks files in (137 pages,
# half a MB, in the first run, 2026-12-12).
MAY_STAY = {"a file on the stick": PAGES * 3 // 100}

marks = {name: secrets.token_bytes(32) for name in
         ("a program", "/tmp", "/dev/shm", "a file on the stick")}

PLANT = """
set -e
cat > /run/flint-99.py <<'PY'
import os, sys, time
def plant(path, mark):
    with open(path, "wb") as f:
        for _ in range(%(pages)d):
            f.write((mark * 128)[:4096])
        f.flush(); os.fsync(f.fileno())
program, tmp, shm, stick = (bytes.fromhex(a) for a in sys.argv[1:])
plant("/tmp/.flint-99", tmp)
plant("/dev/shm/.flint-99", shm)
plant("/home/.flint-99", stick)
with open("/home/.flint-99", "rb") as f:
    while f.read(1 << 20): pass
keep = bytearray((program * 128)[:4096] * %(pages)d)
open("/run/flint-99.ready", "w").close()
while True: time.sleep(60)
PY
systemd-run --quiet --unit flint-99 python3 /run/flint-99.py %(marks)s
for i in {1..90}; do [ -e /run/flint-99.ready ] && exit 0; sleep 1; done
systemctl status flint-99 --no-pager; echo 'the marks were never planted'; exit 1
"""

KEY = """
part=$(/usr/lib/flint/own-disk --part 4) || exit 0
cryptsetup luksDump -q --dump-volume-key --volume-key-file /run/flint-99.key \\
    --key-file /etc/flint/factory.key "$part" > /dev/null 2>&1 || exit 0
echo "key $(od -An -v -tx1 /run/flint-99.key | tr -d ' \\n')"; rm -f /run/flint-99.key
"""


def search_memory(vm, wanted):
    """Save the VM's memory and count each thing in it."""
    try:
        # "detach": QEMU goes on answering while it writes.
        vm.qmp("dump-guest-memory", {"paging": False, "protocol": f"file:{DUMP}", "detach": True})
        for _ in range(600):
            status = vm.qmp("query-dump")["status"]
            if status != "active":
                break
            time.sleep(0.5)
        if status != "completed":
            raise VMError(f"couldn't save the VM's memory (status: {status})")
        with open(DUMP, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as memory:
            found = {}
            for name, what in wanted.items():
                count, at = 0, memory.find(what)
                while at >= 0:
                    count += 1
                    # A page is full of its mark: count pages, not marks.
                    at = memory.find(what, at + (4096 if name in marks else len(what)))
                found[name] = count
            return found
    finally:
        if os.path.exists(DUMP):
            os.remove(DUMP)


def shows_flint_text(picture):
    """Is this picture (PPM) Flint's text screen? Nearly all of it is dark, and the
    word "Flint" is ember, or the console's brown: the kernel doesn't take Flint's
    colours (SCREEN_START in flint-unplugd.c) while the desktop's hold on the
    graphics card lives on in the frozen systemd. The desktop has far more
    colours, and an empty screen has none."""
    with open(picture, "rb") as f:
        data = f.read()
    parts = data.split(None, 4)             # P6 WIDTH HEIGHT 255 PIXELS
    if parts[0] != b"P6":
        return False
    pixels = data[-int(parts[1]) * int(parts[2]) * 3:]
    colours = [pixels[i:i + 3] for i in range(0, len(pixels), 3 * 7)]      # every seventh
    dark = sum(max(c) < 0x20 for c in colours)
    ember = sum(c[0] > 0x90 and 0x40 < c[1] < 0x80 and c[2] < 0x48 for c in colours)
    return dark > 0.9 * len(colours) and 5 < ember < 0.01 * len(colours)


vm = vmstick.VM()
picture = os.path.join(vmstick.VMDIR, f"{MODE}-pull.ppm")
try:
    wanted = dict(marks)
    vm.run(PLANT % {"pages": PAGES, "marks": " ".join(m.hex() for m in marks.values())}, timeout=120)
    key = vmstick.vmctl.agent_run(MODE, KEY, timeout=60)[1].decode().split()
    if key[:1] == ["key"]:
        key = bytes.fromhex(key[1])         # not printed
        wanted["the stick's key"] = key[:32]
    else:
        print("note: can't read the stick's key with the factory key; not looked for")

    before = search_memory(vm, wanted)
    print("in memory before the pull:", before)
    for name, count in before.items():
        if count < (PAGES // 2 if name in marks else 1):
            failed(f"the search finds too little of \"{name}\" while Flint runs ({count}): the check itself is wrong")

    screen_after = None
    with vm.catch_power_off():
        start = time.monotonic()
        vm.unplug()
        print("the stick is out")
        while vm.state() != "shutdown":
            took = time.monotonic() - start
            if took > LIMIT:
                vm.qmp("screendump", {"filename": os.path.join(RESULTS, "pull-stuck.png"), "format": "png"})
                failed(f"the VM still runs {LIMIT} s after the stick was pulled (state: {vm.state()}); "
                       "see pull-stuck.png")
            vm.qmp("screendump", {"filename": picture})
            if shows_flint_text(picture):
                screen_after = screen_after if screen_after is not None else took
                # The last one stays: the one with all lines on it.
                vm.qmp("screendump", {"filename": os.path.join(RESULTS, "pull-screen.png"), "format": "png"})
            time.sleep(0.2)
        took = time.monotonic() - start
        print(f"off {took:.1f} s after the pull; Flint's text on the screen after "
              + (f"{screen_after:.1f} s" if screen_after is not None else "- never"))
        after = search_memory(vm, wanted)
    print("in memory after the power-off:", after)
    vm.qmp("quit")
except (VMError, OSError) as e:
    failed(f"{e}")
finally:
    if os.path.exists(picture):
        os.remove(picture)

if screen_after is None:
    failed(f"the VM switched off after {took:.1f} s, but the screen never showed what was happening")
if took - screen_after < 2:
    failed(f"the text was on the screen for only {took - screen_after:.1f} s")
for name, count in after.items():
    if count > (MAY_STAY.get(name, PAGES // 100) if name in marks else 0):
        failed(f"still in memory after the power-off: {name} ({count} of {before[name]})")
passed(f"off {took:.1f} s after the pull, with the text on the screen after {screen_after:.1f} s; "
       + ("marks and the stick's key" if "the stick's key" in wanted else "marks (the key was NOT looked for)")
       + " gone from memory")
