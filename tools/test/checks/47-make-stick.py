#!/usr/bin/python3
# smoke-timeout: 900
# smoke-stage: 2 needs a USB stick of at least 256 MB (--disk stick.img:usb); run alone
"""Make a Flint stick, through its service org.flint.MakeStick1 as its window
uses it (package flint-backup; docs/decisions.md N11), on a second USB stick.
The window's download is played by this check: it hands over a small release
made here and signed with a key made here (bind-mounted over the stick's
/usr/share/flint/release-signers for the length of the check, which needs root
in the VM; the service itself takes no key, file or address from its caller).

    truncate -s 1G out/test-disks/stick.img
    tools/test/smoke.py --stage 2 --modes uefi-sb --only 47-make-stick --disk out/test-disks/stick.img:usb

(.github/workflows/build.yml runs it so on every dev image it builds.) It looks at
  - which sticks are offered: never this PC's own disks, never Flint's own stick
  - what is refused before anything is written: a made-up token, a list that
    isn't signed by Flint, a list older than one already seen, a data handle
    that isn't a pipe
  - a damaged download: stopped, and the stick's start and end wiped
  - the window (its end of the pipe) going away halfway: stopped ("short"), wiped
  - Cancel while it writes: stopped, wiped
  - a good one: the stick holds exactly the image, read back from the stick
  - then, as udev sees a stick like a fresh Flint stick (same labels; its /boot
    and EFI part even with this stick's own IDs): its parts are hidden from Files
    (UDISKS_IGNORE), nothing of it is mounted, and this stick's /dev/disk/by-uuid
    links still lead to this stick (flint-hostguard's link_priority).
udisks is stopped meanwhile (as in 48), so the new stick isn't switched off and
the checks after this one still see it.

The service runs as it does on a stick: its systemd sandbox, the pipe handed
over the system bus, zstd started through setpriv as "nobody"."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

import dbus

sys.path[:0] = ["/usr/lib/flint"]
import flint_sticks as fs

NAME, PATH = "org.flint.MakeStick1", "/org/flint/MakeStick1"
SIGNERS = "/usr/share/flint/release-signers"
SEEN = "/var/lib/flint/make-stick/newest-release"
VERSION = "20991231-235959"
MiB = 1 << 20
problems = []


def done(status, text):
    print(text[:300])
    sys.exit(status)


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


def sh(*args, **kwargs):
    return subprocess.run(args, check=True, capture_output=True, text=True, **kwargs).stdout


def extra_disks():
    kinds = os.environ.get("FLINT_EXTRA_DISKS", "").split()
    found = {}
    for line in sh("lsblk", "-d", "-n", "-r", "-o", "NAME,SERIAL").splitlines():
        name, _, serial = line.partition(" ")
        if serial.startswith("flint-extra"):
            found[name] = kinds[int(serial[len("flint-extra"):]) - 1]
    return found


def service():
    return dbus.Interface(dbus.SystemBus().get_object(NAME, PATH, introspect=False), NAME)


def state():
    return json.loads(str(service().GetState(timeout=60)))


def sticks(seq):
    end = time.monotonic() + 60
    while True:
        now = state()
        if now["looked"] and any(s["id"] == seq for s in now["sticks"]) or time.monotonic() > end:
            return now["sticks"]
        time.sleep(1)


def make(stick, manifest, signature, feed, writing=None, handle=None):
    """Start, hand over the download (feed(write)), wait for the end. -> (result, error)
    writing(): called once, when the job writes. handle: what to hand over instead
    of a pipe's reading end."""
    r, w = os.pipe()
    try:
        number = int(service().Start(stick["id"], stick["token"], dbus.ByteArray(manifest),
                                     dbus.ByteArray(signature), dbus.types.UnixFd(r if handle is None else handle),
                                     signature="ssayayh", timeout=120))
    except dbus.DBusException as e:
        os.close(w)
        return None, {"code": e.get_dbus_name().rpartition(".")[2], "text": e.get_dbus_message()}
    finally:
        os.close(r)

    def download():
        try:
            feed(lambda b: os.write(w, b))
        except OSError:
            pass
        finally:
            os.close(w)
    threading.Thread(target=download, daemon=True).start()
    end = time.monotonic() + 600
    while time.monotonic() < end:
        job = state()["job"]
        if not job or job["number"] != number:
            return None, {"code": "lost", "text": "the service forgot the job"}
        if not job["running"]:
            service().Dismiss(number)
            return job["result"], job["error"]
        if writing and job["stage"] == "write":
            writing, call = None, writing
            call()
        time.sleep(0.5)
    service().Cancel()
    return None, {"code": "slow", "text": "took too long"}


def read(dev, offset, size):
    fd = os.open(dev, os.O_RDONLY | os.O_DIRECT)
    try:
        return fs.read_at(fd, offset, size)
    finally:
        os.close(fd)


def build_release(work, own):
    """A small disk that udev takes for a fresh Flint stick, and its signed release."""
    img = os.path.join(work, f"flint-{VERSION}.img")
    sh("truncate", "-s", "200M", img)
    sh("sgdisk", "--clear", "--new=1:1MiB:+1MiB", "--typecode=1:EF02", "--new=2:0:+64MiB", "--typecode=2:EF00",
       "--new=3:0:+64MiB", "--typecode=3:8300", "--new=4:0:0", "--typecode=4:8309", img)
    loop = sh("losetup", "-fP", "--show", img).strip()
    try:
        boot_id = sh("blkid", "-s", "UUID", "-o", "value", own.part(3)).strip()
        esp_id = sh("blkid", "-s", "UUID", "-o", "value", own.part(2)).strip().replace("-", "")
        sh("mkfs.vfat", "-F", "32", "-n", "FLINT-EFI", "-i", esp_id, f"{loop}p2")
        sh("mkfs.ext4", "-q", "-F", "-L", "flint-boot", "-U", boot_id, f"{loop}p3")
        key = os.path.join(work, "factory")
        with open(key, "wb") as f:
            f.write(b"public factory key of this check")
        sh("cryptsetup", "luksFormat", "--batch-mode", "--type", "luks2", "--pbkdf", "pbkdf2", "--pbkdf-force-iterations",
           "1000", "--label", "flint-root", "--key-file", key, f"{loop}p4")
    finally:
        sh("losetup", "-d", loop)
    sh("zstd", "-q", "-3", "-f", img, "-o", img + ".zst")
    with open(img, "rb") as f:
        image = f.read()
    with open(img + ".zst", "rb") as f:
        zst = f.read()
    parts = [zst[i:i + 4 * MiB] for i in range(0, len(zst), 4 * MiB)]
    stem = f"flint-{VERSION}"
    lines = ["flint-image-manifest 1", f"file={stem}.img.zst", "channel=release", f"version={VERSION}"]
    lines += [f"part={stem}.img.zst.{n:03d} {len(p)} {hashlib.sha256(p).hexdigest()}" for n, p in enumerate(parts, 1)]
    lines += [f"zst_bytes={len(zst)}", f"zst_sha256={hashlib.sha256(zst).hexdigest()}", f"img_bytes={len(image)}",
              f"img_sha256={hashlib.sha256(image).hexdigest()}"]
    manifest = ("\n".join(lines) + "\n").encode()
    sh("ssh-keygen", "-q", "-t", "rsa", "-b", "3072", "-N", "", "-C", "check-47", "-f", os.path.join(work, "key"))
    path = os.path.join(work, f"{stem}.manifest")
    with open(path, "wb") as f:
        f.write(manifest)
    sh("ssh-keygen", "-q", "-Y", "sign", "-f", os.path.join(work, "key"), "-n", "flint-image", path)
    with open(path + ".sig", "rb") as f:
        signature = f.read()
    with open(os.path.join(work, "key.pub"), encoding="ascii") as f:
        public = " ".join(f.read().split()[:2])
    with open(os.path.join(work, "signers"), "w", encoding="ascii") as f:
        f.write(f'flint-release namespaces="flint-image" {public}\n')
    return image, parts, manifest, signature


def feeder(parts, damage=None, stop_at=None, wait=None):
    """The window's download. stop_at: the pipe is closed after this many bytes
    (the window went away). wait: an Event waited for after half of the first
    part (at most 120 s)."""
    def feed(write):
        sent = 0
        for n, part in enumerate(parts):
            if n == damage:
                part = part[:1000] + bytes([part[1000] ^ 1]) + part[1001:]
            view = memoryview(part)
            if n == 0 and wait is not None:
                half = len(view) // 2
                while sent < half:
                    sent += write(view[sent:half])
                view = view[half:]
                wait.wait(120)
            while len(view):
                chunk = view
                if stop_at is not None:
                    if sent >= stop_at:
                        return
                    chunk = view[:stop_at - sent]
                k = write(chunk)
                sent += k
                view = view[k:]
    return feed


def wiped(what):
    if read(target.path, 0, MiB) != bytes(MiB) or read(target.path, target.size - MiB, MiB) != bytes(MiB):
        note(f"{what}: the stick's start or end wasn't wiped")


kinds = extra_disks()
usb = [name for name, kind in kinds.items() if kind == "usb"]
if not usb:
    done(77, "no extra USB stick attached (smoke.py --disk stick.img:usb)")
target = fs.Disk(usb[0])
if target.size < 256 * MiB:
    done(77, f"the extra USB stick is too small: {fs.nice_size(target.size)}")
mine = fs.own()
own_links = {p: os.path.realpath(p) for p in (f"/dev/disk/by-uuid/{sh('blkid', '-s', 'UUID', '-o', 'value', mine.part(n)).strip()}"
                                               for n in (2, 3))}
work = tempfile.mkdtemp(prefix="flint-check-47-")
seen_before = open(SEEN, encoding="utf-8").read() if os.path.exists(SEEN) else None
mounted = False
try:
    sh("systemctl", "mask", "--runtime", "--now", "udisks2.service")
    image, parts, manifest, signature = build_release(work, mine)
    sh("mount", "--bind", os.path.join(work, "signers"), SIGNERS)
    mounted = True
    sh("systemctl", "stop", "flint-make-stickd.service")     # (a fresh one reads the key above)

    found = sticks(target.seq)
    offered = {s["id"]: s for s in found}
    numbers = {name: fs.read_text(f"/sys/block/{name}/diskseq") for name in os.listdir("/sys/block")}
    for name, number in numbers.items():
        if number in offered and kinds.get(name) != "usb":
            note(f"{name} ({'Flint runs from it' if name == mine.name else kinds.get(name, 'not a stick')}) is offered")
    stick = offered.get(target.seq)
    if not stick or not stick["usable"]:
        raise RuntimeError(f"the USB stick isn't offered: {found}")
    before = read(target.path, 0, MiB) + read(target.path, target.size - MiB, MiB)

    def fresh():
        """The stick as the service lists it now. (After every job, even a refused
        one, the service forgets the list until it has looked again.)"""
        return {s["id"]: s for s in sticks(target.seq)}[target.seq]

    # Refused before anything is written.
    refusals = []
    for what, token, m in (("a made-up token", "0" * 64, manifest),
                           ("a list that isn't signed by Flint", None,
                            manifest.replace(b"channel=release", b"channel=release "))):
        s = fresh()
        _, error = make(dict(s, token=token) if token else s, m, signature, feeder(parts))
        refusals.append(error and error["code"])
        if not error or error["code"] not in ("changed", "not-genuine"):
            note(f"{what}: not refused ({error})")
    os.makedirs(os.path.dirname(SEEN), exist_ok=True)
    with open(SEEN, "w", encoding="utf-8") as f:
        f.write("29990101-000000\n")
    _, error = make(fresh(), manifest, signature, feeder(parts))
    refusals.append(error and error["code"])
    if not error or error["code"] != "older":
        note(f"an older release than one already seen: not refused ({error})")
    os.unlink(SEEN)
    # Anything but the reading end of a pipe is refused.
    with open(os.devnull, "rb") as nothing:
        _, error = make(fresh(), manifest, signature, feeder(parts), handle=nothing.fileno())
    refusals.append(error and error["code"])
    if not error or error["code"] != "Failed":
        note(f"a data handle that isn't a pipe: not refused ({error})")
    if read(target.path, 0, MiB) + read(target.path, target.size - MiB, MiB) != before:
        note("a refused stick was written to")
    print(f"refused before writing: {refusals}", flush=True)

    # A damaged download: stopped, and wiped.
    _, error = make(fresh(), manifest, signature, feeder(parts, damage=len(parts) - 1))
    if not error or error["code"] != "damaged" or error.get("left") != "wiped":
        note(f"a damaged download: {error}")
    wiped("after a damaged download")
    print(f"damaged download: {error and error['code']}, the stick {error and error.get('left')}", flush=True)

    # The window goes away halfway (its end of the pipe closes).
    _, error = make(fresh(), manifest, signature, feeder(parts, stop_at=sum(map(len, parts)) // 2))
    if not error or error["code"] != "short" or error.get("left") != "wiped":
        note(f"the window going away halfway: {error}")
    wiped("after the window went away")
    print(f"window gone halfway: {error and error['code']}, the stick {error and error.get('left')}", flush=True)

    # Cancel while it writes.
    go_on = threading.Event()
    cancelled = []

    def cancel():
        cancelled.append(bool(service().Cancel()))
        go_on.set()
    _, error = make(fresh(), manifest, signature, feeder(parts, wait=go_on), writing=cancel)
    go_on.set()
    if cancelled != [True] or not error or error["code"] != "cancelled" or error.get("left") != "wiped":
        note(f"Cancel while writing: Cancel said {cancelled}, the end was {error}")
    wiped("after Cancel")
    print(f"Cancel while writing: {error and error['code']}, the stick {error and error.get('left')}", flush=True)

    # A good one.
    result, error = make(fresh(), manifest, signature, feeder(parts))
    if error:
        note(f"a good release wasn't written: {error}")
    elif hashlib.sha256(read(target.path, 0, len(image))).digest() != hashlib.sha256(image).digest():
        note("the stick doesn't hold the image")
    sh("udevadm", "settle", "--timeout=30")
    time.sleep(2)
    for part in fs.Disk(target.name).parts.values():
        known = fs.udev_values(f"/sys/class/block/{part.name}")
        if known.get("ID_FS_LABEL") in ("FLINT-EFI", "flint-boot", "flint-root") and known.get("UDISKS_IGNORE") != "1":
            note(f"the new stick's {known.get('ID_FS_LABEL')} isn't hidden from Files")
        if known.get("FLINT_DISK_CLASS") != "removable":
            note(f"the new stick's {part.name} is classed {known.get('FLINT_DISK_CLASS')}")
    if target.name in sh("findmnt", "-r", "-n", "-o", "SOURCE"):
        note("something of the new stick is mounted")
    for link, was in own_links.items():
        if os.path.realpath(link) != was:
            note(f"{link} leads to {os.path.realpath(link)} now, not to this stick")
    for part in fs.Disk(target.name).parts.values():
        if os.listdir(f"/sys/class/block/{part.name}/holders"):
            note(f"the new stick's {part.name} was opened (its lock, or as part of something)")
    print(f"written: {result}", flush=True)
finally:
    if mounted:
        subprocess.run(["umount", SIGNERS], check=False)
    subprocess.run(["systemctl", "stop", "flint-make-stickd.service"], check=False)
    if seen_before is None:
        if os.path.exists(SEEN):
            os.unlink(SEEN)
    else:
        with open(SEEN, "w", encoding="utf-8") as f:
            f.write(seen_before)
    subprocess.run(["systemctl", "unmask", "--runtime", "udisks2.service"], check=False)
    subprocess.run(["systemctl", "start", "udisks2.service"], check=False)
    subprocess.run(["rm", "-rf", "--one-file-system", work], check=False)

if problems:
    done(1, f"{len(problems)} problem(s): {problems[0]}")
done(0, "Make a Flint stick: refuses, wipes and writes as it should; the new stick stays hidden and closed")
