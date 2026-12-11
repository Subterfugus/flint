#!/usr/bin/python3
# flint-health shows the right notice at the right time (CK-H1 to CK-H6,
# CK-C4, CK-M1/M2 notice parts; docs/design/clock-power-health.md §4.3,
# §1.4, §7; decisions G2, G5, G8, G9). Every rule is run with made-up facts
# (FLINT_HEALTH_FAKE) and a throw-away memory file, so nothing on the VM
# changes. Also: every notice text is plain words, with no Linux terms.
import json, os, subprocess, sys, tempfile

HEALTH = "/usr/lib/flint/flint-health"
GiB = 1 << 30
DAY = 86400
T0 = 1797000000.0          # a fixed "now"
tmp = tempfile.mkdtemp()
state = os.path.join(tmp, "health.json")
failures = []

BASE = {
    "now": T0, "session": "s1", "free": 20 * GiB,
    "errors": {"write_errs": 0, "read_errs": 0, "flush_errs": 0,
               "corruption_errs": 0, "generation_errs": 0},
    "scrub": {}, "reserve_released": None, "reserve_exists": True,
    "backup_last_success": T0 - DAY, "backup_last_failure": None,
    "spare_untried": False, "backup_tool": False, "unclean": None,
    "usb_reset_days": [], "mem_total": 8 * GiB, "stick_speed": 5000,
    "stick_version": 3.0, "host_usb3": True, "zone": "America/New_York",
    "zone_offset": -18000, "ntp_synced": True, "rtc_offset": -18000,
    "updates": [], "pc": "pcA",
}


def run(**facts):
    f = dict(BASE, **facts)
    fake = os.path.join(tmp, "fake.json")
    with open(fake, "w") as fh:
        json.dump(f, fh)
    env = dict(os.environ, FLINT_HEALTH_STATE=state, FLINT_HEALTH_FAKE=fake,
               FLINT_HEALTH_LIB=tmp)
    out = subprocess.run([HEALTH, "--dry-run"], env=env, capture_output=True,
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

# Backups (CK-H4): 13 days old nothing, 15 days H-7; never and 3 days of use H-6.
fresh(); run()
expect("backup 13 days", run(backup_last_success=T0 - 13 * DAY, session="s2"), [])
expect("backup 15 days", run(backup_last_success=T0 - 15 * DAY, session="s3"), ["H-7"])
fresh()
expect("no backup, day 1", run(backup_last_success=None), [])
expect("no backup, day 2", run(backup_last_success=None, now=T0 + DAY, session="d2"), [])
expect("no backup, day 3", run(backup_last_success=None, now=T0 + 2 * DAY, session="d3"), ["H-6"])

# One non-urgent notice per sign-in, most important first (H-4 before H-7).
fresh(); run()
expect("one per sign-in", run(free=int(2.5 * GiB), backup_last_success=T0 - 15 * DAY,
       session="s2"), ["H-4"])
expect("the other one next time", run(free=int(2.5 * GiB), backup_last_success=T0 - 15 * DAY,
       session="s3", now=T0 + 3600), ["H-7"])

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
expect("3 GB, another PC", run(mem_total=3 * GiB, session="m3", pc="pcB"), ["L-1"])

# S-1 / S-2 (CK-M2): USB 3 stick in a USB 2 port; a PC with only USB 2.
fresh()
expect("slow port", run(stick_speed=480), ["S-1"])
fresh()
expect("only slow ports", run(stick_speed=480, host_usb3=False), ["S-2"])
fresh()
expect("USB 2 stick in USB 2 port, USB 3 PC", run(stick_speed=480, stick_version=2.0), [])

# Updates (UP §10.2): urgent U-3 plus the session's one non-urgent U-5.
fresh(); run()
ups = [{"id": "U-3", "urgent": True, "created": "2026-12-10T10:00:00", "args": {"date": "3 December 2026"}},
       {"id": "U-5", "urgent": False, "created": "2026-12-10T10:00:00", "args": {"n": 2}}]
expect("update notices", run(updates=ups, session="s2"), ["U-3", "U-5"])
expect("update notices again", run(updates=ups, session="s3"), ["U-3"])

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
