#!/usr/bin/env python3
# smoke-timeout: 1500
# smoke-stage: 2 a whole update, then Undo, at real restarts (four restarts)
"""Runs on the BUILD PC while the VM is still running. It restarts the VM four
times and leaves it running for the checks after it.

A whole update, as the App Store prepares it, and then Undo (packages/
flint-updates; updates-and-recovery.md §3.6 and §7; tests UP-1, UP-9, UP-13):
  0. The same update waits, and the power is cut: the next start goes to the
     desktop, installs nothing and still offers it (decisions E12).
  1. A small app's update is prepared; the VM restarts, installs it, and goes
     on to the desktop without a second full start (a soft restart).
  2. "Undo the last update" from the start-up menu brings the old version
     back; files in Home and a Wi-Fi network added since then stay.
  3. The start after that is a normal one."""
import importlib.util
import os
import sys
import time

FLINT_DIR = os.environ["FLINT_DIR"]
MODE = os.environ["FLINT_MODE"]
RESULTS = os.environ["FLINT_RESULTS"]
with open(os.path.join(FLINT_DIR, "tools", "test", "lib", "test-update.sh"), encoding="utf-8") as fh:
    LIB = fh.read()
with open(os.path.join(FLINT_DIR, "tools", "test", "lib", "failed-units.sh"), encoding="utf-8") as fh:
    LIB += fh.read()

spec = importlib.util.spec_from_file_location("vmctl", os.path.join(FLINT_DIR, "tools", "vm-ctl.py"))
vmctl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vmctl)
VMError = vmctl.VMError
problems = []


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


def guest(script, timeout=120):
    status, out, err = vmctl.agent_run(MODE, script, timeout=timeout)
    text = (out + err).decode("utf-8", "replace").strip()
    print(text, flush=True)
    if status != 0:
        raise VMError(f"a command in the VM ended with status {status}: "
                      f"{text.splitlines()[-1] if text else '?'}")
    return out.decode("utf-8", "replace").strip()


def screenshot(name):
    try:
        vmctl.qmp(MODE, "screendump", {"filename": os.path.join(RESULTS, f"{name}.png"), "format": "png"})
    except VMError as e:
        print(f"no screenshot: {e}")


# Tells whether the system that answers is a new one (soft restarts keep the
# kernel's boot ID, but not the time at which the system started).
STARTED = "systemctl show -P UserspaceTimestampMonotonic; cat /proc/sys/kernel/random/boot_id"


def restart_and_wait(name, seconds, cut=False):
    old = guest(STARTED)
    if cut:                     # like a pulled stick or a power cut
        guest("sync")
        vmctl.qmp(MODE, "system_reset")
    else:
        guest("systemd-run --quiet --on-active=1 systemctl reboot")
    start, shots = time.monotonic(), 0
    while time.monotonic() - start < seconds:
        if time.monotonic() - start > 25 * (shots + 1) and shots < 4:
            shots += 1
            screenshot(f"{name}-{shots}")
        try:
            status, out, _ = vmctl.agent_run(
                MODE, f"systemctl -q is-active graphical.target && {{ {STARTED}; }}", timeout=5, connect_wait=0)
        except VMError:
            status, out = 1, b""
        if status == 0 and out.strip() and out.decode().strip() != old:
            return
        time.sleep(3)
    screenshot(f"{name}-failed")
    raise VMError(f"{name}: the system never reached the desktop (see {name}-*.png)")


try:
    guest(LIB + """
set -e
test_update_setup
test_update_prepare
rm -f /var/lib/flint/updates/notices/U-*.json
""", timeout=180)
    restart_and_wait("pulled", 600, cut=True)
    state = guest(LIB + """
echo "version=$(test_update_version)"
echo "offered=$(readlink /system-update)"
echo "attempt=$(journalctl -q -b -u packagekit-offline-update.service -o cat | grep -c .)"
""")
    got = dict(line.split("=", 1) for line in state.splitlines() if "=" in line)
    if got.get("version") != "1.0" or got.get("attempt") != "0":
        note("after a power cut, the next start installed updates nobody had chosen")
    if not got.get("offered"):
        note("after a power cut, the waiting updates are no longer on offer")
    guest(LIB + "\ntest_update_prepare\n", timeout=120)
    restart_and_wait("update", 600)
    state = guest(LIB + """
echo "version=$(test_update_version)"
echo "fast=$(ls /etc/apt/apt.conf.d/95flint-fast /var/lib/flint/updates/fast /var/lib/flint/updates/dpkg-running 2>/dev/null | wc -l)"
echo "trigger=$(ls -d /system-update 2>/dev/null | wc -l)"
echo "cache=$(ls /var/cache/apt/archives/*.deb 2>/dev/null | wc -l)"
# The update's own messages carry this start's kernel boot ID only if no
# second full start came after it.
echo "same_boot=$(journalctl -q -b -u packagekit-offline-update.service -o cat | grep -c .)"
echo "took=$(journalctl -q -b -u packagekit-offline-update.service -o cat | grep -c 'flint-updates: took')"
echo "failed=$(failed_units | tr '\\n' ' ')"
echo "copy=$(/usr/lib/flint/undo-copies newest | cut -d' ' -f1)"
journalctl -q -b -u packagekit-offline-update.service -u flint-update-repair.service -o cat --no-pager | tail -n 25 >&2
""")
    got = dict(line.split("=", 1) for line in state.splitlines() if "=" in line)
    if got.get("version") != "2.0":
        note(f"the update was not installed (version {got.get('version') or 'none'})")
    if got.get("fast") != "0":
        note("notes of an unfinished update were left behind")
    if got.get("took") == "0":
        note("the log doesn't say how long the update took")
    if got.get("trigger") != "0":
        note("/system-update is still there: the PC would install again at every start")
    if got.get("cache") != "0":
        note("the downloads were not cleaned up")
    if got.get("same_boot") == "0":
        note("there was a second full start (and password prompt) instead of a soft restart")
    if got.get("failed", "").strip():
        note(f"failed units after the soft restart: {got['failed']}")

    # --- Undo ---------------------------------------------------------------------------
    if not got.get("copy"):
        note("no undo copy was made")
    else:
        guest("""set -e
echo kept > /home/flint-undo-test
mkdir -p /var/lib/flint/first-apps
touch /var/lib/flint/first-apps/undo-test /var/lib/flint/updates/app-updates
mkdir -p /etc/NetworkManager/system-connections
printf '[connection]\\nid=undo-test\\ntype=wifi\\nautoconnect=false\\n\\n[wifi]\\nssid=undo-test\\n' \
    > /etc/NetworkManager/system-connections/undo-test.nmconnection
chmod 0600 /etc/NetworkManager/system-connections/undo-test.nmconnection
test -f /usr/local/share/applications/org.flint.undo.desktop || echo 'PROBLEM: no Start menu entry'
/usr/lib/flint/boot-once flint-undo""")
        restart_and_wait("undo", 420)
        state = guest(LIB + f"""
echo "version=$(test_update_version)"
echo "home=$(cat /home/flint-undo-test 2>/dev/null)"
echo "wifi=$(ls /etc/NetworkManager/system-connections/undo-test.nmconnection 2>/dev/null | wc -l)"
echo "apps=$(ls /var/lib/flint/first-apps/undo-test /var/lib/flint/updates/app-updates 2>/dev/null | wc -l)"
echo "trigger=$(ls -d /system-update 2>/dev/null | wc -l)"
echo "notice=$(cat /var/lib/flint/updates/notices/U-9.json 2>/dev/null | tr -d '\\n')"
echo "left=$(ls -d /var/lib/flint/updates/undone /.snapshots/updates/undo-started /.snapshots/updates/{got['copy']} 2>/dev/null | wc -l)"
echo "kept=$(ls -d /.snapshots/updates/undone-* 2>/dev/null | wc -l)"
echo "archives=$(stat -c %i /var/cache/apt/archives)"
echo "failed=$(failed_units | tr '\\n' ' ')"
for k in /boot/vmlinuz-*; do [ -d "/usr/lib/modules/${{k#/boot/vmlinuz-}}/kernel" ] || echo "orphan=$k"; done
journalctl -q -b -u flint-after-undo.service -o cat --no-pager | tail -n 25 >&2
for u in $(systemctl --failed --plain --no-legend | awk '{{print $1}}'); do
    echo "--- why $u failed:" >&2
    journalctl -q -b -u "$u" -o short-monotonic --no-pager | tail -n 20 >&2
done
""")
        got = dict(line.split("=", 1) for line in state.splitlines() if "=" in line)
        if got.get("version") != "1.0":
            note(f"Undo did not bring the old version back (version {got.get('version') or 'none'})")
        if got.get("home") != "kept":
            note("Undo changed files in Home")
        if got.get("wifi") != "1":
            note("Undo lost a Wi-Fi network")
        if got.get("apps") != "0":
            note("after Undo, Flint still thinks the makers' apps of the newer system are there")
        if got.get("trigger") != "0":
            note("the undone update would be installed again")
        if "U-9" not in got.get("notice", ""):
            note("no notice U-9 after Undo")
        if got.get("left") != "0":
            note("notes of the Undo were left behind")
        if got.get("kept") != "1":
            note("the system from before the Undo was not kept for a week")
        if got.get("archives") != "256":
            note("the downloads are no longer outside of the undo copies")
        if "orphan" in got:
            note(f"a kernel nobody owns is left: {got['orphan']}")
        if got.get("failed", "").strip():
            note(f"failed units after Undo: {got['failed']}")

    # --- As it was, and a normal start ------------------------------------------------------
    guest(LIB + """
test_update_cleanup
rm -f /home/flint-undo-test /etc/NetworkManager/system-connections/undo-test.nmconnection
rm -f /var/lib/flint/updates/notices/U-9.json
# The system from before the Undo goes after a week: pretend that it's over.
for d in /.snapshots/updates/undone-*; do mv "$d" /.snapshots/updates/undone-20250101-000000; done
/usr/lib/flint/undo-copies tidy >&2 || true
! ls -d /.snapshots/updates/undone-* >&2 || { echo 'the system from before the Undo cannot be deleted'; exit 1; }""")
    restart_and_wait("after-undo", 300)
    if "flint.undo=" in guest("cat /proc/cmdline"):
        note("the Undo entry started twice")
    guest("""for i in $(seq 120); do systemctl is-active --quiet flint-unplugd && exit 0; sleep 1; done
echo 'flint-unplugd is not running'; exit 1""", timeout=150)
except VMError as e:
    note(str(e))

if problems:
    print("; ".join(problems))
    sys.exit(1)
print("an update was installed at restart with one full start; Undo brought the old version back and kept files and Wi-Fi")
