#!/usr/bin/python3
# flint-health shows the right notice at the right time (CK-H1 to CK-H6,
# CK-C4, CK-M1/M2 notice parts; docs/design/clock-power-health.md §4.3,
# §1.4, §7; decisions G2, G5, G8, G9), the spare stick's (B-3 to B-6,
# decision F4). Every rule is run with made-up facts
# (FLINT_HEALTH_FAKE) and a throw-away memory file, so nothing on the VM
# changes. Also: every notice text is plain words, with no Linux terms.
import json, os, subprocess, sys, tempfile

# (FLINT_HEALTH_BIN: the copy in the repository, to run this outside the VM.)
HEALTH = os.environ.get("FLINT_HEALTH_BIN", "/usr/lib/flint/flint-health")
GiB = 1 << 30
DAY = 86400
T0 = 1797000000.0          # a fixed "now"
tmp = tempfile.mkdtemp()
state = os.path.join(tmp, "health.json")
failures = []

BASE = {
    "now": T0, "session": "s1", "stick": "", "free": 20 * GiB,
    "errors": {"write_errs": 0, "read_errs": 0, "flush_errs": 0,
               "corruption_errs": 0, "generation_errs": 0},
    "scrub": {}, "reserve_released": None, "reserve_exists": True,
    "backup_last_success": T0 - DAY, "backup_last_failure": None,
    "spare_untried": False, "backup_tool": False, "unclean": None,
    "usb_reset_days": [], "mem_total": 8 * GiB, "stick_speed": 5000,
    "stick_usb3": True, "host_usb3": True, "zone": "America/New_York",
    "zone_offset": -18000, "ntp_synced": True, "rtc_offset": -18000,
    "updates": [], "pc": "pcA", "this_is_spare": None,
    "spare_old_password": "", "spare_old_recovery": "", "spare_errors": "",
    "spare_plugged": None, "backup_running": False, "make_room": False,
}


def run(**facts):
    f = dict(BASE, **facts)
    fake = os.path.join(tmp, "fake.json")
    with open(fake, "w") as fh:
        json.dump(f, fh)
    env = dict(os.environ, FLINT_HEALTH_STATE=state, FLINT_HEALTH_FAKE=fake,
               FLINT_HEALTH_LIB=tmp)
    out = subprocess.run([sys.executable, HEALTH, "--dry-run"], env=env, capture_output=True,
                         text=True, check=True).stdout
    return [l for l in out.splitlines() if l.startswith(("SHOW", "RELEASE"))]


def ids(lines):
    return [l.split()[1] if l.startswith("SHOW") else "RELEASE" for l in lines]


def expect(name, got, want):
    g = ids(got)
    print(f"{name}: {g}" + ("" if g == want else f"   <-- expected {want}"))
    for l in got:
        print("    " + l)
    if g != want:
        failures.append(name)


def fresh():
    if os.path.exists(state):
        os.remove(state)


# Quiet, healthy stick: nothing (and the counters' baseline is taken).
fresh()
expect("healthy", run(), [])

# H-1: read errors -> urgent, again at the next sign-in, once per sign-in.
err = dict(BASE["errors"], read_errs=2)
expect("H-1 read errors", run(errors=err), ["H-1"])
expect("H-1 same sign-in", run(errors=err), [])
expect("H-1 next sign-in", run(errors=err, session="s2"), ["H-1"])
expect("H-1 after a newer backup", run(errors=err, session="s3",
       backup_last_success=T0 + 60), ["H-1b"])

# Audit G3: one read error is not for ever. A whole check that began after it and
# found nothing wrong ends it; one that began before it, or found something, doesn't.
fresh(); run()
expect("H-1 again", run(errors=err, now=T0 + 100), ["H-1"])
iso = lambda t: __import__("datetime").datetime.fromtimestamp(t).astimezone().isoformat()
check = lambda began, ended, bad=0: {"started": iso(began), "finished": iso(ended), "uncorrectable": bad, "corrected": 0}
expect("H-1 a check that began before the error", run(errors=err, session="s2", now=T0 + 9000,
       scrub=check(T0 + 50, T0 + 8000)), ["H-1"])
expect("H-1 a check that found something", run(errors=err, session="s3", now=T0 + 20000,
       scrub=check(T0 + 10000, T0 + 19000, 2)), ["H-1"])
expect("H-1 a clean check", run(errors=err, session="s4", now=T0 + 40000,
       scrub=check(T0 + 30000, T0 + 39000)), [])
expect("H-1 gone for good", run(errors=err, session="s5", now=T0 + 50000,
       scrub=check(T0 + 30000, T0 + 39000)), [])
expect("H-1 a new error", run(errors=dict(err, read_errs=3), session="s5", now=T0 + 60000,
       scrub=check(T0 + 30000, T0 + 39000)), ["H-1"])
# ... and it doesn't come along to the spare with Home.
fresh(); run(stick="main")
expect("H-1 on the main stick", run(stick="main", errors=err), ["H-1"])
none = BASE["errors"]
expect("H-1 not on its spare", run(stick="spare", errors=none, session="s2", this_is_spare={"made": T0}), ["B-3"])
expect("H-1 the spare's own error", run(stick="spare", errors=dict(none, read_errs=1), session="s2",
       this_is_spare={"made": T0}), ["H-1"])
# A memory file from before the ID was kept: believed, but not on a spare.
for spare_now, want in ((None, ["H-1"]), ({"made": T0}, ["B-3"])):
    fresh(); run(); run(errors=err)
    with open(state) as fh:
        old = json.load(fh)
    if "stick" in old:
        failures.append("the made-up facts have a stick ID of their own")
    expect(f"H-1 in an older memory file, spare: {bool(spare_now)}", run(stick="this", errors=err if not spare_now else none,
           session="s2", this_is_spare=spare_now), want)

# H-2: write errors in two separate sign-ins, not one.
fresh(); run()
expect("H-2 first sign-in", run(errors=dict(BASE["errors"], write_errs=1)), [])
expect("H-2 second sign-in", run(errors=dict(BASE["errors"], write_errs=3),
       session="s2", now=T0 + 3600), ["H-2"])

# Space: H-4 under 3 GiB; under 512 MiB the emergency space is given back and
# H-3 appears; then H-5 once the release is recorded.
fresh(); run()
expect("H-4 getting full", run(free=int(2.5 * GiB), session="s2"), ["H-4"])
expect("H-3 almost full", run(free=400 << 20, session="s3"), ["RELEASE", "H-3"])
expect("H-5 emergency space used", run(free=int(1.3 * GiB), session="s3",
       reserve_exists=False, reserve_released=T0 + 10, now=T0 + 20), ["H-5"])

# Low space is always told (decision D1, trial 1): the first desktop has the
# whole stick, and nothing in /var/lib/flint/tail-state holds the notices back.
# (Before, "dirty" and "unread" hid them while the stick was nearly full.)
tail = os.path.join(tmp, "tail-state")
for word in ("dirty", "unread", "partial", "clean", "counterfeit", "fixed"):
    with open(tail, "w") as fh:
        fh.write(word + "\n")
    fresh(); run()
    expect(f"tail-state {word}, 2.5 GiB", run(free=int(2.5 * GiB), session="s2"), ["H-4"])
    expect(f"tail-state {word}, 250 MiB", run(free=250 << 20, session="s3", reserve_exists=False), ["H-3"])
os.remove(tail)

# Backups (CK-H4): 13 days old nothing, 15 days H-7; never and 3 days of use H-6.
fresh(); run()
expect("backup 13 days", run(backup_last_success=T0 - 13 * DAY, session="s2"), [])
expect("backup 15 days", run(backup_last_success=T0 - 15 * DAY, session="s3"), ["H-7"])
fresh()
expect("no backup, day 1", run(backup_last_success=None), [])
expect("no backup, day 2", run(backup_last_success=None, now=T0 + DAY, session="d2"), [])
expect("no backup, day 3", run(backup_last_success=None, now=T0 + 2 * DAY, session="d3"), ["H-6"])

# B-3: started from the spare. Once per sign-in, and it doesn't use up the
# sign-in's one non-urgent notice. A spare is never told "no backup yet" (H-6).
fresh(); run()
spare = {"this_is_spare": {"made": T0 - 2 * DAY}}
got = run(**spare, session="s2")
expect("B-3 using the spare", got, ["B-3"])
made = __import__("datetime").date.fromtimestamp(T0 - 2 * DAY).strftime("%B %Y")
if not (got and made in got[0]):
    failures.append("B-3 doesn't say when the copy was made")
expect("B-3 same sign-in", run(**spare, session="s2"), [])
expect("B-3 next sign-in, beside another", run(**spare, session="s3",
       free=int(2.5 * GiB)), ["B-3", "H-4"])
expect("B-3 spare without a date", run(this_is_spare={"made": None}, session="s4"), ["B-3"])
fresh()
for n in range(3):
    expect(f"spare, no backup, day {n + 1}", run(**spare, backup_last_success=None,
           now=T0 + n * DAY, session=f"d{n}"), ["B-3"])

# B-4 and B-6: about a spare, by name; at most once a week while it's true.
for nid, key in (("B-4", "spare_old_password"), ("B-6", "spare_errors")):
    fresh(); run()
    fact = {key: "SanDisk Ultra"}
    got = run(**fact, session="s2")
    expect(f"{nid} shown", got, [nid])
    if not (got and "SanDisk Ultra" in got[0]):
        failures.append(f"{nid} doesn't name the stick")
    expect(f"{nid} 6 days later", run(**fact, session="s3", now=T0 + 6 * DAY,
           backup_last_success=T0 + 5 * DAY), [])
    expect(f"{nid} 7 days later", run(**fact, session="s4", now=T0 + 7 * DAY,
           backup_last_success=T0 + 5 * DAY), [nid])
    expect(f"{nid} once fixed", run(**{key: ""}, session="s5", now=T0 + 15 * DAY,
           backup_last_success=T0 + 14 * DAY), [])
fresh(); run()
expect("B-6 before B-4", run(spare_errors="A", spare_old_password="A", session="s2"), ["B-6"])

# B-4 also for a recovery key made, replaced or removed after a spare's last
# backup (first-use review 2): by name, weekly, and a new case isn't held back
# by last week's password notice. The password case keeps its own words.
fresh(); run()
got = run(spare_old_recovery="Kingston", session="s2")
expect("B-4 recovery key", got, ["B-4"])
if not (got and "Kingston" in got[0] and "recovery key" in got[0] and "paper key" in got[0]):
    failures.append(f"B-4 doesn't say which spare has the old recovery key: {got}")
expect("B-4 recovery key 6 days later", run(spare_old_recovery="Kingston", session="s3", now=T0 + 6 * DAY), [])
got = run(spare_old_recovery="Kingston", spare_old_password="SanDisk Ultra", session="s4", now=T0 + 6 * DAY + 60)
expect("B-4 then the password too, without waiting a week", got, ["B-4"])
if not (got and "Kingston" in got[0] and "SanDisk Ultra" in got[0]):
    failures.append(f"B-4 for two spares doesn't name both: {got}")
expect("B-4 both, the day after", run(spare_old_recovery="Kingston", spare_old_password="SanDisk Ultra",
       session="s5", now=T0 + 7 * DAY + 60), [])
fresh(); run()
got = run(spare_old_password="SanDisk Ultra", session="s2")
if not (got and "old password" in got[0] and "recovery" not in got[0]):
    failures.append(f"B-4 password case changed its words: {got}")
# A memory file from before the recovery key case: last week's password notice counts.
fresh(); run()
with open(state) as fh:
    old = json.load(fh)
old["shown"]["B-4"] = {"t": T0 - DAY, "sess": "old"}
with open(state, "w") as fh:
    json.dump(old, fh)
expect("B-4 shown yesterday by an older Flint", run(spare_old_password="A", session="s2"), [])

# Low space opens Make room when it is there (first-use review, idea 3), Files if not.
fresh(); run()
for room, want in ((True, "Make room"), (False, "Open Files")):
    for name, facts in (("H-3", dict(free=400 << 20, reserve_exists=False)),
                        ("H-4", dict(free=int(2.5 * GiB))),
                        ("H-5", dict(free=int(1.3 * GiB), reserve_exists=False, reserve_released=T0 + 10))):
        fresh(); run()
        got = run(make_room=room, session=f"room{room}", now=T0 + 20, **facts)
        line = next((l for l in got if l.split()[:2] == ["SHOW", name]), "")
        if not (line.endswith(f"| {want}") or f"| {want} ·" in line):
            failures.append(f"{name} with Make room {'there' if room else 'missing'}: {got}")

# B-5: a known spare was plugged in. Once per plugging in, not when its backup
# is from the last 12 hours, not while a backup runs; doesn't wait for its turn.
fresh(); run()
def plugged(hours, uuid="11111111-2222-3333-4444-555555555555"):
    return {"spare_plugged": {"uuid": uuid, "last_ok": T0 - hours * 3600}}
expect("B-5 plugged in", run(**plugged(30)), ["B-5"])
expect("B-5 still plugged in", run(**plugged(30)), [])
expect("B-5 unplugged", run(), [])
expect("B-5 plugged in again", run(**plugged(30)), ["B-5"])
expect("B-5 another spare", run(**plugged(30, "other")), ["B-5"])
run()
expect("B-5 backed up 11 hours ago", run(**plugged(11)), [])
run()
expect("B-5 never backed up to", run(spare_plugged={"uuid": "new", "last_ok": None}), ["B-5"])
run()
expect("B-5 while a backup runs", run(**plugged(30), backup_running=True), [])
run()
expect("B-5 beside another", run(**plugged(30), session="s2", free=int(2.5 * GiB)),
       ["B-5", "H-4"])

# One non-urgent notice a day, most important first (H-4 before H-7): not more for
# who signs in often, not fewer for who only closes the lid (audit C7).
fresh(); run()
expect("one a day", run(free=int(2.5 * GiB), backup_last_success=T0 - 15 * DAY,
       session="s2"), ["H-4"])
expect("not the other one at the next sign-in", run(free=int(2.5 * GiB), backup_last_success=T0 - 15 * DAY,
       session="s3", now=T0 + 600), [])
expect("the other one the next day, without signing in", run(free=int(2.5 * GiB), backup_last_success=T0 - 15 * DAY,
       session="s3", now=T0 + DAY - 60), ["H-7"])

# H-8 (CK-H5): shown after an unclean end, the first three times only.
fresh(); run()
for n in range(1, 5):
    expect(f"unclean end {n}", run(unclean=T0 + n * 100, now=T0 + n * 100 + 50,
           session=f"u{n}"), ["H-8"] if n <= 3 else [])

# H-9 (CK-H6): bursts of USB resets on two days within a week.
fresh(); run()
d = lambda k: __import__("datetime").date.fromtimestamp(T0 - k * DAY).isoformat()
expect("resets one day", run(usb_reset_days=[d(1)], session="s2"), [])
expect("resets two days", run(usb_reset_days=[d(1), d(5)], session="s3"), ["H-9"])
expect("resets two days 8 days apart", (fresh(), run(usb_reset_days=[d(1), d(9)], session="s4"))[1], [])

# T-1: the time zone was never chosen.
fresh()
expect("zone not chosen", run(zone="Etc/UTC", zone_offset=0, rtc_offset=0), ["T-1"])

# T-2 (CK-C4): a Paris PC (clock 1 h ahead of UTC), Flint set to New York:
# nothing on the first day, the hint on the second, never again after.
fresh()
paris = dict(rtc_offset=3600)
expect("travel day 1", run(**paris), [])
expect("travel day 2", run(**paris, now=T0 + DAY, session="t2"), ["T-2"])
expect("travel day 3", run(**paris, now=T0 + 2 * DAY, session="t3"), [])
fresh()
expect("PC clock in UTC (Mac)", run(rtc_offset=0, now=T0 + DAY, session="t4"), [])
expect("not synchronised", run(rtc_offset=3600, ntp_synced=False), [])

# L-1 (CK-M1 notice): little memory, once per kind of PC.
fresh()
expect("3 GB PC", run(mem_total=3 * GiB), ["L-1"])
expect("3 GB PC again", run(mem_total=3 * GiB, session="m2"), [])
expect("3 GB, another PC", run(mem_total=3 * GiB, session="m3", pc="pcB", now=T0 + DAY), ["L-1"])

# S-1 / S-2 (CK-M2): USB 3 stick in a USB 2 port; a PC with only USB 2.
fresh()
expect("slow port", run(stick_speed=480), ["S-1"])
fresh()
expect("only slow ports", run(stick_speed=480, host_usb3=False), ["S-2"])
fresh()
expect("USB 2 stick in USB 2 port, USB 3 PC", run(stick_speed=480, stick_usb3=False), [])

# Is it a USB 3 stick? In a slow port it says "USB 2.1", like some that are no more.
import importlib.machinery, importlib.util
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("flint_health", HEALTH)
health = importlib.util.module_from_spec(importlib.util.spec_from_loader("flint_health", loader))
loader.exec_module(health)
USB2, USB3 = bytes.fromhex("07100206000000"), bytes.fromhex("0a100300 0e00010a ff07".replace(" ", ""))
for name, version, abilities, want in (
        ("a USB 3 stick", " 2.10", [USB2, USB3], True), ("a USB 2.1 stick", " 2.10", [USB2], False),
        ("a USB 3 stick, an older kernel", " 2.10", None, True), ("a USB 2 stick", " 2.00", None, False),
        ("a USB 3 stick in a fast port", " 3.20", [USB2, USB3], True)):
    dev = tempfile.mkdtemp(dir=tmp)
    with open(dev + "/version", "w") as fh:
        fh.write(version + "\n")
    if abilities is not None:
        with open(dev + "/bos_descriptors", "wb") as fh:
            body = b"".join(abilities)
            fh.write(bytes([5, 0x0f, 5 + len(body), 0, len(abilities)]) + body)
    if health.usb3_stick(dev) is not want:
        failures.append(f"{name} counts as USB 3: {not want}")
got = run(free=int(1.3 * GiB), session="h5", reserve_exists=False, reserve_released=T0 + 99 * DAY, now=T0 + 100 * DAY,
          backup_last_success=T0 + 100 * DAY)
if not any("about 3 GB" in line for line in got if "H-5" in line):
    failures.append(f"H-5 asks for another amount than what brings the emergency space back: {got}")

# Updates (UP §10.2): urgent U-3 plus the session's one non-urgent U-5.
fresh(); run()
ups = [{"id": "U-3", "urgent": True, "created": "2026-12-10T10:00:00", "args": {"date": "3 December 2026"}},
       {"id": "U-5", "urgent": False, "created": "2026-12-10T10:00:00", "args": {"n": 2}}]
expect("update notices", run(updates=ups, session="s2"), ["U-3", "U-5"])
expect("update notices again", run(updates=ups, session="s3"), ["U-3"])

# U-23: a failed Undo is told once, with its date when the writer gives one.
fresh(); run()
u23 = [{"id": "U-23", "created": "2026-12-16T08:00:00Z", "args": {"date": "3 December 2026"}}]
got = run(updates=u23, session="s2", free=int(2.5 * GiB))
expect("U-23 beside the day's notice", got, ["U-23", "H-4"])
if not (got and "3 December 2026" in got[0]):
    failures.append(f"U-23 doesn't give the copy's date: {got}")
expect("U-23 next sign-in", run(updates=u23, session="s3"), [])

# Plain words: no notice text uses Linux or technical terms.
texts = subprocess.run([HEALTH, "--list"], capture_output=True, text=True, check=True).stdout
print(texts)
import re
bad = ["linux", "btrfs", "scrub", "zram", "kernel", "systemd", "sudo", "terminal",
       "partition", "mount", "root", "luks", "ntp", "rtc", "daemon", "debian",
       "dpkg", "apt", "packages?", "swap", "discover", "journal", "cache",
       "filesystem", "file system", "dmesg", "usb-storage", "polkit", "flathub"]
for line in texts.splitlines():
    if line.startswith("###"):
        continue
    low = line.split(":", 1)[-1].lower()
    for w in bad:
        if re.search(r"\b" + w + r"\b", low):
            failures.append(f"jargon '{w}' in {line[:40]}")
    if "/" in low:
        failures.append(f"a path in {line[:40]}")

if failures:
    print("FAILED: " + "; ".join(failures))
    sys.exit(1)
print("every notice rule gives the expected notices; all texts in plain words")
