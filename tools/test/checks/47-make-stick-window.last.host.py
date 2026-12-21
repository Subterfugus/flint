#!/usr/bin/env python3
# smoke-timeout: 2400
# smoke-stage: 2 needs the internet (GitHub) and a few minutes; build.yml runs it after 47-make-stick
"""Runs on the BUILD PC while the VM is still running (a ".last.host" check).

Make a Flint stick's WINDOW (/usr/bin/flint-make-stick, decisions N11) on the
real desktop of a dev image: the real Plasma session, system bus, polkit and
service (check 47-make-stick proves the service alone). Keys are pressed on the
VM's keyboard; what the window shows is read as a screen reader reads it (lib/
window_probe.py) and kept as pictures (make-stick-window/*.png in the results;
the small ones are printed into this log as base64 too, between "---- begin"
and "---- end" lines). It plugs in USB sticks of its own (files here, so that it
can tell whether anything was written to them):

  1. the Start menu has the app; it starts as the person, without a Python error
  2. no other stick: "No other USB stick is plugged in"; then a stick with two
     named parts is shown as it is, nothing chosen; a stick too small for the
     release and one with 4096-byte sectors can't be chosen and say why
  3. the newest release is found online (GitHub): its date and size. A dev image
     is newer than any release, and the window says so and refuses (as it
     must); then a stand-in /etc/flint/build-info (bind-mounted for the length
     of the check, as 47 does with the release key) says the stick was made from
     that release, and "Try again" finds it
  4. a stick chosen with the keyboard: "Erase this stick?" names it; the box, then
     "Erase and make the stick": polkit asks for the password and its question
     names the stick. Cancel there: back in the window, nothing written
  5. the window closed while polkit asks: no crash; it goes, and its program ends
     once the question is answered, both with Cancel and with the password typed
     (then nothing is written either: the window handed over no download)
  6. one real start through the window, password typed: the download from
     GitHub begins and is written; Cancel shortly after: the stick's start is
     erased again, and the window is back on its first page
Nothing of the 4.5 GB is downloaded but the first few dozen MB.

GitHub answers at most 60 questions an hour from one internet address without
an account, and a build machine's address is shared: the check asks GitHub
(without using up a question) how many are left. If too few, it waits up to 15
minutes for more; if longer, it says so, shows the window's own words for it,
and ends with "SKIP" after point 3: then 4 to 6 were not seen."""
import hashlib
import json
import os
import re
import shlex
import struct
import sys
import tempfile
import time
import base64
import zlib

sys.path.insert(0, os.path.join(os.environ["FLINT_DIR"], "packages/flint-unplugd/test"))
import vmstick                                                   # noqa: E402
from vmstick import VMError, vmctl                               # noqa: E402

USER = os.environ.get("FLINT_USER", "flint")
PASSWORD = "flint"              # the dev image's test user (hooks/50-dev-user.sh)
RESULTS = os.path.join(os.environ["FLINT_RESULTS"], "make-stick-window")
WORK = "/run/flint-check-msw"   # in the VM
RELEASE = "20261216-020946"     # the newest public release (signed with config/release-signers)
RELEASE_DAY = "16 December 2026"
IMG_BYTES = 9161408512          # its img_bytes
TITLE = "Make a Flint stick"
MiB = 1 << 20
LINE_STARTS = ("The newest Flint", "Looking for the newest", "This PC isn't connected", "This Wi-Fi",
               "Flint couldn't", "GitHub", "What Flint", "This copy of Flint", "Flint can't")

vm = vmstick.VM()
problems = []
said = []                       # the result lines, printed again at the end


class TurnedAway(Exception):
    """GitHub won't answer this internet address's questions for a while."""


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


def result(point, text):
    line = f"POINT {point}: {text}"
    print(line, flush=True)
    said.append(line)


# --- Inside the VM ------------------------------------------------------------------------

def guest(script, timeout=60, check=True):
    status, out, err = vmctl.agent_run(vm.mode, script, timeout=timeout)
    if check and status != 0:
        raise VMError(f"a command in the VM ended with status {status}: "
                      f"{(out + err).decode('utf-8', 'replace').strip()[-400:]}")
    return out.decode("utf-8", "replace")


AS_USER = ('mapfile -d "" e < /proc/$(pgrep -o -u {u} -x plasmashell)/environ\n'
           'runuser -u {u} -- env -i "${{e[@]}}" QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1 PYTHONDONTWRITEBYTECODE=1 ')


def probe(*args, timeout=60):
    command = AS_USER.format(u=shlex.quote(USER)) + f"python3 {WORK}/window_probe.py "
    command += " ".join(shlex.quote(str(a)) for a in args)
    return json.loads(guest(command, timeout).strip().splitlines()[-1])


def press(*combos):
    with vmctl.QMP(vm.mode) as q:
        for combo in combos:
            vmctl.press(q, combo)


def type_text(text):
    with vmctl.QMP(vm.mode) as q:
        vmctl.type_text(q, text)


def app_pids():
    out = guest(f"pgrep -u {shlex.quote(USER)} -f '^/usr/bin/python3 /usr/bin/flint-make-stick' || true")
    return [int(x) for x in out.split()]


def alive(pid):
    return pid in app_pids()


# --- What is on the screen -----------------------------------------------------------------

shots = [0]


def screen():
    path = os.path.join(RESULTS, "screen.ppm")
    vm.qmp("screendump", {"filename": path})
    with open(path, "rb") as f:
        f.readline()
        size = f.readline()
        while size.startswith(b"#"):
            size = f.readline()
        width, height = map(int, size.split())
        f.readline()
        data = f.read(width * height * 3)
    os.unlink(path)
    return width, height, data


def png_bytes(picture):
    w, h, data = picture
    raw = b"".join(b"\0" + data[y * w * 3:(y + 1) * w * 3] for y in range(h))

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def crop(picture, x, y, cw, ch):
    w, h, data = picture
    x, y = max(0, min(x, w - 1)), max(0, min(y, h - 1))
    cw, ch = max(1, min(cw, w - x)), max(1, min(ch, h - y))
    return cw, ch, b"".join(data[((y + r) * w + x) * 3:((y + r) * w + x + cw) * 3] for r in range(ch))


def smaller(picture, width):
    w, h, data = picture
    if w <= width:
        return picture
    height = h * width // w
    rows = []
    for y in range(height):
        sy = y * h // height
        rows.append(b"".join(data[(sy * w + x * w // width) * 3:(sy * w + x * w // width) * 3 + 3]
                             for x in range(width)))
    return width, height, b"".join(rows)


def show(name, picture):
    """Print a picture into the log (base64 of a PNG), as boot-test.py --show does."""
    text = base64.b64encode(png_bytes(picture)).decode()
    print(f"---- begin {name} (small PNG, base64)")
    for i in range(0, len(text), 120):
        print(text[i:i + 120])
    print(f"---- end {name}", flush=True)


def picture(name, around=(), whole=False):
    """The screen, saved whole; the windows `around` cut out at full size (or the
    whole screen made smaller) and printed into the log."""
    shots[0] += 1
    stem = f"{shots[0]:02d}-{name}"
    try:
        pic = screen()
    except (VMError, OSError, ValueError) as e:
        print(f"(no picture {stem}: {e})")
        return
    with open(os.path.join(RESULTS, f"{stem}-screen.png"), "wb") as f:
        f.write(png_bytes(pic))
    if around:
        x0 = min(w["x"] for w in around) - 6
        y0 = min(w["y"] for w in around) - 6
        x1 = max(w["x"] + w["width"] for w in around) + 6
        y1 = max(w["y"] + w["height"] for w in around) + 6
        part = crop(pic, int(x0), int(y0), int(x1 - x0), int(y1 - y0))
        with open(os.path.join(RESULTS, f"{stem}.png"), "wb") as f:
            f.write(png_bytes(part))
        show(f"make-stick-window-{stem}.png", part)
    if whole or not around:
        show(f"make-stick-window-{stem}-screen.png", smaller(pic, 800))


# --- The window as a screen reader sees it ---------------------------------------------------

def tree(pid):
    try:
        return probe("tree", pid)
    except (VMError, ValueError, IndexError) as e:
        print(f"(couldn't read the window: {e})")
        return []


def labels(t):
    return [e["name"] for e in t if e["role"] in ("label", "static", "text", "heading") and e["name"]]


def has(t, text, role=None):
    return any(text in e["name"] and (role is None or e["role"] == role) for e in t)


def entry(t, name, roles=("push button", "button")):
    return next((e for e in t if e["role"] in roles and e["name"].replace("&", "") == name), None)


def enabled(e):
    return e is not None and "enabled" in e["states"] and "sensitive" in e["states"]


def focused(t):
    return [e for e in t if "focused" in e["states"]]


def items(t):
    return [e for e in t if e["role"] == "list item"]


def dump(t, why):
    print(f"--- what the window shows ({why}):")
    for e in t:
        print(f"    {'  ' * min(e['depth'], 8)}{e['role']}: {e['name']!r} {','.join(e['states'])}")


def wait_tree(pid, test, seconds, what):
    end = time.monotonic() + seconds
    while True:
        t = tree(pid)
        if t and test(t):
            return t
        if time.monotonic() > end:
            dump(t, f"waited {seconds} s for {what}")
            raise VMError(f"the window never showed {what}")
        time.sleep(1)


def windows():
    try:
        return probe("windows")
    except (VMError, ValueError, IndexError) as e:
        print(f"(couldn't list the windows: {e})")
        return []


def window_of(pid):
    return next((w for w in windows() if w["pid"] == pid and w["title"].startswith(TITLE)), None)


def activate(window):
    probe("activate", window["id"])
    time.sleep(0.7)


def tab_to(pid, wanted, most=30):
    """Press Tab until the keyboard is on what `wanted(entry)` likes. -> the presses."""
    for n in range(most + 1):
        t = tree(pid)
        if any(wanted(e) for e in focused(t)):
            return n
        if n < most:
            press("tab")
            time.sleep(0.3)
    dump(t, "Tab never got there")
    raise VMError("Tab never reached it")


def named(name):
    return lambda e: e["name"].replace("&", "") == name


def start_window():
    """As a click in the Start menu: kstart --application, which looks the app up as
    the menu does. -> (pid, window)."""
    before = app_pids()
    probe("start", "flint-make-stick", f"{WORK}/kstart.log")
    end = time.monotonic() + 40
    while time.monotonic() < end:
        new = [p for p in app_pids() if p not in before]
        if new:
            w = window_of(new[0])
            if w:
                time.sleep(1.5)         # (until it is drawn)
                return new[0], w
        time.sleep(1)
    print(guest(f"cat {WORK}/kstart.log; ps -ef | grep -i make-stick | grep -v grep; true"))
    raise VMError("Make a Flint stick's window never came")


def new_window(before, seconds, mine):
    known = {w["id"] for w in before}
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        for w in windows():
            if w["id"] not in known and w["pid"] != mine:
                return w
        time.sleep(0.5)
    return None


def gone(window, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if all(w["id"] != window["id"] for w in windows()):
            return True
        time.sleep(0.5)
    return False


def ends(pid, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if not alive(pid):
            return True
        time.sleep(0.5)
    return False


# --- The sticks (files on this PC) -------------------------------------------------------------

def plug(path, device, serial, sector=None):
    vm.nodes += 1
    node = f"msw{os.getpid()}n{vm.nodes}"
    vm.qmp("blockdev-add", {"driver": "raw", "node-name": node, "file": {"driver": "file", "filename": path}})
    try:
        if sector is None:
            vm.qmp("device_add", {"driver": "usb-storage", "bus": "xhci.0", "drive": node, "id": device,
                                  "serial": serial, "removable": True})
        else:
            # (usb-storage keeps 512-byte sectors whatever it is told: a USB stick
            # whose disk is added by hand, and plugged in once it has one.)
            vm.qmp("device_add", {"driver": "usb-bot", "bus": "xhci.0", "id": device, "serial": serial})
            vm.plugged[device] = None
            vm.qmp("device_add", {"driver": "scsi-hd", "bus": f"{device}.0", "scsi-id": 0, "lun": 0,
                                  "drive": node, "removable": True, "serial": serial,
                                  "logical_block_size": sector, "physical_block_size": sector})
            vm.qmp("qom-set", {"path": f"/machine/peripheral/{device}", "property": "attached", "value": True})
    except VMError:
        if vm.plugged.pop(device, 0) is None:
            unplug(device)
        vm.qmp("blockdev-del", {"node-name": node})
        raise
    vm.plugged[device] = node
    return guest(f"for i in $(seq 30); do n=$(lsblk -dnro NAME,SERIAL | awk '$2 == \"{serial}\" {{print $1}}'); "
                 "[ -n \"$n\" ] && udevadm settle && echo $n && exit 0; sleep 1; done; "
                 "echo 'the stick never showed up'; exit 1").split()[-1]


def unplug(device):
    """Pull it out; its image is let go of as soon as QEMU allows."""
    node = vm.plugged.pop(device, None)
    with vmctl.QMP(vm.mode) as q:
        q.cmd("device_del", {"id": device})
        q.wait_event("DEVICE_DELETED", {"device": device})
    for attempt in range(20):
        if node is None:
            return
        try:
            vm.qmp("blockdev-del", {"node-name": node})
            return
        except VMError:
            if attempt == 19:
                raise
            time.sleep(0.5)


def content(path):
    """The stick's content (every 4 KiB page that isn't all zeros, with its place),
    and how much of the file is allocated: if either changes, something was written."""
    digest, allocated = hashlib.sha256(), 0
    with open(path, "rb") as f:
        fd, at = f.fileno(), 0
        end = os.fstat(fd).st_size
        while at < end:
            try:
                start = os.lseek(fd, at, os.SEEK_DATA)
            except OSError:
                break
            stop = os.lseek(fd, start, os.SEEK_HOLE)
            allocated += stop - start
            f.seek(start)
            pos = start
            while pos < stop:
                block = f.read(min(MiB, stop - pos))
                for i in range(0, len(block), 4096):
                    page = block[i:i + 4096]
                    if page.count(0) != len(page):
                        digest.update(struct.pack(">Q", pos + i) + page)
                pos += len(block)
            at = stop
    return digest.hexdigest(), allocated


def read_at(path, offset, size):
    with open(path, "rb") as f:
        f.seek(offset)
        return f.read(size)


def untouched(before, path, what):
    now = content(path)
    if now != before:
        note(f"{what}: the stick was written to ({before[1]} -> {now[1]} bytes allocated)")
        return False
    return True


# --- The steps -------------------------------------------------------------------------------------

def choose(pid, window, want):
    """The stick whose words have `want`, chosen with the keyboard; then Enter."""
    activate(window)
    tabs = tab_to(pid, lambda e: e["role"] in ("list", "list item"))
    for key in ["spc"] + ["down"] * 5 + ["up"] * 6:
        t = tree(pid)
        chosen = [e for e in items(t) if "selected" in e["states"]]
        if chosen and want in chosen[0]["name"]:
            break
        press(key)
        time.sleep(0.4)
    else:
        dump(t, "choosing")
        raise VMError("the stick couldn't be chosen with the arrow keys")
    if not enabled(entry(t, "Make the stick…")):
        note("a stick is chosen, but \"Make the stick…\" can't be pressed")
    print(f"chosen with the keyboard: Tab {tabs} times, then arrow keys")
    press("ret")
    return wait_tree(pid, lambda t: has(t, "Erase this stick?"), 20, '"Erase this stick?"')


def ask_password(pid, window, name):
    """On "Erase this stick?": tick the box, press the button. -> polkit's window."""
    activate(window)
    box = entry(tree(pid), "Erase everything on this stick", ("check box",))
    if box is None or "checked" not in box["states"]:
        tab_to(pid, named("Erase everything on this stick"))
        press("spc")
    wait_tree(pid, lambda t: "checked" in (entry(t, "Erase everything on this stick", ("check box",))
                                               or {"states": []})["states"], 10, "the box ticked")
    tab_to(pid, named("Erase and make the stick"))
    before = windows()
    press("spc")
    prompt = new_window(before, 30, pid)
    if prompt is None:
        picture(f"{name}-no-password-window", whole=True)
        dump(tree(pid), "after \"Erase and make the stick\"")
        raise VMError("no password window came")
    time.sleep(2)                       # (until it is drawn)
    return prompt


def polkit_said():
    """What polkit sent its password window (BeginAuthentication), as dbus-monitor saw it."""
    return guest(f"cat {WORK}/polkit.txt 2>/dev/null; true")


def answer_prompt(prompt, password=None):
    """Cancel polkit's question (Escape), or type the password."""
    front = next((w for w in windows() if w["front"]), None)
    if not front or front["id"] != prompt["id"]:
        print(f"(the password window isn't in front: {front and front['title']!r}; giving it the keyboard)")
        activate(prompt)
    if password is None:
        press("esc")
    else:
        type_text(password)
        press("ret")
    if not gone(prompt, 15):
        if password is None and probe("press", prompt["pid"], "Cancel"):
            note("Escape didn't close the password window; its Cancel button did")
        if not gone(prompt, 10):
            raise VMError("the password window stays")


def allowance():
    """(questions left, when there are 60 again), from GitHub's own count for this
    internet address (asking it uses up none), asked from inside the VM."""
    out = guest("python3 -c 'import json, urllib.request as u; d = json.load(u.urlopen(u.Request("
                "\"https://api.github.com/rate_limit\", headers={\"User-Agent\": \"Flint check\"}), timeout=30))"
                "[\"resources\"][\"core\"]; print(d[\"remaining\"], d[\"reset\"])'", timeout=60, check=False)
    try:
        left, reset = map(int, out.split()[-2:])
    except ValueError:
        print(f"(GitHub's count couldn't be read: {out.strip()[-200:]!r})")
        return None, None
    return left, reset


def make_room(need):
    """Wait (up to 15 minutes) until GitHub answers `need` more questions from here."""
    left, reset = allowance()
    if left is None or left >= need:
        print(f"GitHub answers {left} more questions from here")
        return
    wait = reset - time.time() + 5
    print(f"GitHub answers only {left} more questions from here, {need} are needed; 60 again in {wait:.0f} s")
    if wait > 15 * 60:
        raise TurnedAway(f"GitHub answers only {left} more questions from this internet address for "
                         f"{wait / 60:.0f} minutes")
    time.sleep(max(0, wait))


def unit_of(pid):
    return guest(f"cat /proc/{pid}/cgroup 2>/dev/null; true").strip()


def main():
    os.makedirs(RESULTS, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="msw-", dir=vmstick.VMDIR)
    good, small, big = (os.path.join(tmp, n) for n in ("good.img", "small.img", "sectors.img"))
    for path, size in ((good, 32 << 30), (small, 2 << 30), (big, 32 << 30)):
        with open(path, "wb") as f:
            f.truncate(size)
    t0 = guest("date +%s").strip()
    seen_before = guest("cat /var/lib/flint/make-stick/newest-release 2>/dev/null; true").strip()
    bound = False
    cgroups = []
    turned_away = None
    try:
        # --- Ready ----------------------------------------------------------------------------
        guest(f"""set -e
rm -rf {WORK}; install -d -m 0755 {WORK}
cp "$FLINT_REPO_IN_VM/tools/test/lib/desktop.py" "$FLINT_REPO_IN_VM/tools/test/lib/window_probe.py" {WORK}/
chmod 0644 {WORK}/*.py
: > {WORK}/kstart.log; chown {shlex.quote(USER)} {WORK}/kstart.log
loginctl unlock-sessions || true
# Any other USB stick (the one smoke.py attached for check 47) is taken away first.
for d in $(lsblk -dnro NAME,SERIAL | awk '$2 ~ /^flint-extra/ {{print $1}}'); do
    [ "$(cat /sys/block/$d/removable 2>/dev/null)" = 1 ] || [ -n "$(udevadm info -q property -n $d | grep -x ID_BUS=usb)" ] || continue
    echo "taking $d away"; echo 1 > /sys/block/$d/device/delete
done
udevadm settle
# What polkit asks its password window to show.
if command -v dbus-monitor > /dev/null; then
    systemd-run --quiet --collect --unit=flint-check-msw-polkit -p StandardOutput=file:{WORK}/polkit.txt \\
        dbus-monitor --system "type='method_call',interface='org.freedesktop.PolicyKit1.AuthenticationAgent'"
else
    systemd-run --quiet --collect --unit=flint-check-msw-polkit -p StandardOutput=file:{WORK}/polkit.txt \\
        stdbuf -oL busctl monitor --system --match "type='method_call',interface='org.freedesktop.PolicyKit1.AuthenticationAgent'"
fi
grep FLINT_BUILD= /etc/flint/build-info || true
""".replace("$FLINT_REPO_IN_VM", "/run/flint-test/repo"))
        probe("a11y")
        try:
            make_room(5)            # (each window asks once, Try again once more)
        except TurnedAway as e:
            turned_away = str(e)

        # --- 1. The Start menu, and the start ---------------------------------------------------
        print(guest(r"""shell=$(pgrep -o -u "$1" -x plasmashell)
dirs=$(tr '\0' '\n' < /proc/$shell/environ | sed -n 's/^XDG_DATA_DIRS=//p')
IFS=: read -r -a list <<< "${dirs:-/usr/local/share:/usr/share}"
for d in "${list[@]}"; do
    f=$d/applications/flint-make-stick.desktop
    [ -f "$f" ] || continue
    echo "the Start menu's launcher: $f"
    grep -E '^(Name|Exec|NoDisplay|Hidden|Categories|OnlyShowIn|NotShowIn)=' "$f"
    exit 0
done
echo "no flint-make-stick.desktop along XDG_DATA_DIRS=$dirs"; exit 1
""".replace('"$1"', shlex.quote(USER))))
        pid, window = start_window()
        who = guest(f"ps -o user= -p {pid}").strip()
        cgroups.append(unit_of(pid))
        print(f"started: pid {pid}, as {who}, {cgroups[-1]}; its window: {window}")
        if who != USER:
            note(f"the window runs as {who}, not as {USER}")

        # --- 2./3. The first page, no other stick; the release online --------------------------
        t = wait_tree(pid, lambda t: has(t, "No other USB stick is plugged in")
                      and not has(t, "Looking for the newest Flint online"), 120,
                      'the empty list and the release line')
        dump(t, "first page")
        line = next((x for x in labels(t) if x.startswith(LINE_STARTS)), "")
        picture("home-no-stick", [window])
        if enabled(entry(t, "Make the stick…")):
            note('"Make the stick…" can be pressed with no stick')
        result(2, 'no other stick: the list says "No other USB stick is plugged in." '
               f'("Make the stick…" {"enabled" if enabled(entry(t, "Make the stick…")) else "disabled"})')
        result(3, f"the release line said first: {line!r}")
        if "made from a newer Flint" in line:
            # A dev image is newer than any release: as it must, it won't write an older one.
            guest(f"""set -e
sed 's/^FLINT_BUILD=.*/FLINT_BUILD={RELEASE}/' /etc/flint/build-info > {WORK}/build-info
chmod 0644 {WORK}/build-info
mount --bind {WORK}/build-info /etc/flint/build-info
systemctl stop flint-make-stickd.service || true
grep FLINT_BUILD= /etc/flint/build-info""")
            bound = True
            activate(window)
            tabs = tab_to(pid, named("Try again"))
            press("spc")
            t = wait_tree(pid, lambda t: not has(t, "Looking for the newest Flint online")
                          and any(x.startswith(LINE_STARTS) and "made from a newer" not in x for x in labels(t)),
                          120, "the release line after Try again")
            line = next((x for x in labels(t) if x.startswith(LINE_STARTS)), "")
            result(3, f"with a stand-in build-info ({RELEASE}), Try again (Tab {tabs} times, Space): {line!r}")
        online = line.startswith(f"The newest Flint is from {RELEASE_DAY}.") and "(4.5 GB)" in line
        picture("home-release", [window])
        if not online and line.startswith("GitHub"):
            turned_away = turned_away or "GitHub turned this internet address away (too many questions)"
            result(3, f"{turned_away}: the window says so, as it should ({line!r}). Points 4 to 6 were NOT seen")
            raise TurnedAway(turned_away)
        if not online:
            note(f"the newest release wasn't found online: {line!r}")
            raise VMError("without the release, the rest can't be done")

        # --- 2. Sticks ---------------------------------------------------------------------------------
        name = plug(good, "msw-good", "flint-msw-good")
        guest(f"""set -e
sgdisk --clear --new=1:1MiB:+64MiB --typecode=1:0700 --new=2:0:+64MiB --typecode=2:8300 /dev/{name} > /dev/null
udevadm settle
mkfs.vfat -n HOLIDAY /dev/{name}1 > /dev/null
mkfs.ext4 -q -F -E nodiscard -L Music /dev/{name}2
sync; blockdev --flushbufs /dev/{name}; udevadm trigger -w /dev/{name}; udevadm settle""", timeout=120)
        t = wait_tree(pid, lambda t: any("HOLIDAY" in e["name"] for e in items(t)), 60, "the plugged-in stick")
        dump(t, "a stick plugged in")
        stick = next(e for e in items(t) if "HOLIDAY" in e["name"])
        words = stick["name"].split(". Everything")[0]
        picture("home-stick", [window])
        chosen = [e for e in items(t) if "selected" in e["states"]]
        result(2, f"a stick plugged in: {stick['name']!r} ({','.join(stick['states'])}); "
               f"chosen for the person: {[e['name'] for e in chosen] or 'nothing'}")
        if "“HOLIDAY”" not in words or "“Music”" not in words:
            note(f"the stick isn't described with its parts: {words!r}")
        if chosen or enabled(entry(t, "Make the stick…")):
            note("something was chosen for the person")
        if not enabled(stick):
            note("the good stick can't be chosen")
        guest_small = plug(small, "msw-small", "flint-msw-small")
        guest(f"mkfs.vfat -I -n SMALL /dev/{guest_small} > /dev/null; sync; udevadm trigger -w /dev/{guest_small}; "
              "udevadm settle", timeout=60)
        try:
            guest_big = plug(big, "msw-sectors", "flint-msw-4k", sector=4096)
            sectors = guest(f"cat /sys/block/{guest_big}/queue/logical_block_size").strip()
            result(2, f"a stick with {sectors}-byte sectors plugged in (QEMU usb-bot and scsi-hd)")
            if sectors != "4096":
                note(f"the VM presented {sectors}-byte sectors, not 4096: that stick proves nothing")
            guest(f"mkfs.vfat -I -n BIGBLOCKS /dev/{guest_big} > /dev/null; sync; "
                  f"udevadm trigger -w /dev/{guest_big}; udevadm settle", timeout=60)
        except VMError as e:
            guest_big = None
            result(2, f"the VM couldn't present a stick with 4096-byte sectors: {e}")
        t = wait_tree(pid, lambda t: any("SMALL" in e["name"] for e in items(t))
                      and (guest_big is None or any("BIGBLOCKS" in e["name"] for e in items(t))), 60,
                      "the small stick and the one with big sectors")
        dump(t, "three sticks")
        picture("home-three-sticks", [window])
        for label, want in (("SMALL", "Too small: the new Flint needs 9.2 GB just to be written."),
                            ("BIGBLOCKS", "This drive can't hold Flint")):
            e = next((e for e in items(t) if label in e["name"]), None)
            if e is None:
                continue
            result(2, f"{label}: {e['name']!r} ({','.join(e['states']) or 'no states'})")
            if want not in e["name"]:
                note(f"{label}: its note isn't {want!r}")
            if "selectable" in e["states"]:
                note(f"{label} can be chosen")
        before = content(good)

        # --- 4. Chosen, "Erase this stick?", polkit's question, Cancel --------------------------------
        t = choose(pid, window, "HOLIDAY")
        dump(t, "Erase this stick?")
        texts = " ".join(labels(t))
        if words not in texts or "That is all 2 parts on it." not in texts:
            note(f"\"Erase this stick?\" doesn't name the stick ({words!r}): {texts!r}")
        result(4, f'"Erase this stick?": {texts!r}; the keyboard is on '
               f'{[e["name"] for e in focused(t)]}')
        picture("erase-this-stick", [window])
        prompt = ask_password(pid, window, "erase")
        print(f"the password window: {prompt}")
        picture("password", [prompt], whole=True)
        agent = tree(prompt["pid"])
        dump(agent, "the password window")
        on_screen = " | ".join(labels(agent))
        asked = polkit_said()
        print("--- what polkit sent the password window:\n" + asked)
        message = re.findall(r'string "(Type your Flint password[^"]*)"', asked)
        result(4, f"polkit's question (as polkit sent it): {message[-1] if message else asked[-300:]!r}")
        result(4, f"the password window shows: {on_screen!r}")
        if not message or words not in message[-1]:
            note("polkit's question doesn't name the stick")
        if words not in on_screen and "$(stick)" not in on_screen:
            print("(the password window's own words, as a screen reader reads them, don't have the stick's: "
                  "look at the picture)")
        if "$(stick)" in on_screen or (message and "$(stick)" in message[-1]):
            note("the password window shows $(stick) as it is")
        answer_prompt(prompt)
        t = wait_tree(pid, lambda t: enabled(entry(t, "Erase and make the stick")), 30,
                      "the window back after Cancel")
        picture("after-cancel", [window])
        ok = untouched(before, good, "Cancel in the password window")
        page = '"Erase this stick?"' if has(t, "Erase this stick?") else "another page"
        result(4, f"Cancel in the password window: back on {page}, "
               f"the button can be pressed again; keyboard on {[e['name'] for e in focused(t)]}; "
               f"the stick {'untouched' if ok else 'WRITTEN TO'}")

        # --- 5. The window closed while polkit asks ----------------------------------------------------
        prompt = ask_password(pid, window, "close-cancel")
        activate(window)
        press("alt-f4")
        hidden = gone(window, 10)
        still = alive(pid)
        picture("closed-while-asking", [prompt], whole=True)
        answer_prompt(prompt)
        ended = ends(pid, 30)
        result(5, f"closed (Alt+F4) while polkit asked: the window {'went' if hidden else 'STAYED'}, its program "
               f"{'waited' if still else 'had ended'}; after Cancel in the password window it "
               f"{'ended' if ended else 'DID NOT END'}")
        if not hidden or not ended:
            note("closing the window while polkit asks: it didn't go, or its program didn't end")
        untouched(before, good, "the window closed, then Cancel")

        pid, window = start_window()
        cgroups.append(unit_of(pid))
        t = wait_tree(pid, lambda t: any("HOLIDAY" in e["name"] for e in items(t))
                      and has(t, f"The newest Flint is from {RELEASE_DAY}."), 120, "the stick, opened again")
        result(5, "opened again: the first page, with the sticks and the release")
        choose(pid, window, "HOLIDAY")
        prompt = ask_password(pid, window, "close-password")
        activate(window)
        press("alt-f4")
        hidden = gone(window, 10)
        answer_prompt(prompt, PASSWORD)
        ended = ends(pid, 40)
        time.sleep(3)
        ok = untouched(before, good, "the window closed, then the password typed")
        result(5, f"closed while polkit asked, then the password typed: the window {'went' if hidden else 'STAYED'}, "
               f"its program {'ended' if ended else 'DID NOT END'}, the stick {'untouched' if ok else 'WRITTEN TO'}")
        print(guest(f"journalctl -b -u flint-make-stickd --since=@{t0} -o cat --no-pager | tail -n 20; true"))
        if not hidden or not ended:
            note("closing the window, then typing the password: it didn't go, or its program didn't end")
        # The service began (the password was typed), and stopped before anything
        # was written: the window handed over no download. (Asked as root here.)
        job = json.loads(json.loads(guest("busctl --json=short call org.flint.MakeStick1 /org/flint/MakeStick1 "
                                          "org.flint.MakeStick1 GetState"))["data"][0])["job"]
        result(5, f"the service's job after that: {job and job['error']}")
        # ("left" is only said once the stick was opened for writing: here it never was.)
        if not job or not job["error"] or job["error"].get("code") != "no-download" \
                or job["error"].get("left") not in (None, "untouched"):
            note(f"after the window closed and the password was typed, the service's job was {job}")

        # --- 6. One real start, cancelled while it writes ----------------------------------------------
        pid, window = start_window()
        cgroups.append(unit_of(pid))
        wait_tree(pid, lambda t: any("HOLIDAY" in e["name"] for e in items(t))
                  and has(t, f"The newest Flint is from {RELEASE_DAY}."), 120, "the first page, once more")
        result(6, "opened once more: the first page (the last job was dismissed)")
        behind = read_at(good, MiB, 16 * MiB)     # (the stick's first part, before)
        choose(pid, window, "HOLIDAY")
        prompt = ask_password(pid, window, "write")
        answer_prompt(prompt, PASSWORD)
        progress = re.compile(r"Downloading and writing the new Flint: ([0-9.]+) (MB|GB) of 4\.5 GB")
        end = time.monotonic() + 240
        written = None
        while time.monotonic() < end:
            t = tree(pid)
            found = [progress.search(x) for x in labels(t)]
            found = next((m for m in found if m), None)
            if found:
                written = found.group(0)
                if found.group(2) == "GB" or float(found.group(1)) >= 40:
                    break
            if has(t, "The stick wasn't made"):
                break
            time.sleep(2)
        dump(t, "making the stick")
        picture("writing", [window])
        result(6, f"the progress page said: {[x for x in labels(t) if 'Flint' in x or 'stick' in x]!r}")
        if not written or has(t, "The stick wasn't made"):
            note(f"the stick wasn't being written: {labels(t)!r}")
            raise VMError("no writing to cancel")
        activate(window)
        tabs = tab_to(pid, named("Cancel"))
        press("spc")
        time.sleep(0.3)
        t = tree(pid)
        stopping = [x for x in labels(t) if x.startswith("Stopping")]
        picture("stopping", [window])
        # Until the first page lists the sticks again, it must never show the
        # wiped one as it was before (its parts' names).
        stale, end = [], time.monotonic() + 120
        while True:
            t = tree(pid)
            home = entry(t, "Make the stick…") is not None
            if home:
                stale += [e["name"] for e in items(t) if "HOLIDAY" in e["name"]]
            if home and any("Empty" in e["name"] for e in items(t)) or has(t, "The stick wasn't made"):
                break
            if time.monotonic() > end:
                dump(t, "after Cancel")
                raise VMError("the first page never came back with the wiped stick")
            time.sleep(0.2)
        if stale:
            note(f"after Cancel, the first page showed the wiped stick as it was before: {stale[0]!r}")
        dump(t, "after Cancel")
        picture("after-stop", [window])
        time.sleep(2)
        head, tail = read_at(good, 0, MiB), read_at(good, (32 << 30) - MiB, MiB)
        middle = read_at(good, IMG_BYTES - MiB, MiB)
        some = read_at(good, MiB, 16 * MiB) != behind
        wiped = head.count(0) == MiB and tail.count(0) == MiB and middle.count(0) == MiB
        began = some
        result(6, f"Cancel (Tab {tabs} times, Space) after {written}: {stopping or 'no Stopping text seen'}; then "
               f"{'the first page' if entry(t, 'Make the stick…') else labels(t)}, the stick listed as "
               f"{[e['name'] for e in items(t) if 'Empty' in e['name']]} (as before: {stale or 'never'}); "
               f"the stick's start, end and the "
               f"end of the image {'are zeros' if wiped else 'ARE NOT ERASED'}; the 16 MiB behind the first: "
               f"{'changed, the writing had begun' if began else 'UNCHANGED'}")
        if not wiped or not began or entry(t, "Make the stick…") is None:
            note("a cancelled start: not wiped, not begun, or not back on the first page")
        print(guest(f"journalctl -b -u flint-make-stickd --since=@{t0} -o cat --no-pager | tail -n 20; true"))

        # --- 1./5. Closed at the end ---------------------------------------------------------------------
        activate(window)
        press("alt-f4")
        if not ends(pid, 20):
            note("the window, closed on its first page, didn't end")
    except TurnedAway:
        pass
    except (VMError, OSError, ValueError, StopIteration) as e:
        note(f"stopped: {e}")
        picture("stopped", whole=True)
        for p in app_pids():
            dump(tree(p), f"program {p} when it stopped")
    finally:
        # --- 1./5. Python errors, crashes ----------------------------------------------------------------
        try:
            log = guest(f"""cat {WORK}/kstart.log
journalctl -b --since=@{t0} --no-pager -o short-monotonic _UID=$(id -u {shlex.quote(USER)}) \\
    | grep -iE 'make.stick|Traceback|QThread|abort|dumped|segfault' | tail -n 80
journalctl -b --since=@{t0} --no-pager -o short-monotonic | grep -E 'dumped core|code=dumped|systemd-coredump' | tail -n 20
command -v coredumpctl > /dev/null && coredumpctl --no-pager list --since=@{t0} 2>&1 | tail -n 5
true""", timeout=90)
            print("--- the app's lines in the log:\n" + log)
            print("--- where the window's programs ran:\n" + "\n".join(cgroups))
            bad = [x for x in log.splitlines() if re.search(r"Traceback|QThread: Destroyed|dumped core|code=dumped"
                                                           r"|Aborted|Segmentation", x)]
            if bad:
                note(f"Python errors or crashes in the log: {bad[:3]}")
            result(1, f"kstart --application found the Start menu's app; it ran as {USER}; errors or crashes "
                   f"in the log: {bad[:3] or 'none'}")
            for p in app_pids():
                guest(f"kill {p}; true")
            guest(f"""systemctl stop flint-check-msw-polkit.service 2>/dev/null
{'umount /etc/flint/build-info' if bound else 'true'}
systemctl stop flint-make-stickd.service
f=/var/lib/flint/make-stick/newest-release
if [ -n {shlex.quote(seen_before)} ]; then echo {shlex.quote(seen_before)} > $f; else rm -f $f; fi
true""")
            for device in list(vm.plugged):
                unplug(device)
        except VMError as e:
            note(f"cleaning up: {e}")
        for path in (good, small, big):
            os.unlink(path)
        os.rmdir(tmp)
    print("\n".join(said))
    if turned_away and not problems:
        vmstick.skipped(f"Make a Flint stick's window: GitHub turned this runner away ({turned_away}); points 1 to 3 "
                        "seen, 4 to 6 not")
    if problems:
        vmstick.failed(f"{len(problems)} problem(s): " + "; ".join(problems)[:600])
    vmstick.passed("Make a Flint stick's window on the real desktop: sticks, release, polkit's question naming the "
                   "stick, Cancel, closing while asked, and a cancelled real start all as they should be")


main()
