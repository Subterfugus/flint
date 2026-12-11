# Flint design: clock, sleep, data safety and stick health

> **Status:** design proposal, 2026-12-10. Nothing here is built yet.
> **Resolves:** audit 4 findings H2, H5, M3, M8, L3, L5, L6
> (`out/audit/4-unbuilt-design.md`), security review D9 (`out/audit/security-sol.md`)
> and runtime audit L9 (`out/audit/3-runtime-privacy.md`).
> **Read against:** `SPEC.md`, `build.sh`, `config/packages/`, `hooks/` on the
> `m2-integration` worktree.
> **Labels used below:** *verified* means checked in upstream source, Debian
> package contents or the built rootfs, with the source named. *Needs a test*
> means unconfirmed, followed by the exact test.
>
> **Reconciled 2026-12-11.** Where this document and `docs/decisions.md`
> differ, `decisions.md` wins; the edits below are already applied in the text.
> This document **owns**: the clock and RTC policy, the travel hint, sleep
> settings, the pull-loss statements and flush settings, stick health
> (scrub, error watch, space reserve) and the **single notifier
> `flint-health`**, fewer-writes settings, low-RAM handling, and the extra
> `flint-unplugd` triggers. Package: **`flint-system`** (new), except where
> noted. Changes made in reconciliation:
>
> 1. **One notifier** (decisions G5): `flint-health` also shows the update
>    notices U-1…U-15 (`updates-and-recovery.md` §10.2) and Back up Flint's
>    stale, failed and error notices (`backup.md` §14). `flint-backup-notify`
>    is folded in.
> 2. **Header copy** (§5, decision 6): the mechanism is specified in
>    `backup.md` §14.1, which owns it; §5 keeps the reasoning.
> 3. **Already built elsewhere, not duplicated here:** the journal cap
>    (50 MB / 2 weeks) is shipped by `flint-privacy`; `noresume nohibernate`
>    and the `systemd-hibernate-clear` mask by `flint-hostguard`;
>    `systemd-timesyncd` by `flint-privacy`. `flint-system` ships the rest of
>    §1–§8. Brave's `DiskCacheDir` policy goes into `flint-apps`' Brave policy
>    files.
> 4. **Time zone** (§1.4): asked on the "About you" screen during securing,
>    pre-selected from the country chosen on screen 2 (decisions B2, B3).
> 5. **Pull-to-shutdown** (§8): the daemon is built (`packages/flint-unplugd`,
>    binary `/usr/sbin/flint-unplugd`, trigger A). Triggers B (disk gone
>    after resume) and C (kernel gave up for 10 s) are new work.
> 6. Long jobs inhibit idle only, never the lid (decisions G3), in every
>    design.
> 7. Test IDs `T-xn` are now `CK-xn`.

---

## Decisions for the owner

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
3. **Time zone.** Add a "Time zone" step to the setup wizard, preselected from
   the language and country you chose. Also show a one-off hint when a PC's own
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

### 1.1 What happens today (verified)

- `hooks/10-system.sh` sets the zone to `Etc/UTC`. There is no `/etc/adjtime`,
  so systemd treats the hardware clock (RTC) as UTC.
- `systemd-timesyncd` **is** installed and enabled, but only because systemd
  257 *Recommends* `systemd-timesyncd | time-daemon` and the build installs
  Recommends (checked: `apt-cache show systemd` in WSL Debian 13.8;
  `systemd-timesyncd.list` and `sysinit.target.wants/systemd-timesyncd.service`
  present in the `flint-apps` build rootfs). Its own priority is `standard`, so
  `--variant=important` alone would not bring it in. Nothing in the package lists
  names it.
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

`/etc/systemd/system/systemd-timedated.service.d/flint-no-rtc.conf`
(package `flint-system`, see §9):

```ini
# Flint: never write the host PC's hardware clock (SPEC "Clock and time zone").
# timedated writes the RTC when the zone or time is changed; without an RTC
# device in its private /dev those writes fail and are ignored.
[Service]
PrivateDevices=yes
```

`/etc/systemd/timesyncd.conf.d/flint.conf`:

```ini
# Flint: Debian's default servers (0-3.debian.pool.ntp.org) stay as the
# fallback list; NetworkManager does not hand DHCP time servers to timesyncd.
[Time]
# Save the "last known time" stamp hourly instead of every 60 s (fewer writes).
SaveIntervalSec=3600
```

Package list: add `systemd-timesyncd` explicitly to `config/packages/10-base.list`
so it no longer depends on a Recommends.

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

**Wizard step** (after language and keyboard, per audit 4's revised wizard
order): one screen, *"Time zone"*. It is preselected from the country part of
the chosen locale through `/usr/share/zoneinfo/zone1970.tab` (for example `es_MX`
gives Mexico, and Mexico's zones are listed first with `America/Mexico_City`
selected). A search field finds any city. The choice is applied with
timedated `SetTimezone` (polkit allows it for the setup helper). Wording:

> **Time zone**
> Choose where you are, so the clock shows the right time.
> [ Mexico City (UTC−06:00) ▾ ]
> You can change this later in Settings → Date & Time.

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

> **Different time zone?**
> This PC's clock is set for UTC+01:00, but Flint is set to New York (UTC−05:00).
> [Change time zone] [Not on this PC]

*Change time zone* opens `systemsettings kcm_clock`. *Not on this PC* stores
the PC kind (see §4.5 for how a PC kind is identified without serial numbers)
and never asks again for it.

**Needs a test:** CK-C1 to CK-C4 in §10.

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
- **Swapping sticks during sleep.** The persist doc warns that a *different*
  stick of the same model in the same port may be taken for the original
  (*"manufacturers frequently omit serial numbers"*), with *"data corruption"*.
  The risky case for Flint is a spare of the same model with a missing or
  duplicate serial number. Flint accepts this narrow risk and documents it (tour
  text: "Don't swap sticks while the PC is asleep"). Turning persist off for the
  root stick would instead turn every power-losing wake into a power-off.
- **Plasma 6.3 defaults are already right once hibernation is off** (verified in
  PowerDevil v6.3.6 `daemon/powerdevilsettingsdefaults.cpp`). Lid close →
  Sleep. Idle sleep after 15 min on AC, 10 on battery, 5 on low battery. Power
  button → logout dialog. Critical battery (5 %) → **Sleep** when hibernation is
  unavailable (`defaultBatteryCriticalAction`), which is the better choice here:
  data is synced at once, and plugging in the charger keeps the session. Sleep
  mode is suspend-to-RAM. Lid action is suppressed when an external monitor is
  connected. In a VM, PowerDevil turns off idle and lid sleep (KDE bug 473835),
  which keeps QEMU tests stable. **So Flint ships no `powerdevilrc`.**
- Lock on wake: kscreenlocker's `LockOnResume` defaults to true. **Needs a
  test** (CK-S2).

### 2.2 Configuration

`/etc/systemd/sleep.conf.d/flint.conf`:

```ini
# Flint: sleep (suspend to RAM) yes, hibernation never (SPEC "Sleep").
[Sleep]
AllowSuspend=yes
AllowHibernation=no
AllowSuspendThenHibernate=no
AllowHybridSleep=no
```

Kernel command line (`build.sh`, the `20-flint-root.cfg` heredoc): add
`noresume` to `GRUB_CMDLINE_LINUX`.

`hooks/20-services.sh`: `systemctl mask systemd-hibernate-clear.service`.

### 2.3 Sleep during long jobs

Re-encryption (first boot), Back up Flint and updates each run under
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

`/etc/sysctl.d/60-flint-writeback.conf`:

```ini
# Flint: get written data onto the stick sooner, and never let a big backlog
# build up in RAM (SPEC "Disk layout").
vm.dirty_expire_centisecs = 1000
vm.dirty_writeback_centisecs = 500
vm.dirty_background_bytes = 67108864
vm.dirty_bytes = 268435456
```

The worst case for a finished save becomes about 10 + 5 + 10 = **25 s** before
the stick's own behaviour, and at most 256 MB can be waiting in RAM (about
13 s on a 20 MB/s stick). Copy progress in Dolphin then follows the real
writes, which also helps external drives. Total bytes written barely change:
rewrites of the same file within 10 s are still merged, and apps that rewrite
constantly (browser databases) already use `fsync`.

### 3.3 Honest statements (replace the spec's)

- Files saved more than about **30 seconds** before the stick is pulled are
  kept, on a stick that writes in order. A file being saved at that moment may
  come back as its previous version, or cut short. Work not yet saved in an open
  app is lost.
- The filesystem usually survives a pull without repair. On a cheap stick that
  reorders writes, a pull can occasionally damage it beyond repair. **Keep a
  backup.**
- Pull-to-shutdown clears the screen and the session within about a second. It
  can't save anything, and it does not wipe the disk key from RAM (powering off
  doesn't zero memory; it decays).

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
| Kernel I/O errors and USB resets in the log | journal | Noisy: resets happen on healthy sticks and hubs | **Yes, rate-limited (changed after the gap analysis):** resets of the root stick's own USB device are counted (`usb <port>: reset` lines matched to the port `flint-unplugd` watches). More than 5 in 10 minutes, twice in a week, posts H-9. Treated as link trouble (port, hub, cable), not a failing stick |
| Write speed | timing | Varies with port, host and temperature | No |
| Fake capacity | read-back probe | Exact, but it's a one-time check | Belongs to grow and USB Creator (M6) |

`write_errs`/`flush_errs` can rise on a healthy stick from a pull or a failed
wake. `read_errs`/`corruption_errs` mean data really could not be read back
correctly.

### 4.2 Parts

1. **`flint-scrub.service` + `flint-scrub.timer`** (system, root). The timer
   fires daily (`OnCalendar=daily`, `Persistent=true`,
   `RandomizedDelaySec=1h`). The script starts a scrub only if all of these
   hold:
   - the last *completed* scrub is at least 30 days old
     (`/var/lib/flint/health/scrub-last-ok`);
   - the PC is on mains power (`/sys/class/power_supply/*/online`, or no
     battery at all);
   - the system has been up for at least 10 minutes;
   - no Flint long job holds an inhibitor.

   It runs `btrfs scrub resume -B /` if a scrub was interrupted, otherwise
   `btrfs scrub start -B --limit 25M /`. The throughput limit replaces the
   deprecated `-c` ioprio option, which mq-deadline ignores (btrfs-progs 6.14
   `btrfs-scrub.rst`). 20 GB takes about 14 minutes.
   `ExecStop=/usr/bin/btrfs scrub cancel /` keeps shutdown quick. The result
   goes to `/var/lib/flint/health/scrub.json`:
   `{"finished": "<ISO time>", "csum_errors": n, "uncorrectable": n, "corrected": n}`.
2. **`flint-health`** (per user, systemd user timer every 2 minutes, first run
   2 minutes after login). It reads the files above, the sysfs counters, `df /`,
   the backup state, RAM size and the USB speed (§7). It also runs the time-zone
   hint (§1.4). It notifies with `notify-send --app-name=Flint --action=…`
   (package `libnotify-bin`). Its own memory goes in
   `~/.local/state/flint/health.json`: the counter baseline, snoozes, and the
   PC kinds already told.
3. **Emergency space (decision 7):** `/.snapshots/flint-space-reserve`, 1 GiB,
   created with `fallocate` (no data written). It lives in the `@snapshots`
   subvolume because snapshots of `@` and `@home` don't include it, so
   deleting it really frees space. Pre-update snapshot cleanup (M7) must only
   touch its own names. Created by `flint-space-reserve.service` at boot when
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

### 4.3 Rules and wording

While setup's background cleaner is still growing a reused stick
(`tail_state=dirty` in `/var/lib/flint/handover/state`), the low-space notices
H-3 and H-4 are held back: free space is then about 1 GB by design and grows
by itself (`first-boot-handover.md` §4.8).

At most **one** non-urgent Flint notification per login session, shown at
least 2 minutes after login, the most important first. Urgent ones (marked ⚠)
can appear at any time and come back each login until resolved. Before Back up
Flint exists (M5), every *Back up now* button reads *Open Files* and the text
says "Copy your important files to another drive now."

| # | When | Text | Buttons | Repeats |
|---|---|---|---|---|
| H-1 ⚠ | `read_errs` or `corruption_errs` above the baseline, or a scrub with `uncorrectable > 0` | **Your Flint stick is failing.** Some data could not be read back correctly. Back up Flint to another stick now, then stop using this one. | Back up now | Every login. After a backup newer than the first alert, it changes to: **Your Flint stick is failing. Your backup from <date> is safe. Start using your spare stick.** |
| H-2 | `write_errs`/`flush_errs` above the baseline in two separate sessions, or a scrub with `corrected > 0` | **Your Flint stick is showing signs of wear.** Back it up soon. | Back up now · Remind me tomorrow | Once a day at most, until a backup is newer |
| H-3 ⚠ | Free space < 1 GiB | **Your Flint stick is almost full (0.9 GB left).** Programs may stop working. Delete files you don't need, or move them to another drive. | Open Files | Each login, and again when free space halves |
| H-4 | Free space < 3 GiB | **Your Flint stick is getting full (2.8 GB left).** Delete files you don't need, or move them to another drive. | Open Files · Remind me later | Once a day at most |
| H-5 ⚠ | Emergency space released | **Flint has used its emergency space so you can keep working.** Free up at least 3 GB, and Flint will set it aside again. | Open Files | Once per release |
| H-6 | No backup ever, and Flint used on 3 different days | **You haven't backed up Flint yet.** If this stick is lost or breaks, everything on it is gone. Back up to a second USB stick? | Back up now · Remind me in a week | Weekly at most |
| H-7 | Last successful backup ≥ 14 days old | **Your last backup was 15 days ago.** Back up Flint to your spare stick? | Back up now · Remind me in a week | Weekly at most |
| H-8 | The previous session ended without a shutdown (§8.4) | **Flint wasn't shut down properly last time** (the stick was removed or the power went off). Anything unsaved, or saved in the last half minute or so, may be lost. Next time, use Start → Power → Shut down. | OK | First 3 times ever (decision 8). *Changed after the gap analysis:* no "files are safe" promise; a written save, a filesystem commit and a flush the stick really honours are different things |
| H-9 | The root stick's USB connection reset more than 5 times in 10 minutes, on two days within a week | **Your Flint stick keeps losing its connection.** Try a different USB port, ideally one on the computer itself rather than a hub or front panel. If it keeps happening, back up Flint. | Back up now | Once a week at most |

The baseline for the counters is taken at first login, and after each H-1/H-2
it is updated so that the same errors don't alert twice. A counter reading of
`invalid` is ignored.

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

**Reconciled:** decided as below (decisions C9); the owning specification is
`backup.md` §14.1.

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
| Browser cache in RAM | `/etc/brave/policies/managed/flint.json` add `"DiskCacheDir": "/tmp/brave-cache-${user_name}"`, `"DiskCacheSize": 268435456` | The largest single writer moves to RAM (`/tmp` is a tmpfs by default in Debian 13, up to 50 % of RAM, release notes §5.1.6) | Pages re-download after a restart |
| Journal capped | `/etc/systemd/journald.conf.d/flint.conf`, below | ≤ 50 MB, 2 weeks of network history at most | None |
| File search: names only | `/etc/xdg/baloofilerc`: `[General]` `only basic indexing=true` (key verified in KF 6.13 `src/lib/baloosettings.kcfg`) | No full-text index (hundreds of MB, rewritten often) | Start/Dolphin search finds files by name, not by words inside them |
| zram tuned | `/etc/systemd/zram-generator.conf`, below | Memory pressure never touches the stick | None |
| Keep the file cache | `vm.swappiness = 180`, `vm.page-cluster = 0` | With zram, swapping idle app memory is cheaper than re-reading programs from a slow stick | None |
| Downloaded packages deleted | `/etc/apt/apt.conf.d/20-flint-no-keep`: `APT::Keep-Downloaded-Packages "false";` | Saves space (hundreds of MB per update round) | None |
| Clock stamp | `SaveIntervalSec=3600` (§1.3) | One idle write a minute removed | None |
| Thumbnails | unchanged (`~/.cache/thumbnails`) | Small | Kept for usability |
| Core dumps | `Storage=none` (audit 3 L2, other design) | Avoids large crash files | None |

`/etc/systemd/journald.conf.d/flint.conf`:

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

`/etc/systemd/zram-generator.conf` (replaces the package default of *"50% of
available RAM or 4GiB, whichever is less"*, verified in
`systemd-zram-generator` 1.2.1-2 `/usr/lib/systemd/zram-generator.conf`):

```ini
# Flint: compressed swap in RAM as large as RAM (max 8 GiB), never on the stick.
[zram0]
zram-size = min(ram, 8192)
compression-algorithm = zstd
swap-priority = 100
```

`/etc/sysctl.d/60-flint-memory.conf`:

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

Notice, once per kind of PC, when `MemTotal` < 3.5 GiB (a "4 GB" PC reports
about 3.7):

> **This PC has little memory (4 GB).** Flint works, but keep to a few apps and
> browser tabs at a time. If memory runs out, Flint closes the app using the most
> so the rest keeps working.
> [OK]

**Slow USB port.** `flint-health` reads the stick's USB device (the ancestor of
the root disk, as found by `flint-unplugd`, §8.1): `speed` (480 means USB 2)
and `version` (≥ 3.00 means a USB 3 stick). The host has a USB 3 port if any
`/sys/bus/usb/devices/usb*/speed` is ≥ 5000. Once per kind of PC:

- USB 3 stick in a USB 2 port, and the PC has USB 3 ports:
  > **Flint is in a slow USB port.** Next time, plug the stick into a blue port
  > or one marked "SS" and Flint will be much faster.
- The PC has only USB 2 ports:
  > **This PC only has slow USB ports,** so Flint will be slower here than usual.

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

Loop on `poll(netlink, 2000 ms)`:

- **Trigger A (pull):** a uevent with `ACTION=remove`, `SUBSYSTEM=block`,
  `DEVTYPE=disk` and `DEVPATH == root_devpath`, **and**
  `access("/sys" + root_devpath)` fails with `ENOENT`.
- **Trigger B (lost while asleep or missed event):** on every wake-up of the
  loop, compare `CLOCK_BOOTTIME − CLOCK_MONOTONIC` with the last value. If it
  grew by more than 1 s, the PC slept. If the poll returned `ENOBUFS`, events
  were dropped. In either case, if `access("/sys" + root_devpath)` fails with
  `ENOENT`, it fires.
- **Trigger C (dead but not removed):** `pread` of the open `device/state`
  returns `offline` on 5 checks in a row (10 s). The SCSI layer sets `offline`
  only after its error recovery gave up, and the root can't come back from that.

Everything else is ignored: `add`/`change`/`bind`/`unbind` events, partition
events (`DEVTYPE=partition`, as during the grow step's `partx`/BLKPG calls),
dm events and every other disk, including the backup target and a second Flint
stick.

**Action:** write `<2>flint-unplugd: Flint stick removed, powering off` to
`/dev/kmsg`, then `reboot(RB_POWER_OFF)` at once: no `sync()` (it could block
forever on a missing device), no D-Bus, no disk access.

Note on audit 4's test T7: unbinding `usb-storage` from the stick's interface
**does** remove the root disk for good, so powering off there is correct, not a
false trigger. `usbreset` on the stick must not trigger it.

### 8.3 Behaviour by situation

| Situation | What the daemon does |
|---|---|
| Normal use, stick pulled | Trigger A, power-off in well under 1 s |
| Second stick or backup target pulled | Nothing (different devpath) |
| Asleep (suspend) | Frozen with everything else |
| Wake, stick kept by USB-persist | Trigger B check passes; nothing |
| Wake, stick gone or re-enumerated | Trigger A (queued event) or B; power-off |
| First-boot re-encryption running | Same rule. Re-encryption is resilient and resumes next boot (C1). The wizard says "Keep the stick plugged in." |
| Back up Flint, main stick pulled | Power-off; the spare keeps its last complete backup (H4 order) |
| Back up Flint, target pulled | Nothing; Back up Flint says: **"The backup stick was removed. Your spare still has the backup from <date>."** |
| Updates running, stick pulled | Power-off; H6 repair at next boot |
| Shutting down | Keeps watching until systemd's final kill (no `Conflicts=shutdown.target`) |
| Daemon crashes | `Restart=always` (stick present, so restart works) |

### 8.4 Unit and the "not shut down properly" marker

`/usr/lib/systemd/system/flint-unplugd.service`:

```ini
[Unit]
Description=Flint: power off when the Flint stick is removed
DefaultDependencies=no
Before=sysinit.target
ConditionPathExists=!/etc/initrd-release

[Service]
ExecStart=/usr/sbin/flint-unplugd
Restart=always
RestartSec=1
OOMScoreAdjust=-1000
LimitMEMLOCK=infinity
CapabilityBoundingSet=CAP_SYS_BOOT CAP_IPC_LOCK
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes

[Install]
WantedBy=sysinit.target
```

The marker: `flint-session-marker.service` (`Type=oneshot`,
`RemainAfterExit=yes`, `After=local-fs.target`). Its `ExecStart` checks whether
`/var/lib/flint/session-running` already exists. If so, it writes
`/var/lib/flint/last-unclean` with the time and increments a counter. Then it
creates `session-running`. Its `ExecStop` (run at clean shutdown, before `/var`
is unmounted) deletes `session-running`. `flint-health` shows H-8 when
`last-unclean` is newer than its last notice and the count of H-8 notices
shown is below 3.

---

## 9. Changes to the build and packages

**New package `flint-system`** (`packages/flint-system/`, built like the others):

- `etc/systemd/system/systemd-timedated.service.d/flint-no-rtc.conf`
- `etc/systemd/timesyncd.conf.d/flint.conf`
- `etc/systemd/sleep.conf.d/flint.conf`
- `etc/systemd/journald.conf.d/flint.conf`
- `etc/systemd/zram-generator.conf`
- `etc/sysctl.d/60-flint-writeback.conf`, `etc/sysctl.d/60-flint-memory.conf`
- `etc/xdg/baloofilerc`, `etc/xdg/freespacenotifierrc`
- `etc/apt/apt.conf.d/20-flint-no-keep`
- `usr/lib/systemd/system/flint-scrub.{service,timer}`,
  `flint-space-reserve.service`, `flint-space-reserve-release.service`,
  `flint-session-marker.service`
- `usr/lib/systemd/user/flint-health.{service,timer}`
- `usr/libexec/flint/flint-health`, `flint-scrub`, `flint-space-reserve`
  (POSIX shell, `set -eu`)
- `usr/share/polkit-1/rules.d/50-flint-space-reserve.rules`: lets the active
  local user start `flint-space-reserve-release.service` only
- `postinst`: `systemctl enable flint-scrub.timer flint-space-reserve.service
  flint-session-marker.service`, `systemctl --global enable flint-health.timer`

**New package `flint-unplugd`** (`src/flint-unplugd/flint-unplugd.c`, about
250 lines). It needs `gcc` and `libc6-dev` (static) on the **build host**
only. `packages/build-debs.sh` must compile it, which is a change to its "no
build dependencies" rule. Contents: the binary, its unit, `postinst` enabling
it.

**Package lists:**

- `10-base.list`: add `systemd-timesyncd`, `systemd-oomd`, `libnotify-bin`.
- Make sure `smartmontools` and `chrony` are absent (pin `chrony` in
  `config/apt/flint.pref`, since its Debian config has `rtcsync`).

**Hooks and `build.sh`:**

- `hooks/10-system.sh`: write `/etc/adjtime` (§1.3).
- `hooks/20-services.sh`: `systemctl mask systemd-hibernate-clear.service`;
  `systemctl enable systemd-timesyncd.service`.
- `build.sh` `20-flint-root.cfg`: add `noresume` to `GRUB_CMDLINE_LINUX`;
  update the comment above `BTRFS_OPTS` ("at most ~10 s" → see §3.3).
- `overlay/etc/brave/policies/managed/flint.json`: add `DiskCacheDir` and
  `DiskCacheSize` (§6), and document them in `README.flint`.
- Build checks (end of `hooks/20-services.sh`): `grep -qx LOCAL /etc/adjtime`;
  `systemctl is-enabled systemd-timesyncd` is `enabled`;
  `systemctl is-enabled systemd-hibernate-clear.service` is `masked`.

**Other designs this one depends on:** Back up Flint writes
`/var/lib/flint/backup/last-success` (ISO time) and the header copies (H4, §5);
the wizard adds the time-zone step (C1 order); pre-update snapshot cleanup
leaves `/.snapshots/flint-space-reserve` alone (M7).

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
  `system_wakeup`: the VM powers off within 3 s of waking.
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
  `watch grep -E 'Dirty|Writeback:' /proc/meminfo`: Dirty stays ≤ about 260 MB,
  and the progress bar ends within seconds of the real write finishing.
- **CK-U1, unplugd stays quiet:** `partx -u /dev/sda`; `partprobe`;
  `udevadm trigger --action=change /dev/sda`; `usbreset` on the stick;
  hot-plug and remove a second `usb-storage` disk; CK-S2. No power-off.
- **CK-U2, unplugd fires:** QMP `device_del` of the stick (≤ 1 s to power-off);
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
  (QEMU has no battery) the timer starts a scrub limited to about 25 MB/s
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
  Discover; `btrfs filesystem df /` shows `Metadata, DUP`.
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

## 11. Replacement text for `SPEC.md`

### "Disk layout": replace the bullet list under the table

```markdown
- (Reconciled, decisions D6: the shipped image is about 8.7 GB with a 2 GiB `/boot`.) Partition 4 grows to fill the stick after
  setup (see [First boot](#first-boot-and-encryption-handover)).
- btrfs mount options: `noatime,compress=zstd:1,commit=10`. Metadata is stored
  twice (`DUP`), so a damaged metadata block can be repaired from its copy.
- Written data reaches the stick quickly: `vm.dirty_expire_centisecs=1000` and
  at most 256 MB waiting in RAM (`vm.dirty_bytes`), so a file saved more than
  about 30 seconds ago is on the stick (see [Pull-to-shutdown](#pull-to-shutdown)).
- No swap on the stick and no hibernation. zram (compressed RAM swap, zstd, as
  large as RAM up to 8 GiB) with `vm.swappiness=180`; `systemd-oomd` closes the
  app using the most memory before the PC freezes.
- `/tmp` lives in RAM (Debian 13's default tmpfs), and so does Brave's cache
  (`DiskCacheDir` policy). The journal keeps at most 50 MB and two weeks. File
  search indexes names only, not contents.
- 1 GiB of emergency space (`/.snapshots/flint-space-reserve`) is released
  automatically when the stick is nearly full.
- Details: `docs/design/clock-power-health.md`.
```

### "Pull-to-shutdown": replace the whole section

```markdown
## Pull-to-shutdown

`flint-unplugd`, a tiny static C daemon locked into RAM (`mlockall`), finds the
USB disk behind the encrypted root at boot (from `rd.luks.uuid`) and powers the
PC off (`reboot(RB_POWER_OFF)`, no disk access) when:
- the kernel removes that exact disk (a `remove` uevent for its devpath, and the
  sysfs path is really gone), or
- after the PC wakes from sleep, that disk is no longer there, or
- the disk has been marked `offline` by the kernel for 10 seconds.
It ignores everything else: partition re-reads, other disks (including the
backup stick), USB resets that keep the device.

What it does: clears the screen and the session within about a second, so
nobody can keep using a desktop whose disk is gone. What it can't do: save
anything, or wipe the disk key from RAM (powering off doesn't zero memory).

What a pull costs:
- Files saved more than about 30 seconds before the pull are kept, on a stick
  that writes in order. A file being saved at that moment may come back as its
  previous version, or cut short. Unsaved work is lost.
- The filesystem usually survives without any repair. Cheap sticks that reorder
  writes can occasionally be damaged beyond repair by a pull, which is why Flint
  reminds you to back up (see [Stick health](#stick-health)).
- First-boot re-encryption, Back up Flint and updates are built to restart
  safely after a pull.

The next start after a pull or power cut shows "Flint wasn't shut down properly
last time…" (first three times only).
```

### "Privacy defaults": add these bullets

```markdown
- **Clock:** Flint reads the PC's hardware clock as local time (as Windows
  does) and never writes it (`/etc/adjtime` `LOCAL`; timedated has no RTC
  device). Windows shows the right time afterwards. Time comes from Debian's
  NTP pool through systemd-timesyncd; requests carry a random number, not the
  PC's clock. No online location lookup for the time zone.
- **Journal:** at most 50 MB and two weeks (`MaxRetentionSec=2week`), so the
  stick doesn't keep a long record of networks and devices.
```

### New section after "Host disks: hands off"

```markdown
## Sleep, clock and stick health

- **Sleep:** lid close and idle sleep as Plasma does by default; the screen is
  locked on wake. Hibernation is off (`AllowHibernation=no`, `noresume`), and
  `systemd-hibernate-clear.service` is masked so a host Linux's hibernation
  record in NVRAM is never touched. The disk key stays in RAM while asleep. If
  the stick is gone on wake, Flint powers off; files saved before sleep are
  normally kept because the kernel syncs before sleeping. Long jobs block idle sleep, not lid sleep.
- **Time zone:** chosen in the setup wizard (preselected from the language's
  country). A one-off hint appears when a PC's own clock shows a different zone.
- **Stick health:** a monthly scrub (on mains power, throttled) and the btrfs
  error counters feed plain-language notices: stick failing, signs of wear,
  getting full, almost full, no backup yet, backup older than 14 days. At most
  one non-urgent notice per session. Plasma's own low-space notice is off.
- **Header copy:** every backup stores the main stick's LUKS header inside the
  encrypted spare (and the spare's inside the main stick), so Back up Flint can
  repair a stick whose lock data is damaged.
- **Slow PCs:** one-off notices for a PC with little memory or a slow USB port.
```

### "First boot", wizard steps: insert after "Language and keyboard"

```markdown
   2. Time zone (preselected from the language's country; searchable)
```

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

## Changed after the gap analysis (2026-12-11)

- **No time-bound "your saves are safe" promise** (H-8 reworded, §2 sleep
  wording): durability depends on the stick honouring flushes, which cheap
  sticks may not. Stick qualification (task W5.2) measures it per model.
- **USB link resets** of the root stick are now watched, rate-limited (H-9),
  in `flint-health` (task W1.2). Test CK-H6: `usbreset` the stick's device 6
  times within 10 minutes on two simulated days → H-9 once; resets of another
  USB device → nothing.
- **Discard (TRIM):** kept on (`discard` through LUKS, btrfs `discard=async`,
  the kernel default). The leak (which blocks are in use) is already accepted
  in SPEC. Stick qualification checks each recommended model for discard
  problems; a model that misbehaves goes on a `discard`-off quirk list in
  `flint-system` rather than turning TRIM off for everyone.
- **LUKS 4 KiB sectors stay.** cryptsetup warns that a sector size above the
  stick's hardware sector can tear on power loss. btrfs never overwrites data
  in place (copy-on-write) and checks every block, so a torn block shows up
  as a checksum error instead of silent damage; the superblock has copies.
  The 50-pull qualification (W5.2) checks this on real sticks.
