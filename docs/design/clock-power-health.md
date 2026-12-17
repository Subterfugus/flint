# Flint design: clock, sleep, data safety and stick health

> **Status (2026-12-12): built, and run in virtual PCs.** The package
> `flint-system` implements this document (task W1.2); its checks (60–69) pass in
> all three start-up modes. So do `flint-unplugd`'s (§8), with sleep, a swapped
> stick and a dead one (51–54, 93, 99). Never tried: sleep on a real PC, a real
> monthly check, long pull and low-memory runs, real hardware.
> **Resolves:** audit 4 findings H2, H5, M3, M8, L3, L5, L6
> (`out/audit/4-unbuilt-design.md`), security review D9 (`out/audit/security-sol.md`)
> and runtime audit L9 (`out/audit/3-runtime-privacy.md`).
> **Read against:** `SPEC.md`, `build.sh`, `config/packages/`, `hooks/` on the
> `m2-integration` worktree.
> **Labels used below:** *verified* means checked in upstream source, Debian
> package contents or the built rootfs, with the source named. *Needs a test*
> means unconfirmed, followed by the exact test.
>
> Where this document and `docs/decisions.md` differ, `decisions.md` wins.
> This document **owns**: the clock policy, the travel hint, sleep
> settings, the pull-loss statements and flush settings, stick health
> (monthly check, error watch, emergency space), the **single notifier
> `flint-health`** and **the one list of all its notices** (§4.3), fewer-writes
> settings, low-memory handling, and `flint-unplugd`. Nearby things other packages
> ship: the log limits and the time service (`flint-privacy`), no hibernation
> (`flint-hostguard`), Brave's cache in memory (`flint-apps`), and the copy of the
> encryption header (`backup.md` §14.1).

---

## Decisions for the owner (all taken as recommended)

Each has a recommendation. Everything else in this document follows from these
and needs no decision.

1. **PC clock.** Flint reads the PC's hardware clock as local time, the way
   Windows does, and never writes to it, so Windows shows the right time
   afterwards. *Recommended: yes.*
2. **Where Flint gets the time.** Use Debian's built-in time service with
   Debian's public time servers. It sends nothing about you beyond your
   internet address. The alternative is a second program (chrony) with
   tamper-proof "NTS" time servers: more parts, little privacy gain.
   *Recommended: Debian's built-in service.*
3. **Time zone.** Ask for the time zone during first setup, preselected from
   the country you chose. Also show a one-off hint when a PC's own
   clock shows it is in a different zone. No looking up your location on the
   internet. *Recommended: yes to both.*
4. **Sleep.** Closing a laptop lid and leaving the PC idle put it to sleep, as
   now. Hibernation stays switched off. *Recommended: yes.*
5. **Event log (journal).** Keep two weeks of system log, at most 50 MB, on the
   encrypted stick, so problems can be diagnosed after a restart. The
   alternative is keeping the log only in memory, which leaves no trace of where
   the stick has been but also nothing to debug with.
   *Recommended: two weeks on the stick.*
6. **Spare copy of the disk-lock header.** Keep a copy of the main stick's
   encryption header only inside the encrypted spare stick, refreshed at every
   backup. Do not also keep an unencrypted copy on the main stick.
   *Recommended: spare stick only.*
7. **Emergency space.** Flint holds back 1 GB of the stick and gives it up
   automatically when the stick is nearly full, so you can still log in and
   delete files. *Recommended: yes.*
8. **"Not shut down properly" note.** After the stick was pulled or the power
   went off, the next start shows a short note explaining what was kept. It is
   shown the first three times only. *Recommended: yes.*

---

## 1. Clock and time zone (H5)

### 1.1 What Debian would do (verified)

- The image's zone is `Etc/UTC` until first setup asks for the real one. Without
  `/etc/adjtime` systemd would treat the hardware clock (RTC) as UTC.
- In UTC mode, once timesyncd has synchronised, it clears the kernel's
  `STA_UNSYNC` flag. That turns on the kernel's "11-minute mode", which copies
  system time to the RTC every 11 minutes (systemd v257
  `src/timesync/timesyncd-manager.c`, lines 275–281: *"An unset STA_UNSYNC will
  enable the kernel's 11-minute mode, which syncs the system time periodically to
  the RTC."*). Windows keeps the RTC in local time, so after a Flint session
  Windows is off by the UTC offset. This is a change to the host PC.

### 1.2 Options compared

| Option | Windows afterwards | Flint before network | RTC writes | Verdict |
|---|---|---|---|---|
| A. RTC = UTC (Debian default) | Wrong by the UTC offset | Wrong by the offset on Windows PCs | Every 11 min, plus timedated | Rejected |
| B. RTC = UTC, try to block writes | Unchanged | Wrong by the offset on Windows PCs | The kernel's 11-minute mode can't be switched off at runtime while NTP disciplines the clock | Rejected |
| **C. RTC = local time, plus a guard on timedated** | **Unchanged** | **Right on Windows PCs** (most hosts); wrong by the offset on Macs and Linux PCs until the first sync | **None** | **Recommended** |

Why C writes nothing (verified in systemd v257 source):

1. **timesyncd.** With `LOCAL` in `/etc/adjtime` it logs *"All system time to
   RTC updates are disabled"* (`timesyncd.c` line 191) and always sets
   `STA_UNSYNC` (`timesyncd-manager.c` line 280–281: *"In case the RTC runs in
   local time, never touch the RTC"*). So the kernel's 11-minute mode never runs.
2. **timedated** (what Plasma's *Date & Time* settings call) still writes the
   RTC in local mode: `method_set_timezone` step 4 *"Sync RTC from system clock,
   with the new delta"* (`timedated.c` line 717–728), `method_set_time` *"Sync
   down to RTC"* (line 919–926), and `method_set_local_rtc`. `hwclock_set()`
   opens `/dev/rtc` read-only and calls `ioctl(RTC_SET_TIME)`
   (`src/timedate/hwclock-util.c` line 38–42), so the unit's existing
   `DeviceAllow=char-rtc r` does **not** stop it. The guard below gives
   timedated a private `/dev` with no RTC. Its write calls then fail, and
   timedated ignores the failure (`log_debug_errno(... "ignoring")`), so
   changing the zone or the time still works.
3. **Other writers.** No `hwclock` service runs under systemd. Flint schedules
   no RTC wake alarms (those touch only the alarm registers, not the time).
   chrony with `rtcsync` would re-enable 11-minute mode, so chrony is not used
   (decision 2).

### 1.3 Configuration

`/etc/adjtime`, written once by `hooks/10-system.sh` (not shipped in a package,
because timedated owns and rewrites this file):

```
0.0 0 0.0
0
LOCAL
```

`/usr/lib/systemd/system/systemd-timedated.service.d/flint-no-rtc.conf`
(package `flint-system`):

```ini
# Flint: never write the host PC's hardware clock (SPEC "Clock and time zone").
# timedated writes the RTC when the zone or time is changed; without an RTC
# device in its private /dev those writes fail and are ignored.
[Service]
PrivateDevices=yes
```

`/usr/lib/systemd/timesyncd.conf.d/60-flint-system.conf`:

```ini
# Flint: Debian's default servers (0-3.debian.pool.ntp.org) stay as the
# fallback list; NetworkManager does not hand DHCP time servers to timesyncd.
[Time]
# Save the "last known time" stamp hourly instead of every 60 s (fewer writes).
SaveIntervalSec=3600
```

`systemd-timesyncd` is in `config/packages/10-base.list` by name, and `chrony` is
pinned out.

**Privacy of time sync (verified):** timesyncd puts a random nonce, not the
PC's clock, in the request's transmit-timestamp field (`timesyncd-manager.c`
line 128–129), so the request reveals nothing but your IP address and, through
the server name, that you run Debian. The server names are looked up through
systemd-resolved like all other DNS. Time sync is not authenticated. A hostile
network could shift the clock, which matters mainly for certificate checks. NTS
via chrony would fix that at the cost of a second daemon, a removed `rtcsync`
line and a bootstrap exception for PCs with a dead clock battery (decision 2).

**Dead clock battery:** timesyncd moves the clock forward at boot to the
timestamp of `/var/lib/systemd/timesync/clock` if the RTC is older
(`timesyncd.c` `load_clock_timestamp`). Plain NTP needs no valid certificates,
so the first sync works even if the RTC says 2001.

### 1.4 Time zone

**First setup** asks on the "About you" screen (`first-boot-handover.md` §6), with
the zone preselected from the country chosen earlier. The list comes from
`/usr/share/zoneinfo/zone1970.tab`; a country with several zones shows them first,
and a search field finds any city.

**Until a zone is set** the clock would show UTC. So while the zone is still
`Etc/UTC` (a development image, or a setup that couldn't set it), notice T-1 asks
for it at each sign-in. The signed-in user may change the time zone without typing
the password (a polkit rule in `flint-system`): it changes nothing but the display.

No automatic location lookup. GeoClue sends nearby Wi-Fi network IDs to an
online service, which goes against Flint's privacy defaults.

**Travel hint** (part of the `flint-health` agent, §4). It works without
asking anyone online, from the PC's own clock:

- It runs only when `timedatectl show -p NTPSynchronized --value` says `yes`.
- `rtc_offset = (contents of /sys/class/rtc/rtc0/since_epoch) − (date +%s)`.
  The file is world-readable and reports the RTC as if it were UTC. On a
  Windows PC this is the PC's UTC offset.
- The offset is ignored if it isn't within 2 minutes of a multiple of 15
  minutes, if it is 0 (a Mac or Linux PC keeping UTC, or a PC really on UTC),
  or if it is beyond ±14 h.
- If it differs from the current offset of Flint's zone **on two different
  days** on the same kind of PC (this filters out the hours after a daylight
  saving change, before Windows has adjusted its clock), it shows once:

notice T-2 (§4.3). *Change time zone* opens `systemsettings kcm_clock`. *Not on this PC* stores
the PC kind (see §4.5 for how a PC kind is identified without serial numbers)
and never asks again for it.

**Known rough edge:** the button opens Settings on the "Date & Time" page, not
directly on its time-zone tab.

**Tests:** CK-C1 to CK-C4 in §10.

---

## 2. Sleep and hibernation (M8)

### 2.1 Facts

- **Hibernation is impossible today and must stay so.** There is no disk swap.
  systemd skips zram when looking for a hibernation device (v257
  `src/shared/hibernate-util.c` line 303–304: *"is a zram device, ignoring"*).
  It is still switched off explicitly below so Plasma never offers it.
- **A host Linux hibernation can be damaged.** `systemd-hibernate-clear.service`
  runs whenever the firmware variable `HibernateLocation-8cf2644b-…` exists and
  runs `systemd-hibernate-resume --clear` (v257
  `units/systemd-hibernate-clear.service.in`). A Linux install on the host that
  hibernated would have its variable cleared from the **host's NVRAM**. That is
  a host write. Mask the unit and add `noresume` to the kernel command line
  (this also stops `systemd-hibernate-resume-generator`).
- **Sleep keeps the disk key in RAM.** During suspend-to-RAM the dm-crypt volume
  key stays in the host's memory, which stays powered. Debian's
  `cryptsetup-suspend` package can wipe it, but it is built for initramfs-tools
  (Flint uses dracut), and it would add a second password prompt on every wake.
  Rejected. The lock screen on wake protects the session. Memory attacks on a
  sleeping laptop are outside Flint's threat model (SPEC non-goals).
- **Files are written out before sleep.** The kernel runs `sync()` after
  freezing apps and before suspending devices (`/sys/power/sync_on_suspend`,
  default 1 unless `CONFIG_SUSPEND_SKIP_SYNC`; kernel
  `Documentation/ABI/testing/sysfs-power`). Everything saved before sleep is on
  the stick.
- **What wake does to a USB root.** If the USB controller lost power during
  sleep, the kernel's *USB-persist* resets the stick and keeps using it when the
  descriptors, including the serial number, match (kernel
  `Documentation/driver-api/usb/persist.rst`; `drivers/usb/core/hub.c`
  `descriptors_changed()` compares the serial string). Persist is on by default
  when the kernel has `CONFIG_USB_DEFAULT_PERSIST` (`drivers/usb/core/quirks.c`
  line 716–718). **Needs a test:** `cat /sys/bus/usb/devices/*/power/persist`
  shows `1` for the stick. If the stick did not come back, its block device is
  removed and `flint-unplugd` powers off (§8). Unsaved work is lost; files
  saved before sleep are normally kept (the kernel syncs first; a cheap stick
  can still lose them, so no guarantee is made).
- **Swapping sticks during sleep.** The persist document warns that a *different*
  stick of the same model in the same port may be taken for the original
  (*"manufacturers frequently omit serial numbers"*), with *"data corruption"*.
  Experiment W0.5 (`tools/exp/hardware/RESULTS.md`) tried it in a virtual PC:

  | What happened while the PC slept | After waking |
  |---|---|
  | Nothing | Same stick, no errors |
  | Pulled out and the same stick put back | Same stick, no errors |
  | Pulled out and left out | Power-off 3–4 s after waking. A file written before sleep survived; the check found no errors |
  | Pulled out, and `flint-unplugd` not running | btrfs goes read-only after 3–4 s; the stick stays clean |
  | Another stick with **its own serial number** in the same port | Seen as a new disk; power-off after 1 s; stick clean |
  | Another **Flint stick of the same model with the same (or no) serial number** | **The kernel takes it for the original and keeps writing.** That stick no longer started afterwards |

  The last case is the one that destroys a stick, and the likely victim is the
  owner's own spare, if both were bought together. So `flint-unplugd` checks after
  every wake that it is still looking at the same stick, and powers off if not (§8.2,
  trigger D). Two gaps stay: a write that was already waiting when the PC woke may
  reach the wrong stick before the check is done, and a swap goes unnoticed if both
  blocks the check reads were among those waiting writes. Help says "Don't swap sticks while
  the PC is asleep". Turning persist off for the root stick would instead turn every
  wake that cuts the USB power into a power-off.

  W0.5 stopped part-way (2026-12-11): the dead-stick case, the restart fallback for
  PCs that ignore the power-off, and its kernel part (the backports kernel, HW-T1)
  were **not tried**. Since 2026-12-12 `flint-unplugd`'s answer to the last table row
  (W1.7) and the dead-stick case pass in virtual PCs (checks 52 and 53).
- **Plasma 6.3 defaults are already right once hibernation is off** (verified in
  PowerDevil v6.3.6 `daemon/powerdevilsettingsdefaults.cpp`). Lid close →
  Sleep. Idle sleep after 15 min on AC, 10 on battery, 5 on low battery. Power
  button → logout dialog. Critical battery (5 %) → **Sleep** when hibernation is
  unavailable (`defaultBatteryCriticalAction`), which is the better choice here:
  data is synced at once, and plugging in the charger keeps the session. Sleep
  mode is suspend-to-RAM. Lid action is suppressed when an external monitor is
  connected. In a VM, PowerDevil turns off idle and lid sleep (KDE bug 473835),
  which keeps QEMU tests stable.
- **Changed 2026-12-12 (D8, trial 1): on mains power Flint never sleeps by
  itself**, until waking has been tried on real PCs. `flint-system` ships
  `/etc/xdg/powerdevilrc` with `[AC][SuspendAndShutdown] AutoSuspendAction=0`. The
  screen still goes dark, Sleep in the Start menu stays, and on battery nothing
  changes.
- Lock on wake: kscreenlocker's `LockOnResume` defaults to true. **Needs a
  test** (CK-S2).

### 2.2 Configuration

`/usr/lib/systemd/sleep.conf.d/flint.conf`:

```ini
# Flint: sleep (suspend to RAM) yes, hibernation never (SPEC "Sleep").
[Sleep]
AllowSuspend=yes
AllowHibernation=no
AllowSuspendThenHibernate=no
AllowHybridSleep=no
```

`noresume nohibernate` on the kernel command line and the mask on
`systemd-hibernate-clear.service` come from `flint-hostguard`.

### 2.3 Sleep during long jobs

Back up Flint holds off idle sleep while it copies, with the same effect as
`systemd-inhibit --what=idle --mode=block --who="Flint" --why="…"`. This
stops the PC from falling asleep **on its own**. A lid close still sleeps the
PC; logind's `LidSwitchIgnoreInhibited` defaults to `yes`. That is safe by
design: the job is frozen and continues on wake, or, if the stick lost power,
the PC powers off and the job restarts from its last safe point (C1 handover
state machine, H4 backup transaction order, H6 update repair). Blocking `sleep`
too would keep a closed laptop running hot in a bag, so it isn't blocked.
Wording shown in the job's window:

> Flint won't go to sleep on its own until this is finished.

---

## 3. What a pull loses, and flush settings (H2, D9)

### 3.1 The real mechanisms (verified)

1. **Page cache.** Data an app writes without `fsync` sits in RAM until it is
   older than `vm.dirty_expire_centisecs` (default 3000 = 30 s). The flusher
   wakes every `vm.dirty_writeback_centisecs` (default 500 = 5 s).
2. **btrfs commit.** `commit=10` sets *"the interval of periodic transaction
   commit"* (btrfs-progs 6.14 `ch-mount-options.rst`). Data written back by (1)
   becomes reachable when the next commit lands. `flushoncommit` is off by
   default: *"buffered writes may last more than one transaction commit"*.
   So today's worst case for a finished, non-fsynced save is about
   30 + 5 + 10 = **45 s**, not 10.
3. **Large dirty backlog.** The default `vm.dirty_ratio` of 20 % lets a 16 GB PC
   hold over 3 GB of unwritten data. On a 20 MB/s stick, a file copy "finishes"
   in Dolphin minutes before it is really on the stick.
4. **Most cheap sticks receive no cache flushes.** usb-storage (the older
   Bulk-Only protocol most cheap sticks use) sets `skip_ms_page_8` for every
   disk (kernel `drivers/usb/storage/scsiglue.c` line 189–192). sd then logs
   *"Assuming drive cache: write through"* and sends no SYNCHRONIZE CACHE
   (`drivers/scsi/sd.c` line 3181–3190). UAS sticks read the real setting. So on
   a BOT stick, btrfs's write ordering holds only if the stick itself writes in
   order. Forcing `queue/write_cache` to `write back` would make the kernel send
   flushes (`Documentation/ABI/stable/sysfs-block`), but a stick that rejects
   them causes flush errors, and btrfs then goes read-only. Not done by default.
   **Needs a test** (R-3) on the stick models the owner buys.
5. **Metadata is stored twice.** btrfs-progs ≥ 5.15 makes metadata `DUP` by
   default on every device, and LUKS makes the two copies differ on the flash,
   so a torn metadata page can be repaired from its twin. Data is single.
   **Needs a test:** `btrfs filesystem df /` shows `Metadata, DUP`.

### 3.2 Settings

Keep the mount options `noatime,compress=zstd:1,commit=10`. Do not add
`flushoncommit` (it stalls on slow sticks; tested as an alternative in CK-P1).

`/usr/lib/sysctl.d/60-flint-writeback.conf`:

```ini
vm.dirty_expire_centisecs = 1000
vm.dirty_writeback_centisecs = 500
vm.dirty_background_bytes = 16777216
vm.dirty_bytes = 67108864
```

The worst case for a finished save becomes about 10 + 5 + 10 = **25 s** before
the stick's own behaviour, and at most 64 MiB can be waiting in RAM: about 4 to
13 seconds' worth on a cheap stick that writes 5–15 MB/s. (A limit chosen for an
SSD, 256 MB, would take up to a minute there, and break the 30-second statement
below.) Copy progress in Dolphin then follows the real writes, which also helps
external drives. Total bytes written barely change: rewrites of the same file within
10 s are still merged, and apps that rewrite constantly (browser databases) already
use `fsync`.

**Who goes first** (2026-12-12): `/usr/lib/udev/rules.d/91-flint-stick-queue.rules` gives
the stick Flint runs from the `bfq` scheduler (the desktop's reads before background
work) and `rotational=0`. Other drives keep the kernel's choice. Both only order
requests that still wait in memory, so a pull loses no more. Not measured yet on a
real stick; the hardware report shows the scheduler in use. Check 63.

### 3.3 Honest statements (replace the spec's)

- Files saved more than about **30 seconds** before the stick is pulled are
  kept, on a stick that writes in order. A file being saved at that moment may
  come back as its previous version, or cut short. Work not yet saved in an open
  app is lost. Where Brave's profile is in memory (§6), up to about 5 minutes
  of its history, tabs and bookmarks are lost too.
- The filesystem usually survives a pull without repair. On a cheap stick that
  reorders writes, a pull can occasionally damage it beyond repair. **Keep a
  backup.**
- After a pull, Flint wipes the stick's key, ends all programs, clears memory and
  switches the PC off within seconds, with each step on the screen. It can't save
  anything, and it can't clear the graphics card's own memory (that fades once the
  power is off). (Decision G6, changed 2026-12-12.)

---

## 4. Stick health and space monitor (H2)

### 4.1 Signals actually available on USB flash

| Signal | Where | Reliability | Used |
|---|---|---|---|
| btrfs error counters: `write_errs read_errs flush_errs corruption_errs generation_errs` | `/sys/fs/btrfs/<fsid>/devinfo/1/error_stats` (world-readable, kernel `fs/btrfs/sysfs.c` line 1947–1973), persistent on disk | High for errors btrfs has seen; blind to unread areas | **Yes** |
| Scrub (reads and checks everything) | `btrfs scrub start -B` | High; finds silent corruption; repairs metadata from its DUP twin | **Yes**, monthly |
| Free space | `statvfs` (`df`) | Good; btrfs includes unallocated space | **Yes** |
| Backup age | Back up Flint's state file (H4) | Exact | **Yes** |
| SMART | `smartctl` | Almost no USB sticks implement it; smartmontools is to be removed (audit 3) | No |
| Kernel I/O errors and USB resets in the log | journal | Noisy: resets happen on healthy sticks and hubs | **Yes, rate-limited:** resets of the root stick's own USB device are counted (`usb <port>: reset` lines matched to the port `flint-unplugd` watches). More than 5 in 10 minutes, twice in a week, posts H-9. Treated as link trouble (port, hub, cable), not a failing stick |
| Write speed | timing | Varies with port, host and temperature | No |
| Fake capacity | read-back probe | Exact, but it's a one-time check | Belongs to grow and USB Creator (M6) |

`write_errs`/`flush_errs` can rise on a healthy stick from a pull or a failed
wake. `read_errs`/`corruption_errs` mean data really could not be read back
correctly.

### 4.2 Parts

   (Changed 2026-12-12 after trial 1: `flint-scrub.service` is `Type=exec`, so that
   shutting down really cancels a running check, and `Conflicts=sleep.target`, so that
   the PC can sleep. The 10 MB/s limit is given on every resume too. "On mains
   power" is `systemd-ac-power`'s answer: a wireless mouse's battery doesn't count.)
1. **`flint-scrub.timer`** (system, root) runs `stick-check` 20 minutes after each
   start and then hourly. Each run counts the stick's USB resets, sets the emergency
   space aside again if there is room, and starts the **monthly check** (a btrfs
   "scrub": it reads everything and compares it with its checksums) if all of these
   hold:
   - the last *completed* check is at least 30 days old, or data couldn't be read
     back since then (at most one such early check a day);
   - the PC is on mains power or has no battery;
   - no Flint long job is running.

   An interrupted check continues where it stopped. The speed is limited to
   **10 MB/s**, so a cheap stick stays usable meanwhile: 20 GB takes a little over
   half an hour. Shutting down stops it at once. The result goes to
   `/var/lib/flint/health/scrub.json`.
2. **`flint-health`** (per user, systemd user timer every 2 minutes, first run
   2 minutes after login). It reads the files above, the sysfs counters, `df /`,
   the backup state, RAM size and the USB speed (§7). It also runs the time-zone
   hint (§1.4). It uses `notify-send --print-id` from `libnotify-bin`.
   Only a returned notification ID counts as delivery. It keeps sends in
   progress and retry counts alongside the counter baseline and snoozes in
   `~/.local/state/flint/health.json`. Failed sends retry after 2, 5, 15 and
   30 minutes, then at the next sign-in. A waiting reminder keeps its place.
   **Remind me tomorrow** makes a dated reminder eligible again tomorrow
   if the problem still exists.
3. **Emergency space (decision 7):** `/.snapshots/flint-space-reserve`, 1 GiB,
   created with `fallocate` (no data written). It lives in the `@snapshots`
   subvolume because snapshots of `@` and `@home` don't include it, so
   deleting it really frees space. Update snapshots and their cleanup touch only
   their own names. Created by `flint-space-reserve.service` at boot when
   free space is over 4 GiB and the file is missing. It is deleted by
   `flint-health` through a polkit-allowed one-shot
   (`flint-space-reserve-release.service`) when free space drops below 512 MiB.
4. **Plasma's own low-space notifier** (threshold 200 MiB on `$HOME`, checked
   every minute; plasma-workspace v6.3.6 `freespacenotifier`) is switched off so
   the user gets one voice, not two. `/etc/xdg/freespacenotifierrc`:

   ```ini
   [General]
   enableNotification=false
   ```

### 4.3 Every notice Flint shows

This is **the** list: every notice `flint-health` can show, with the exact text and
buttons from its code (`packages/flint-system/root/usr/lib/flint/flint-health`).
Other documents use the IDs and point here. Change a text here and in the code
together.

**Rules**

- ⚠ = urgent: shown as soon as the cause is found, and again at every sign-in until
  it is gone. B-3 and B-5 also don't wait their turn, because they are about a stick
  that is plugged in now. U-23 reports the outcome of a requested Undo
  once at sign-in, even if the daily notice was already shown.
- Of all the others, **at most one a day**, no sooner than 2 minutes after a sign-in
  (until 2026-12-13: one per sign-in, so a PC that only sleeps saw one a week, and
  one that is restarted often saw them all at once; audit C7).
  If several are waiting, the first in this order wins: H-8, H-2, H-9, H-4, T-1,
  U-16, U-14, U-1, U-15, U-18, U-8, U-9, U-4, U-5, U-7, U-19, U-10, U-12,
  U-12b, B-1, B-6, B-4, H-7, H-6, T-2, S-1, S-2, L-1, B-2.
- Low-space notices open **Make room** if installed, otherwise **Open Files**.
- {Braces} are filled in.
- **If Back up Flint isn't installed**, *Back up now* becomes *Open Files* and the
  text says to copy important files to another drive instead.
- H-3 and H-4 are never held back: setup gives Flint the whole stick before the first
  desktop (`first-boot-handover.md` §4.5), so little free space is always real.
- Nothing is shown during first setup.

**The stick (H)**

| ID | When, and how often | Title and text | Buttons |
|---|---|---|---|
| H-1 ⚠ | Data couldn't be read back, or the monthly check found damage it couldn't repair | **Your Flint stick is failing** — Some data could not be read back correctly. Back up Flint to another stick now, then stop using this one. | Back up now |
| H-1b ⚠ | The same, once there is a backup newer than the first alert | **Your Flint stick is failing** — Your backup from {date} is safe. Start using your spare stick. | OK |
| H-2 | Write errors in two separate sessions, or the monthly check repaired something. Once a day until there is a newer backup | **Your Flint stick is showing signs of wear** — Back it up soon. | Back up now · Remind me tomorrow |
| H-3 ⚠ | Less than 1 GiB free, again when that has halved | **Your Flint stick is almost full ({free} left)** — Programs may stop working. Delete files you don't need, or move them to another drive. | Make room |
| H-4 | Less than 3 GiB free. Once a day at most | **Your Flint stick is getting full ({free} left)** — Delete files you don't need, or move them to another drive. | Make room · Remind me later |
| H-5 ⚠ | Less than 512 MiB was free, and the emergency space was given up | **Flint has used its emergency space so you can keep working** — Free up about {gb} GB, and Flint will set it aside again. *(What is missing to 4 GiB free, where it does.)* | Make room |
| H-6 | No backup yet after 3 days of use. Weekly; never on a spare | **You don't have a backup of Flint** — If this stick is lost or breaks, everything on it is gone. Back up to a second USB stick? *(Without Back up Flint: title **Keep a copy of your important files**.)* | Back up now · Remind me in a week |
| H-7 | Last backup 14 or more days old. Weekly | **Your last backup was {days} days ago** — Back up Flint to your spare stick? | Back up now · Remind me in a week |
| H-8 | The last session ended without a shutdown. The first 3 times only | **Flint wasn't shut down properly last time** — The stick was removed or the power went off. Anything unsaved, or saved in the last half minute or so, may be lost. Next time, choose Shut Down in the Start menu first. | OK |
| H-9 | The stick's USB connection reset more than 5 times in 10 minutes, on two days within a week. Weekly | **Your Flint stick keeps losing its connection** — Try a different USB port, ideally one on the computer itself rather than a hub or front panel. If it keeps happening, back up Flint. | Back up now |

**The clock and this PC (T, L, S)**

| ID | When, and how often | Title and text | Buttons |
|---|---|---|---|
| T-1 | No time zone set yet. Each sign-in, and daily | **Set your time zone** — Flint's clock isn't set to your time zone yet, so it may show the wrong time. Choose where you are, and the clock will be right from then on. | Choose time zone · Later |
| T-2 | The PC's own clock shows another zone on two different days (§1.4). Once per PC | **Different time zone?** — This computer's own clock shows {14:05}, but Flint shows {13:05}, the time in {city}. Is Flint set to the wrong time zone? | Change time zone · Not on this PC |
| L-1 | Less than 3.5 GiB of memory. Once per PC | **This PC has little memory ({4} GB)** — Flint works, but keep to a few apps and browser tabs at a time. If memory runs out, Flint closes the app using the most so the rest keeps working. | OK |
| S-1 | A USB 3 stick in a USB 2 port of a PC that has faster ones (the stick says itself that it can do USB 3: its BOS descriptor). Once per PC | **Flint is in a slow USB port** — Next time, plug the stick into a blue port or one marked "SS" and Flint will be much faster. | OK |
| S-2 | The PC has only USB 2 ports. Once per PC | **This PC only has slow USB ports** — Flint will be slower here than usual. | OK |

**Backups (B)** (`backup.md` §9.6 says when Back up Flint writes the state behind
them)

| ID | When, and how often | Title and text | Buttons |
|---|---|---|---|
| B-1 | The last backup stopped half-way | **Your last backup didn't finish** — Your spare stick still has the backup from {date}. Try again with Back up Flint. | Back up now |
| B-2 | The spare has never been started from | **Your spare stick hasn't been tried yet** — Start your PC from it once, so you know it works when you need it. Shut down, unplug this stick, plug in the spare and switch on. If Windows starts instead, see Help. | OK · Remind me next month |
| B-3 | Running from the spare | **You're using your spare stick** — It has a copy of your Flint from {date}. If your main stick is lost or broken, keep using this one, and back it up to a new stick when you can. | OK · Open Back up Flint |
| B-4 | The password was changed after the last backup | **Your spare stick still opens with your old password** — Plug in {name} and back up to give it your new one. | Open Back up Flint · Remind me in a week |
| B-4 | Key made, replaced or removed | **Your spare stick's recovery key is out of date** — Plug in {name} and back up to update it. Until then, that stick still has the recovery key from its last backup, if any, so keep your previous paper key. | Open Back up Flint · Remind me in a week |
| B-4 | Both changed | **Your spare stick's password and recovery key are out of date** for one stick, or **Your spare sticks are out of date** with each stick named separately. Keep the old paper key until both are updated. | Open Back up Flint · Remind me in a week |
| B-5 | The spare is plugged in and its backup is over 12 hours old | **Your spare stick is plugged in** — It has your files from {date}. Do you need back something you deleted or changed since then? Open its files first. A new backup replaces them. | Open its files · Update my backup · Not now |
| B-6 | The spare gave wrong data back when checked | **Your spare stick has errors** — {name} made mistakes the last time Flint checked it. It may be worn out. Please back up to a different stick. | Open Back up Flint · Remind me in a week |

**Updates and starting (U)** (`updates-and-recovery.md` §10.2 says which program posts
each; U-9a is a question, not a notice, and is there)

| ID | When | Title and text | Buttons |
|---|---|---|---|
| U-1 | An interrupted update was finished | **Flint finished installing an update that was interrupted** — Everything is up to date. | OK |
| U-2 ⚠ | It couldn't be finished without the internet | **Flint couldn't finish an interrupted update yet** — It will try again when you're connected to the internet. Your files are safe. | OK |
| U-3 ⚠ | It couldn't be finished at all | **Flint couldn't finish an update** — Some programs may not work properly. You can undo the last update: Flint will restart and go back to how it was on {date}. Your files are kept. *(Without an undo copy:* … Some programs may not work properly. Copy your important files to another drive, then get help or a new Flint stick.*)* | Undo the last update · Later *(without: Open Files)* |
| U-4 | Put off: battery under 30 % | **Updates weren't installed because the battery was low** — Plug in the charger, then restart Flint to install them. | OK |
| U-5 | Put off: no room | **Updates weren't installed because your Flint stick is too full** — Free up {n} GB, then restart Flint to install them. | Open Files |
| U-6 ⚠ | Put off: no room in `/boot` | **Updates weren't installed because Flint's start-up area is full** — This is a fault in Flint, not something you did. Flint keeps working, but it can't install updates until Flint itself is fixed. | OK |
| U-7 | Put off: `own-disk` wasn't sure | **Updates weren't installed because Flint couldn't be sure which stick it was running from** — Unplug other USB sticks and drives, then restart Flint to install them. | OK |
| U-8 | Installed without an undo copy | **Updates were installed** — There wasn't room to keep an undo copy this time. | OK |
| U-9 | After an Undo | **Flint is back to how it was on {date}** — Your files, passwords and Wi-Fi networks were kept. Apps installed since then are gone. The App Store will offer the newer updates again. If they caused the problem, wait a few days before installing them. | OK |
| U-10 | Downloaded updates waiting 7 days or more | **Updates have been waiting for {n} days** — To install them, choose Restart in the Start menu, then "Install Updates and Restart". A large update can take 5 to 20 minutes. | OK · Remind me tomorrow |
| U-11 ⚠ | An app maker's signing key has expired, or will within 30 days | Before: **{App} will stop getting updates on {date}** — The maker's signature that keeps its updates safe expires then. … After: **{App} can't get updates any more** — The maker's signature that keeps its updates safe has expired. … Both go on: {App} still works, but without security fixes. Install Flint's updates in the App Store. If this message comes back, you need a newer Flint stick. | OK |
| U-12 | A source failed on 3 days and hasn't worked for 30 | **{App} hasn't received updates for {n} days** — Flint is checking. If this message stays for another two weeks, you may need a newer Flint stick. | OK |
| U-12b | The maker has published nothing for 120 days, or declared the app finished | **{App} hasn't received updates from its maker for 4 months** *(or* **{App} is no longer kept up to date by its maker***)* — It still works, but security problems in it may not get fixed. Consider another app for anything important. | OK |
| U-13 ⚠ | 90 days before Debian's support ends | **This version of Flint stops getting security updates on {date}** — Get a newer Flint stick before then. | OK |
| U-14 | A new kernel has waited 7 days for a full start | **Restart Flint to finish a security update** — The update takes effect when Flint starts again. | Restart now · Later |
| U-15 | Started with the previous kernel because the newest failed | **Flint is using its previous version on this computer** — The newest version didn't start properly here. Everything works as before. Flint will try the newest one again after the next update. | OK |
| U-16 | Space is short, but the undo copy must wait for a full start | **Restart Flint to finish the update** — Your Flint stick is getting full. After a restart, Flint can delete what it kept in case the update went wrong. | Restart now · Later |
| U-17 ⚠ | A start-up file isn't what Flint wrote | **Something outside Flint changed how this stick starts** — If you didn't expect this, stop using this stick on computers you don't know. Start from your spare stick and repair this one with Back up Flint. *(Without Back up Flint: Copy your important files to another drive, then get a new Flint stick.)* | OK |
| U-18 | The shim on the stick lost Microsoft's 2011 signature. Once ever | **Flint has updated how it starts** — Some older PCs that haven't had Windows Update or a BIOS update for a while may now refuse to start Flint. If that happens, see "When a computer won't start Flint" in Help. | Open Help · OK |
| U-19 | Part of an update wasn't installed, nothing is broken | **Updates couldn't be installed this time** — Nothing is broken, and Flint works as before. They will be tried again the next time you choose "Install Updates and Restart". | OK |
| U-22 | Start-up screen update held back | **Flint is keeping its current start-up screen** — A newer one is available, but it still briefly shows a screen of numbers at start-up. You don't need to do anything. | OK |
| U-23 | Undo failed at logout or startup | **Flint couldn't undo the update** — Flint couldn't start with the copy you chose. Try Undo again from the Start menu and check the date before restarting. *(When known, “the copy from {date}” identifies it.)* | OK |
| U-20 *(not posted since 2026-12-12: `graphics-notice` says it at once, with a way back; `updates-and-recovery.md` §7.3)* | This PC got basic graphics; right away, once for each time it happens | **This PC is using basic graphics** — Its normal graphics didn't work with Flint. *(After starts that ended early:* Flint's last starts on this PC ended early, so it switched to them to be safe.*)* Everything works, but it may be slower, and you may not be able to change the picture's size or use a second screen. | OK · Try normal graphics next time |

**Shown directly by other parts, not by `flint-health`:**

| From | When | Title and text |
|---|---|---|
| `flint-hostguard` | A Windows disk is opened that Windows didn't fully shut down | **This Windows disk is read-only** — This Windows disk is read-only here, because Windows wasn't fully shut down. You can open and copy files from it. To change files on it, start Windows, hold Shift while you click Shut down, then plug the disk in again. |
| `flint-hostguard` | A Windows drive is opened that was unplugged without *Eject* | **This Windows drive is read-only** — This drive is read-only here, because Windows hasn't finished with it. You can open and copy files from it. To change files on it, plug it into the Windows computer, right-click the drive in File Explorer and choose Eject, then plug it in here again. |
| `flint-hostguard` | A Windows drive is opened that Flint couldn't check | **This Windows drive is read-only** — Flint couldn't check whether Windows has finished with this drive, so it's read-only here to be safe. You can open and copy files from it. To let Flint check it again, eject the drive, unplug it and plug it in again. |
| `flint-firstboot` (`stick-grow`) | A stick with a bad place during setup has come right | **All space is available** — Flint can now use the whole stick. |
| the same | After three starts a place still can't be read or written; once | **Part of your stick can't be used** — Flint couldn't read or write part of this stick, so it uses only the first {size} GB. Your files are safe there. If this stick is old or was cheap, consider moving to a new one from a known brand. |
| the same | What was written doesn't come back | **This stick holds less than it says** — Part of it doesn't keep what is written there, so Flint won't use more of it. Your files are safe in the part that works. Consider moving to a stick from a known brand. |
| `password-notice` (`flint-unlock`, once per sign-in; app name "Password") | The password change was finished at start-up | **Your new password is set** — Your backup sticks still open with your old password until you next back up to them. *(If the old start-up keyboard was kept:* Your startup keyboard is still {keyboard}: that's the one you typed it on. …*)* |
| the same | A change was started but the restart hasn't happened | **Restart Flint to finish changing your password** — The lock screen already wants your new password. The start-up screen takes both until you restart. |
| the same | The lock screen's password was another one than the start-up password, and was put back (`passwd` in a terminal) | **Your lock screen password was put back** — It had been changed outside the Password app, so it was different from the password you start Flint with. Now both are the one you start with. To change your password, open Password. |
| the same | The change was undone at start-up | **Your password change didn't finish** — Nothing changed. Your password is still your old one. |
| the same | A recovery key was made but never confirmed | **Your recovery key isn't finished** — You made a recovery key, but didn't confirm that you wrote it down. Open Password to make a new one. |
| the same | The stick's keyslots don't match Flint's record (urgent, stays) | **Flint needs attention** — Flint found something unexpected about how your stick is locked. Your files are fine. Back up Flint now, and don't change your password until this message goes away. |
| the same | Started with the recovery key, or with the old password during a change | Opens the Password app with its own question (`password-and-unlock.md` §9.5, §10.4) |
| `dev-notice` (`flint-desktop`) | Each sign-in on a development image | **Development build** (never on a release image) |
| `hw-report` (`flint-system`) | A hardware report is asked for, and saved | **Saving a hardware report…** — Flint is looking at this PC and at how fast your stick is. This can take a minute or two. Then **Hardware report saved** — It is in Documents, named "{file}". Nothing was sent anywhere. |
| Back up Flint (`flint-backup`) | A job ended while its window was hidden | The same headline and text as the window's result page (`backup.md` §9.5) |

The Windows-disk notices must appear the moment the disk is opened, and the others
belong to the moment their program acts, so they don't go through `flint-health`'s
one-a-day queue.

The baseline for the error counters is taken at first login, and after each H-1/H-2
it is updated so that the same errors don't alert twice. A counter reading of
`invalid` is ignored.

**A warning belongs to one stick** (audit G3, 2026-12-13). `health.json` is in Home,
so a backup carries it to the spare. It names the file system it is about; on
another stick `flint-health` forgets what was said about the old one (H-1 to H-5,
H-9). On the same stick, H-1 ends when a complete check that started after the last
error finds nothing. New read errors make that check due within a day.

### 4.4 Rescue when the root won't mount

Audit 4 H2 suggests a fallback mount with `rescue=usebackuproot,ro`, which
btrfs supports read-only only (`ch-mount-options.rst`, `rescue`). A read-only
desktop needs its own design (Plasma needs a writable home). It isn't designed
here. The supported recovery is: boot the spare stick. Proposed for M6.

### 4.5 "Kind of PC" without serial numbers

Notices that should appear once per PC (time-zone hint, low RAM, slow port) key
on `sha256(salt + sys_vendor + product_name + board_name + RAM size)`. The DMI
fields are world-readable under `/sys/class/dmi/id/`, and the per-user random
salt is in `health.json`. No serial numbers or UUIDs are read, and the list
proves nothing about which exact PCs were used.

---

## 5. LUKS header copy (L3)

Decided as below (decisions C9); the owning specification is `backup.md` §14.1.

**Facts.** A LUKS2 header keeps two copies of its binary header and JSON
metadata. The keyslot area, which holds the encrypted volume key, exists once
(cryptsetup LUKS2 on-disk format). On worn flash, losing that area means the
stick never unlocks again. A header copy holds every keyslot that existed when
it was made. Anyone with the copy and a password that was valid then can unlock
the stick, even after the password has changed (`cryptsetup(8)`
`luksHeaderBackup` warning). An unencrypted copy is only as safe as the oldest
password it holds.

**Design (decision 6).**

- Every Back up Flint run, after it has re-set the spare's password slot (H4),
  runs `cryptsetup luksHeaderBackup <main partition 4> --header-backup-file -`
  and writes the result to the spare's **encrypted** root as
  `/var/lib/flint/sticks/<main-luks-uuid>.luksheader` (mode 0600), together
  with `<main-luks-uuid>.geometry` (partition 4 start, size, disk size, model).
  It writes to a temp file, `fsync`s it, then renames it over the old one.
  The spare's own header is copied to the main stick the same way, so either
  stick can repair the other.
- **Repair:** when Back up Flint (running on either stick) sees a plugged-in
  stick whose partition 4 matches a stored geometry but fails
  `cryptsetup isLuks`, or fails `luksDump`, it offers:

  > **This Flint stick can't be unlocked because its lock data is damaged.**
  > Flint has a copy from your backup on <date>. Repairing uses the password that
  > was valid on that date.
  > [Repair stick] [Cancel]

  It runs `cryptsetup luksHeaderRestore <partition> --header-backup-file <copy>`
  only after checking the target is not the running stick and that the geometry
  matches. Built in M5.
- No plaintext copy in `/boot` (the decision 6 alternative): it would protect
  against the same failures only if Flint also had a repair path that runs
  without the spare, and it would keep old passwords' slots readable on the
  stick.

---

## 6. Fewer writes to the stick (L5, L9)

| Measure | Setting | Effect | Cost to the user |
|---|---|---|---|
| Browser cache in RAM | `flint-apps`' Brave policy: `"DiskCacheDir": "/tmp/brave-cache-${user_name}"`, `"DiskCacheSize": 268435456` | The largest single writer moves to RAM (`/tmp` is a tmpfs by default in Debian 13, up to 50 % of RAM, release notes §5.1.6) | Pages re-download after a restart |
| Journal capped | `flint-privacy`'s journal settings, below | ≤ 50 MB, 2 weeks of network history at most | None |
| File search: names only | `/etc/xdg/baloofilerc`: `[General]` `only basic indexing=true` (key verified in KF 6.13 `src/lib/baloosettings.kcfg`) | No full-text index (hundreds of MB, rewritten often) | Start/Dolphin search finds files by name, not by words inside them |
| zram tuned | `zram-generator.conf.d/50-flint.conf`, below | Memory pressure never touches the stick | None |
| Keep the file cache | `vm.swappiness = 180`, `vm.page-cluster = 0` | With zram, swapping idle app memory is cheaper than re-reading programs from a slow stick | None |
| Downloaded packages deleted | `/etc/apt/apt.conf.d/20-flint-no-keep`: `APT::Keep-Downloaded-Packages "false";` | Saves space (hundreds of MB per update round) | None |
| Clock stamp | `SaveIntervalSec=3600` (§1.3) | One idle write a minute removed | None |
| Thumbnails | unchanged (`~/.cache/thumbnails`) | Small | Kept for usability |
| Browser profile (bookmarks, history, logins, open tabs) | **In RAM since 2026-12-12** on PCs with 5 GiB or more: `flint-apps`' `flint-brave-profile@UID.service` lays a copy in memory over the folder while the person is signed in. Saved every 5 minutes while Brave runs, when it closes, at sign-out and shutdown; only changed files, and of big ones only the changed pieces | Brave no longer waits for the stick's small writes, the largest remaining cause of stutter and wear | A pulled stick loses up to about 5 minutes of history, tabs and bookmarks. On smaller PCs, or with a very big profile, it stays on the stick as before. Not measured yet (CK-W1, W5.2) |
| Core dumps | `Storage=none` (audit 3 L2, other design) | Avoids large crash files | None |

The journal settings (in `flint-privacy`):

```ini
# Flint: small journal, two weeks of history (SPEC "Privacy defaults").
[Journal]
Storage=persistent
SystemMaxUse=50M
SystemMaxFileSize=8M
SystemKeepFree=1G
MaxRetentionSec=2week
MaxFileSec=1week
```

(Debian's `journal-nocow.conf` tmpfiles rule already sets `+C` on
`/var/log/journal`. **Needs a test:** `lsattr -d /var/log/journal` shows `C`.)

`/usr/lib/systemd/zram-generator.conf.d/50-flint.conf` (replaces the package default of *"50% of
available RAM or 4GiB, whichever is less"*, verified in
`systemd-zram-generator` 1.2.1-2 `/usr/lib/systemd/zram-generator.conf`):

```ini
# Flint: compressed swap in RAM as large as RAM (max 8 GiB), never on the stick.
[zram0]
zram-size = min(ram, 8192)
compression-algorithm = zstd
swap-priority = 100
```

`/usr/lib/sysctl.d/60-flint-memory.conf`:

```ini
vm.swappiness = 180
vm.page-cluster = 0
```

**`commit=10` stays.** Each commit rewrites the superblock and tree roots (twice,
DUP), so a shorter interval writes more when idle. **Measured, not guessed:**
CK-W1 compares `commit=10` and `commit=30`. If idle writes exceed 50 MB per hour
with `commit=10`, switch to `commit=15` and change the 30-second claim to 40.

---

## 7. Slow and old PCs (L6)

**4 GB of RAM.** zram as above. Add **`systemd-oomd`**. Debian's package ships
the upstream defaults: `/usr/lib/systemd/oomd.conf.d/10-oomd-defaults.conf`,
`-.slice.d/10-oomd-root-slice-defaults.conf` and
`user@.service.d/10-oomd-user-service-defaults.conf` (verified: package file
list, 257.13-1~deb13u1). Plasma 6 starts each app in its own `app-*.scope`, so
oomd closes the app under memory pressure (usually Brave) instead of letting
the PC freeze while it re-reads programs from the stick. **Needs a test**
(CK-M1): the killed cgroup is the browser, never `plasmashell` or `kwin`.

Notice L-1 (§4.3) appears once per kind of PC when `MemTotal` < 3.5 GiB (a "4 GB" PC
reports about 3.7).

**Slow USB port.** `flint-health` reads the stick's USB device (the ancestor of
the root disk, as found by `flint-unplugd`, §8.1): `speed` (480 means USB 2)
and `version` (≥ 3.00 means a USB 3 stick). The host has a USB 3 port if any
`/sys/bus/usb/devices/usb*/speed` is ≥ 5000. Once per kind of PC:

- USB 3 stick in a USB 2 port, and the PC has USB 3 ports: S-1.
- The PC has only USB 2 ports: S-2.

**Hardware report.** "Save a hardware report" (`hw-report`, in the Start menu and in
Help) writes a text file about the PC and what Flint uses on it, without serial
numbers or network names, for whoever helps the user. Nothing is sent.

Since 2026-12-12 (trial 1) it says "Saving a hardware report…" at once, and it has what
only the system may read: the kernel's messages, Flint's own jobs, the stick's I/O
scheduler, and a small speed test of the stick (about 100 MB read and 34 MB written, at
most 8 s a part). `flint-hw-report.service` collects that. At the end the Start menu's
entry asks whether to **also save a copy that can be read from Windows**, and says
that this copy is not encrypted. On a yes, and with the Flint password,
`flint-hw-report-copy.service` writes "Flint hardware report.txt" to the stick's
start-up partition (partition 2, FAT32).

What names the PC, the person, their networks, devices or files is taken out by
`hw_report_clean.py`, already in the system's part, before the person's programs can
read the kernel's messages. Made-up lines for it: `tools/test/hw-report-clean.py`. It
can't know everything: a file name with spaces and no quotes around it, or the name of a
Wi-Fi network this stick never joined, can stay in a program's warning.

Windows gives such a partition no drive letter by itself. To read it there, in a
PowerShell window opened as administrator (N is the stick's number in `Get-Disk`):

```powershell
mkdir C:\flint-efi
Add-PartitionAccessPath -DiskNumber N -PartitionNumber 2 -AccessPath C:\flint-efi
copy "C:\flint-efi\Flint hardware report.txt" $HOME\Desktop
Remove-PartitionAccessPath -DiskNumber N -PartitionNumber 2 -AccessPath C:\flint-efi
```

**Slow boot before the splash** (136 MB initramfs over BIOS on old PCs) is
fixed by slimming the initramfs (H6/T9). Nothing can be shown to the user
before Plymouth starts.

---

## 8. Pull-to-shutdown: `flint-unplugd` (M3, D9)

### 8.1 Finding the root stick (once, at start)

1. Read `rd.luks.uuid=<U>` from `/proc/cmdline`. If it's missing, log and
   **exit 0** (inactive, never guess).
2. Find the dm device whose `/sys/block/dm-*/dm/uuid` starts with
   `CRYPT-LUKS2-<U without dashes>-`. Check that this `dm-N` is listed under
   some `/sys/fs/btrfs/*/devices/` (so the root btrfs really sits on it).
3. `/sys/block/dm-N/slaves/` → the partition (for example `sda4`) →
   its parent disk (`/sys/class/block/sda4/..` → `sda`).
4. `root_devpath` = `realpath(/sys/block/sda)` without the leading `/sys`, for
   example `/devices/pci0000:00/0000:00:14.0/usb2/2-1/2-1:1.0/host6/target6:0:0/6:0:0:0/block/sda`.
   If the path doesn't pass through a `usb` device, exit 0 (virtio or NVMe root
   in a dev VM).
5. Open and keep open: `/dev/kmsg` (for its last message) and
   `/sys/block/sda/device/state`.

Then `mlockall(MCL_CURRENT|MCL_FUTURE)`, prefault a 64 KiB stack buffer, and
open a `NETLINK_KOBJECT_UEVENT` socket bound to group 1 (kernel uevents;
non-root may receive, so no `CAP_NET_ADMIN` is needed) with a 4 MiB receive
buffer. Build static (`-static -O2`) so a later library update can't page
anything in from the stick. No allocation after start.

### 8.2 The rule

It waits for the kernel's messages and looks by itself every 2 seconds. Four things
make it power the PC off:

| Trigger | What happened | How it knows |
|---|---|---|
| **A** | The stick was pulled out | The kernel says that exact disk was removed, **and** it is really gone from `/sys` |
| **B** | It was pulled while the PC slept, or a message was missed | After each wake, or after lost messages, the disk is gone from `/sys` |
| **C** | It is plugged in but dead | The kernel has marked the disk `offline` for 10 seconds in a row. It does that only after its own error recovery gave up |
| **D** | After waking, a **different** stick is in its place, or the same stick was used in another PC meanwhile | It reads 4 KiB, btrfs's main record (the superblock), through the encryption and compares the filesystem's ID and its change counter with the ones from before. Another stick gives nonsense or another ID; a counter that jumped or went back means the stick was changed elsewhere. Three bad readings in a row are needed, and a stick that can't be read yet gets up to a minute. **The record's spare copy, 64 MiB further in, must fit too** (since 2026-12-12): if the PC fell asleep in the middle of a batch of writes, the kernel finishes it on waking, before this check, and so puts the right record onto the wrong stick |

It notices waking up through a timer the kernel cancels when the clock jumps, or
when its own 2-second wait took more than 3 seconds. Setting the clock causes one
harmless extra look.

Everything else is ignored: `add`/`change`/`bind`/`unbind` events, partition
events (`DEVTYPE=partition`, as during the grow step's `partx`/BLKPG calls),
dm events and every other disk, including the backup target and a second Flint
stick.

**Action** (changed 2026-12-12, decision G6; not yet run as a whole): write one line to
the kernel log, then, each step in a thread of its own with a time limit:

1. wipe the stick's key (suspend the encrypted volume without flushing, the dm-crypt
   message `key wipe`) and replace the volume by one of type `error`, so that nothing
   can wait for the stick or write to a wrong one;
2. start the PC's watchdog, freeze systemd, kill every other process;
3. take over the screen as a text console and show each step;
4. delete files kept in memory, `sync()` for other drives (the stick now answers
   with errors, so this can't block on it; left out in case D), wipe other drives'
   keys, switch zram off, drop the kernel's file caches;
5. leave the text up for 3 seconds, power off.

No D-Bus, no other program, nothing read from the stick. With `init_on_free=1` the
kernel zeroes all memory as it is given back. If the PC ignores the power-off for
about 10 seconds (some do), or hangs in it for 15, it is restarted instead, through the
kernel's emergency key (`/proc/sysrq-trigger`); if the whole kernel hangs, the PC's
watchdog resets it after 30 seconds. What can't be cleared: the package's README.

**Limits.** An SD card pulled out of a card reader looks like an empty reader, not a
removed disk, so trigger A doesn't fire; trigger D does after a sleep. After a wake, a
write that was already waiting can reach the wrong stick before trigger D is done, and
if the record and its spare copy were both among the waiting writes, the swap isn't
noticed. (With both copies read, 8 of 8 swaps were caught; check 52.)
In the experiment D powered the virtual PC off 0.7 s (another stick) and 1.4 s (used
elsewhere) after waking.

Note on audit 4's test T7: unbinding `usb-storage` from the stick's interface
**does** remove the root disk for good, so powering off there is correct, not a
false trigger. `usbreset` on the stick must not trigger it.

### 8.3 Behaviour by situation

| Situation | What the daemon does |
|---|---|
| Normal use, stick pulled | Trigger A; memory cleared, text on the screen, power-off in about 5 s (aim) |
| Second stick or backup target pulled | Nothing (different devpath) |
| Asleep (suspend) | Frozen with everything else |
| Wake, stick kept by USB-persist | B and D find the same stick; nothing |
| Wake, another stick of the same model and serial number in its place, or the stick was used in another PC | Trigger D; power-off |
| Wake, stick gone or re-enumerated | Trigger A (queued event) or B; power-off |
| First-boot re-encryption running | Same rule. Re-encryption is resilient and resumes next boot (C1). The wizard says "Keep the stick plugged in." |
| Back up Flint, main stick pulled | Power-off; the spare keeps its last complete backup (H4 order) |
| Back up Flint, target pulled | Nothing; Back up Flint says: **"The backup stick was removed. Your spare still has the backup from <date>."** |
| Updates running, stick pulled | Power-off; H6 repair at next boot |
| Shutting down | It is stopped when a clean shutdown or restart begins. A pull after that isn't handled |
| Daemon crashes | `Restart=on-failure` (stick present, so restart works) |

### 8.4 Unit and the "not shut down properly" marker

`flint-unplugd.service` starts as soon as the disks are mounted, runs until a clean
shutdown begins, and restarts if it crashes. To clear memory it needs
nearly all of root's rights and the system's own view of the disks (its unit says which
and why). `flint-unplugd --check`
says whether it would watch this PC's stick (exit 0), has nothing to watch (3: the
root isn't on USB) or couldn't find out (4).

The marker: `flint-session-marker.service` (`Type=oneshot`,
`RemainAfterExit=yes`, `After=local-fs.target`). Its `ExecStart` checks whether
`/var/lib/flint/session-running` already exists. If so, it writes
`/var/lib/flint/last-unclean` with the time and increments a counter. Then it
creates `session-running`. Its `ExecStop` (run at clean shutdown, before `/var`
is unmounted) deletes `session-running`. `flint-health` shows H-8 when
`last-unclean` is newer than its last notice and the count of H-8 notices
shown is below 3.

---

## 9. Where it lives

- **`packages/flint-system`**: programs in `/usr/lib/flint` (`flint-health`,
  `stick-check`, `space-reserve`, `session-marker`, `hw-report`, `no-idle-sleep`),
  settings in `/usr/lib` (so `/etc` stays free for the user's changes), the search and
  low-space settings in `/etc/xdg`, and two apt settings: downloads are deleted after
  installing, and an update never stops to ask about a changed settings file. A list
  of stick models whose space-freeing command (TRIM) misbehaves switches it off for
  those only.
- **`packages/flint-unplugd`**: one C file, built statically on the build host with
  `gcc` and `libc6-dev`.
- **`config/packages/10-base.list`**: `systemd-timesyncd`, `systemd-oomd`,
  `libnotify-bin`. `smartmontools` and `chrony` are absent.
- **`/etc/adjtime`** comes from `hooks/10-system.sh`.
- Back up Flint writes `/var/lib/flint/backup/last-success` and the header copies.
- Checks: `tools/test/checks/60–69`, `51–54` (quiet, sleep, a dead stick, not on USB),
  `93` and `99`. All have passed in virtual PCs.

---

## 10. Test plan

### QEMU (`tools/run-vm.sh`, stick attached as `usb-storage`)

- **CK-C1, RTC never written.** Start QEMU with `TZ=America/New_York` and
  `-rtc base=localtime,clock=host`. Set Flint's zone to `America/New_York`.
  Record `d0 = $(cat /sys/class/rtc/rtc0/since_epoch) - $(date +%s)` (expect
  −18000 ±2). With network, wait until `NTPSynchronized=yes`, then 15 more
  minutes. Run `timedatectl set-timezone Europe/Paris`, then
  `timedatectl set-ntp false; timedatectl set-time "2026-12-10 12:00:00";
  timedatectl set-ntp true`. After each step `d` must equal `d0` ±2. Reboot the
  VM with `system_reset` (QEMU keeps the RTC): `d` still equals `d0`. Control
  run without `flint-no-rtc.conf`: `d` changes after `set-timezone`. Control run
  with `UTC` in `/etc/adjtime`: `d` becomes 0 within 11 minutes of sync.
- **CK-C2, time service.** `systemctl is-enabled systemd-timesyncd` is
  `enabled`; `timedatectl show -p NTPSynchronized --value` is `yes` within 60 s
  of network; `timedatectl` shows `RTC in local TZ: yes`.
- **CK-C3, dead clock battery.** `-rtc base=2001-01-01T00:00:00`: before network
  the clock is no older than the mtime of `/var/lib/systemd/timesync/clock`;
  after network it is correct and Brave loads an HTTPS page.
- **CK-C4, travel hint.** `TZ=Europe/Paris` with `-rtc base=localtime`, Flint
  zone New York: after sync, no hint on day 1. Edit `health.json` to fake a
  first sighting a day earlier and rerun `flint-health`: the hint appears once;
  *Not on this PC* stops it. With `-rtc base=utc`, the hint never appears.
- **CK-S1, no hibernation.** `busctl get-property org.freedesktop.login1
  /org/freedesktop/login1 org.freedesktop.login1.Manager CanHibernate` returns
  `"na"`. Plasma's power menu shows no Hibernate. `/proc/cmdline` has
  `noresume`. `systemctl is-enabled systemd-hibernate-clear` is `masked`.
- **CK-S2, sleep and wake.** q35 with `-global ICH9-LPC.disable_s3=0`:
  `systemctl suspend`, then QMP `system_wakeup`. The screen is locked, no
  power-off happens, the journal shows no flint-unplugd line.
- **CK-S3, pulled while asleep.** Suspend, QMP `device_del` the stick,
  `system_wakeup`: the VM powers off within 30 s of waking (W0.5 measured 2.9–3.7 s,
  before clearing memory was added).
- **CK-S4, swapped while asleep.** The same, but put a second Flint stick with the
  same model and serial number in its place, and once the same stick changed in
  another VM meanwhile: power-off within 5 s both times.
- **CK-P1, loss window.** In the guest, write a line with a counter and
  `date +%s.%N` every 0.5 s to `~/a.txt` (no fsync), and the same to `~/b.txt`
  with `sync -d` after each line. Note the host time of QMP `device_del`. Boot
  again: `age = pull time − last surviving timestamp`. Twenty runs each with
  (1) Debian defaults, (2) the §3.2 sysctls, (3) §3.2 plus `flushoncommit`.
  Expect for `a.txt` about 45 s, ≤ 25 s and ≤ 12 s at worst; for `b.txt`
  ≤ 1 s. After every boot, `btrfs scrub start -B /` reports no errors and
  `error_stats` is unchanged. (QEMU writes everything it receives, so this
  measures Linux's window, not a stick's cache.)
- **CK-P2, dirty cap.** Copy a 2 GB file to `~` in Dolphin while
  `watch grep -E 'Dirty|Writeback:' /proc/meminfo`: Dirty stays ≤ about 70 MB,
  and the progress bar ends within seconds of the real write finishing.
- **CK-U1, unplugd stays quiet:** `partx -u /dev/sda`; `partprobe`;
  `udevadm trigger --action=change /dev/sda`; `usbreset` on the stick;
  hot-plug and remove a second `usb-storage` disk; CK-S2. No power-off.
- **CK-U2, unplugd fires:** QMP `device_del` of the stick (text on the screen, power-off within 30 s, planted marks
  and the stick's key gone from the VM's memory);
  `echo -n <intf> > /sys/bus/usb/drivers/usb-storage/unbind` (power-off);
  `echo offline > /sys/block/sda/device/state` (power-off after about 10 s).
  Each time the serial console shows the kmsg line.
- **CK-U3, inactive on virtio:** boot with the image on `virtio-blk`: the journal
  shows the daemon exited 0 with "root is not on USB".
- **CK-H1, error alerts.** Attach the image through QEMU `blkdebug` with a rule
  injecting `EIO` on `read_aio` for a sector range holding a test file (find
  the range with `filefrag -v` on the file plus the LUKS data offset from
  `cryptsetup luksDump`; drop caches first). Read the file: `read_errs` rises,
  H-1 appears within 2 minutes and returns after re-login. A second run with a
  `write_aio`/`flush` rule raises H-2 only after the second session.
- **CK-H2, scrub scheduling.** Set the fake last-ok time 31 days back. On AC
  (QEMU has no battery) the timer starts a scrub limited to about 10 MB/s
  (`btrfs scrub status`). Shut down mid-scrub: shutdown is not delayed, and the
  next run resumes.
- **CK-H3, space.** `fallocate -l` filler files to reach < 3 GiB (H-4), < 1 GiB
  (H-3), < 512 MiB (reserve released, H-5, free space jumps by 1 GiB). Delete
  the fillers and reboot: the reserve is back.
- **CK-H4, backup age.** Write dates into `last-success` 13 and 15 days back;
  remove it and fake 3 days of use: H-7 and H-6 appear as specified, at most one
  non-urgent notice per session.
- **CK-H5, unclean marker.** `device_del` pull, boot: H-8 appears. Clean
  shutdown, boot: nothing. The fourth unclean end shows nothing.
- **CK-W1, write volume.** Read field 7 (sectors written) of `/sys/block/sda/stat`
  before and after (a) 1 hour idle on the desktop and (b) 1 hour of a scripted
  browsing loop in Brave. Compare `commit=10` with `commit=30`, and the Brave
  cache on disk with in RAM. Targets: idle < 50 MB/h; with the cache in RAM,
  `du -sh ~/.cache/BraveSoftware` < 5 MB. This also tests whether
  `DiskCacheDir` accepts `${user_name}` on Linux.
- **CK-W2, settings applied.** `balooctl6 config show contentIndexing` is `no`;
  `lsattr -d /var/log/journal` shows `C`; `journalctl --disk-usage` < 50M after
  a day; `zramctl` shows `zstd` and a size equal to RAM; `sysctl vm.swappiness`
  is 180; `/var/cache/apt/archives/*.deb` is empty after an update through
  the App Store; `btrfs filesystem df /` shows `Metadata, DUP`.
- **CK-M1, low RAM.** `-m 3072`: open Brave with 40 heavy tabs, LibreOffice and
  Elisa. The desktop stays responsive (cursor moves within 2 s). `oomctl` and the
  journal show oomd killing an `app-*brave*.scope`, never `plasmashell` or
  `kwin`. The low-memory notice appears once.
- **CK-M2, slow port.** Attach the stick to `usb-ehci` instead of `qemu-xhci`
  with an xHCI controller present: the "slow USB port" notice appears; without
  any xHCI controller, the "only slow USB ports" variant appears.

### Real hardware (milestone 6)

- **R-1, Windows clock (audit T8).** On a Windows PC with RTC in local time:
  note the time in the firmware setup, run Flint for at least 30 minutes with
  network and change the zone once, then check the firmware setup and Windows'
  clock without network. They must be unchanged.
- **R-2, sleep on 3+ laptops.** Lid close and wake 5 times each: does the stick
  survive (`cat /sys/bus/usb/devices/<stick>/power/persist`, `dmesg | grep -i
  "reset\|persist"`)? Pull during sleep and wake: power-off. Lid close during a
  backup: the backup continues after wake. Critical battery: the PC sleeps at
  5 %.
- **R-3, pull loop on the chosen stick models.** Record
  `dmesg | grep "drive cache"` and `cat /sys/block/sda/queue/write_cache`. Run
  50 pulls under the CK-P1 writer plus a large copy. After each boot, scrub. Any
  unmountable filesystem or `uncorrectable` error marks the model unsuitable for
  the "sticks known to work" list.
- **R-4, write volume over a real day** (`/sys/block/sda/stat` at login and
  shutdown), to estimate stick life.
- **R-5, slow hosts.** One USB 2-only PC and one 4 GB PC: time to desktop,
  notices shown once.

---

## 11. What SPEC.md says

`SPEC.md` ("Disk layout", "Pull-to-shutdown", "Privacy defaults", "Sleep, clock and
stick health") holds the short version of this document. Change both together.

---

## Sources checked

- systemd v257: `src/timesync/timesyncd-manager.c` (RTC/`STA_UNSYNC` lines
  275–281, random transmit nonce 128–129, save-time event 1176–1205),
  `src/timesync/timesyncd.c` (local RTC message, clock file),
  `src/timedate/timedated.c` (RTC writes in SetTimezone/SetTime/SetLocalRTC),
  `src/timedate/hwclock-util.c`, `units/systemd-timedated.service.in`,
  `units/systemd-hibernate-clear.service.in`, `src/shared/hibernate-util.c`:
  github.com/systemd/systemd at tag v257.
- Debian systemd 257.13-1~deb13u1: `debian/rules` (`DEFAULT_NTP_SERVERS =
  0-3.debian.pool.ntp.org`), `timesyncd.conf.in`; `apt-cache show systemd`
  (Recommends `systemd-timesyncd | time-daemon`); `systemd-sleep.conf(5)`
  options (WSL Debian 13.8); `systemd-oomd` and `systemd-zram-generator` 1.2.1-2
  package file lists.
- Built `flint-apps` rootfs (WSL): `systemd-timesyncd`, `baloo6` and
  `power-profiles-daemon` installed; timesyncd enabled; no `/etc/adjtime`.
- Linux v6.12: `Documentation/driver-api/usb/persist.rst`,
  `drivers/usb/core/quirks.c` (`CONFIG_USB_DEFAULT_PERSIST`),
  `drivers/usb/core/hub.c` (serial check in `descriptors_changed`),
  `drivers/usb/storage/scsiglue.c` (`skip_ms_page_8`), `drivers/scsi/sd.c`
  ("Assuming drive cache"), `Documentation/ABI/stable/sysfs-block`
  (`queue/write_cache`), `Documentation/ABI/testing/sysfs-power`
  (`sync_on_suspend`), `fs/btrfs/sysfs.c` (`error_stats`).
- btrfs-progs v6.14 docs: `ch-mount-options.rst` (commit, flushoncommit,
  discard, rescue), `btrfs-device.rst` (stats), `btrfs-scrub.rst` (`--limit`,
  deprecated `-c`), `btrfs-filesystem.rst` (GlobalReserve).
- KDE: PowerDevil v6.3.6 `daemon/powerdevilsettingsdefaults.cpp`,
  `PowerDevilProfileSettings.kcfg`, `PowerDevilGlobalSettings.kcfg`,
  `daemon/powerdevilenums.h`; plasma-workspace v6.3.6
  `freespacenotifier/freespacenotifier.{kcfg,cpp}`; Baloo v6.13.0
  `src/lib/baloosettings.kcfg`.
- [Debian 13 release notes, §5 "Issues to be aware of" (/tmp as tmpfs)](https://www.debian.org/releases/trixie/release-notes/issues.html)
- [Chromium policy path variables (`${user_name}`)](https://chromium.org/administrators/policy-list-3/user-data-directory-variables)
- Audit reports: `out/audit/4-unbuilt-design.md` (H2, H4, H5, M3, M8, L3, L5,
  L6, T7, T8), `out/audit/security-sol.md` (D9), `out/audit/3-runtime-privacy.md`
  (L2, L9, M3 checklist item 1).

**Not confirmed, each with its test above:** Plasma's kcm and PowerDevil read
the `/etc/xdg` files (CK-W2, CK-S1); `LockOnResume` default (CK-S2);
`DiskCacheDir` with `${user_name}` on Linux (CK-W1); USB-persist enabled in
Debian's kernel (R-2); oomd's choice of victim (CK-M1); whether a given stick
model survives pulls (R-3).

---

## 12. Choices that depend on the stick

- **No time-bound "your saves are safe" promise** (H-8, §2): how durable a save is
  depends on the stick honouring the command to write everything out now, which cheap
  sticks may not. Stick qualification (task W5.2) measures it per model.
- **Freed space is reported to the stick** (TRIM: `discard` through the encryption,
  btrfs `discard=async`). It shows which blocks are in use, which SPEC accepts. A
  model that misbehaves goes on the quirk list (§9) instead of switching it off for
  everyone.
- **4 KiB encryption blocks stay.** cryptsetup warns that a block larger than the
  stick's own can be half-written when the power goes. btrfs never overwrites data in
  place and checks every block, so a half-written block shows up as an error instead
  of silent damage; the main record has copies. W5.2's 50 pulls check this on real
  sticks, and compare the speed.

Test CK-H6 (USB resets): `usbreset` the stick's device 6 times within 10 minutes on
two simulated days → H-9 once; resets of another USB device → nothing.
