# Updates and recovery: design

Status (2026-12-12): **built, and run in virtual PCs.** The packages `flint-boot`
and `flint-updates` implement this document (build plan tasks W2.1, W3.1, W3.2 and
the rescue part of W4.4), and their checks in `tools/test/checks/` (35–39, 55–59)
pass there: among them a whole update with its soft restart and an Undo (56), the
repair of a cut-off update (57, with the damage made by hand), starts that go wrong
(39) and the kinds of Secure Boot PC (38; §16.1, W0.7). Not tried: an update on a
real flash drive, a power cut in the middle of a real one, a real shim or GRUB
update, real PCs. The apt source for Flint's own packages (§9.3) exists only as a
design (`flint-apt-repo.md`, task W4.3). Anything not confirmed from a source or
a test is marked **needs a test**, and section 14 gives the exact test.

This document owns every mechanism that writes or chooses start-up code, plus
offline updates, repair, Undo and the snapshot rules. Where it differs from
`docs/decisions.md`, that file wins; the history of changes is there too. The
programs are in `packages/flint-boot/root` and `packages/flint-updates/root`;
this text says what they do and why, not how each line is written.

Terms used throughout:

- **start-up files**: everything on the stick that runs before the encrypted
  system opens: shim (the small program Microsoft has signed, which the PC's
  Secure Boot accepts), GRUB (the start-up menu), the kernel (the core of Linux)
  and the **initramfs** (the mini-system that asks for the password);
- **ESP**: the small EFI partition a modern PC starts from;
- **one-time entry**: a start-up menu entry GRUB is told to use for the next start
  only (always armed through `boot-once`, §7.7);
- **undo copy**: a read-only btrfs snapshot of the system, taken before an update;
- **full start**: switching on through the PC's firmware and the password
  prompt, as opposed to a **soft restart**, which keeps the encryption open.

---

## 0. Decisions for the owner (all taken as recommended)

1. **Updates install while Flint restarts, on a "Please don't unplug" screen,
   not while you work.**
   *Recommended: yes.* This is the safest choice, because nothing else is running
   while system files are replaced. Clicking "Update" in the App Store (KDE's
   program Discover, under the name Flint shows) downloads the updates, and you then choose "Install Updates and Restart".
2. **After installing, Flint goes straight to the sign-in screen without asking
   for the disk password a second time.** A new version of Linux itself then
   starts from the next time you switch on. If that hasn't happened after a week,
   Flint reminds you to restart.
   *Recommended: yes.* Without this, every update round asks for the disk
   password twice.
3. **The stick's start-up area (`/boot`) grows from 1 GB to 2 GB.**
   *Recommended: yes.* It costs 1 GB of space for files. In exchange it holds
   three versions of Linux plus room to build a fourth, and it can't fill up.
4. **Before each update round, Flint keeps an "undo" copy of the system (not of
   your files): at most two copies, each for at most 30 days, deleted first when
   space runs short. "Undo the last update" appears in the start menu, and in
   the start-up menu for when Flint won't start.**
   *Recommended: yes.* It's the only fix that needs no expert when an update
   breaks something.
5. **Flint gets its own small, signed package source, run by you. It carries
   renewed app-maker keys and fixes to Flint's own parts, so a stick that missed
   a key renewal can still update.**
   *Recommended: yes, live before the first stick is given to anyone.* It is
   public-facing, so it needs your approval, a place to host it and a signing key
   that you keep. Proton VPN's key in the image expires on 3 March 2027 (82 days
   from today), and Element's on 15 March 2027.
6. **Updates wait if the battery is below 30 % and the charger isn't plugged
   in.**
   *Recommended: yes.* Flint says so, and the updates install at a later restart.
7. **Flint updates the start-up code for older (BIOS) PCs by itself, and only
   ever on its own stick.**
   *Recommended: yes.* Without this, older PCs may one day stop starting Flint
   after an update.

---

## 1. The design in one page

- **Updates install offline.** Discover is set to `UseOfflineUpdates`. Clicking
  "Update" only downloads. "Install Updates and Restart" reboots the PC. After
  the user types the disk password, PackageKit installs the updates on the
  Plymouth "Installing updates / Please don't unplug Flint" screen. Flint then
  returns to the sign-in screen with `systemctl soft-reboot`, so the password
  isn't asked a second time.
- **A Flint step runs before installing (`update-preflight`).** It checks four
  things: that it is writing to its own stick, the battery, free space, and room
  in `/boot`. It removes old kernels, then takes the undo snapshot. If anything
  is wrong, it postpones the update with an honest message.
- **Every boot-file write is atomic.** The initramfs and `grub.cfg` (GRUB's
  menu) are written next to the old file and renamed over it. A new `grub.cfg`
  is refused if any of its menu entries points to a kernel that has no finished
  initramfs.
- **The installation itself is fast, not careful, whenever an undo copy
  exists.** Package files are then written without forcing each one to the stick,
  and everything is forced out once at the end. After a power cut the repair
  checks every updated package against its list of checksums and installs the
  damaged ones again (§3.8).
- **One helper writes the boot code: `install-bootloader`.**
  - On the ESP it writes shim, GRUB and MokManager into `EFI/BOOT`, using the
    same atomic copy, in a safe order, and never downgrading.
  - It refreshes the start-up code for older PCs (the BIOS core).
  - It writes only to the disk derived from the running root (`own-disk`).
  - No Debian maintainer script touches the ESP any more.
- **Interrupted updates are repaired at the next start, with no questions.** If
  an update was cut off, `flint-update-repair` runs before the sign-in screen on
  the next start. It runs `dpkg --configure -a`, finishes or reinstalls
  half-installed packages from the download cache, and redoes the boot files.
  If that isn't enough, it tries again online.
- **The last resorts need no terminal.**
  - The third start in a row that didn't work shows the start-up menu for 10
    seconds and picks the previous kernel, or basic graphics if there is none;
    the fourth tries the other one (§7.3). Both for that start only.
  - A PC on which Flint starts without a picture is remembered by the start-up
    menu and gets basic graphics from then on (§7.3).
  - "Undo the last update" swaps the system back to the snapshot, either from
    the start menu or from the start-up menu (the swap runs in the initramfs).
- **Old sticks keep updating.**
  - A daily check reports expired keys, stale sources and the end of Debian
    support in plain words.
  - Flint's own package source delivers renewed keys (decision 5).
  - The build refuses keys that are close to expiring.
  - A stick rejected by a PC's Secure Boot ("Security Policy Violation") is
    fixed by one update started on any other PC.

## 2. Findings resolved

| Finding | Where it is resolved |
|---|---|
| 4-unbuilt-design **H6**: `/boot` fills; a pull leaves dpkg broken; ESP writes aren't atomic; the BIOS refresh can pick the wrong disk | §4 (`/boot` and atomic writers), §5 (ESP and BIOS), §6 (repair), §3.4 (`own-disk`) |
| 4-unbuilt-design **M7**: snapshot `/boot` mismatch, no retention, ENOSPC | §7 (Undo: `/boot` reconciled after the swap), §8 (retention and space rules) |
| 2-supply-chain **M2**: Proton and Element keys expire in March 2027 and stop updates silently | §9 (build gate, daily check, `flint-vendor-keys`), decision 5 |
| 2-supply-chain **M3**: a stick pulled mid-update needs a terminal; boot files are rewritten in place | §6, §4.3, §5 |
| 2-supply-chain **I4**: updaters outside apt (Signal and Element banners) | §9.5, test UP-18 |
| 1-encryption-boot **L2**: shim updates skip the stick; SBAT on long-unused sticks | §5.1 (Flint's own copy, independent of `EFI/flint/`), §9.4 |
| 1-encryption-boot **L3**: the BIOS core is never updated; `grub-pc` not pinned | §5.3 |
| 1-encryption-boot **L4**: ESP and `/boot` always mounted read-write, no `nofail` | §5.4 |
| 1-encryption-boot **L6**: Flint's shim can raise a host's `SbatLevel` | §9.4 (documented as inherent), test UP-15 |
| security-sol **I1**: a stale repository key can strand updates | §9 |
| security-sol **D3**: no trustworthy write-target rule for the BIOS refresh | §3.4 (`own-disk`), §5.3 |

The audit's L2 fix ("create `EFI/flint/` so Debian's scripts update the
removable path") is **not** taken. §5.1 explains why: Debian's postinst writes
the files in place, refreshes shim and GRUB in an unsafe order for a pull, and
never refreshes the removable `grub.cfg` stub. Flint's own helper does all of
this safely instead, and Debian's scripts are kept off the ESP.

---

## 3. Updates at restart

### 3.1 What the user does and sees

1. The App Store's icon says that updates are available, and the user clicks
   **Update**. The App Store downloads them; the desktop keeps working. It then
   shows "Restart to install updates" and a **Restart** button.
2. Restart, from the App Store or from the logout screen, shows Plasma's logout
   greeter. Its default button and countdown action are **Install Updates and
   Restart**, and it also offers **Install Updates and Shut Down**. (Plasma 6.3.6
   `Logout.qml` and `shutdowndlg.cpp`; plain "Restart" and plain "Shut Down" call
   `cancelSoftwareUpdate` and leave the updates waiting.)
3. The PC restarts, GRUB starts Flint, and the user types the disk password.
4. Plymouth shows **Installing updates / Please don't unplug Flint or turn off
   the computer** with a progress bar. This screen is P-1, the existing `[updates]`
   section of `flint.plymouth`. Below it, one line says what is going on and for how
   long: "Getting the updates ready", "Installing updates: 37%, 6 minutes so far",
   "Preparing Flint's start-up files" (§3.5).
5. Then one of two things happens:
   - after "Install Updates and Restart", Flint shows the sign-in screen with no
     second password prompt (`soft-reboot`, §3.6);
   - after "Install Updates and Shut Down", the PC switches off.

   One case asks for the password again: when the update replaced the files of
   the very kernel that is running (the same version number, built again), a soft
   restart would run the old kernel against new driver files. Flint then does one
   full restart instead.

   The second path still asks for the disk password once, at step 3, because the
   installation needs the unlocked system. The "updates waiting" reminder (U-10)
   therefore points to *Restart*, which is the more natural choice.

**Only a choice installs updates (decisions E12).** The App Store arms the
installation (`/system-update`) as soon as the download is done. If the stick is then
pulled, the link is still there. So `flint-update-chosen.service` runs `update-chosen`
while the PC shuts down: the restart screen sets the link anew for the two "Install
Updates" choices, so a link younger than 15 minutes means "chosen", and a note
(`/var/lib/flint/updates/chosen`) is left. Flint's own
`/etc/systemd/system-generators/systemd-system-update-generator` stands in front of
systemd's and makes the next start an update start only with that note. Otherwise
Flint starts as usual and the updates stay on offer.

### 3.2 Configuration

`/etc/xdg/discoverrc` (owned by `flint-apps`; two packages can't ship the same
path):

```ini
[Software]
UseOfflineUpdates[$i]=true
```

`[$i]` makes the key immutable, so the user's `~/.config/discoverrc` can't turn
it off. The key is read by Discover's PackageKit backend from `discoverrc`,
group `[Software]` (plasma-discover 6.3.6). Audit 2 placed it in
`PlasmaDiscoverUpdates`, which is wrong. `/etc/xdg/PlasmaDiscoverUpdates`
keeps `UseUnattendedUpdates=false`, so nothing downloads or installs without a
click, as SPEC says now.

In offline mode Discover runs the update transaction with
`PK_TRANSACTION_FLAG_ENUM_ONLY_DOWNLOAD`. It then calls PackageKit's offline
trigger, which writes `/var/lib/PackageKit/prepared-update` (`[update]
prepared_ids=name;ver;arch;data,…`) and the `/system-update` symlink.
PackageKit asks for no polkit authorisation for download-only transactions
(`src/pk-transaction.c`, around line 2902). Flint's
`/etc/polkit-1/rules.d/50-flint-updates.rules` may therefore not be needed; it
stays until the test has run. **Needs a test (UP-17):** run the update with the
rule removed. If no password is asked, delete the rule. If the offline trigger
asks for one (`org.freedesktop.packagekit.trigger-offline-update`), change the
rule to allow exactly that action.

### 3.3 The offline update unit and Flint's drop-in

Debian's `packagekit-offline-update.service` (packagekit 1.3.1-1+deb13u1) is a
oneshot unit pulled in by `system-update.target`. It runs
`/usr/libexec/pk-offline-update` with `FailureAction=reboot`.
`pk-offline-update` works in this order:

1. It reads `/var/lib/PackageKit/offline-update-action`.
2. It deletes that file and the `/system-update` trigger before anything else.
3. It writes a "dummy" failed results file
   (`/var/lib/PackageKit/offline-update-competed`; the misspelling is
   PackageKit's) saying "The transaction did not complete".
4. It installs, driving Plymouth's progress bar.
5. Finally it starts `reboot.target` or `poweroff.target` as the action asks.
   If the action file was absent (action UNSET), it does nothing after
   installing.

Flint adds a drop-in,
`/usr/lib/systemd/system/packagekit-offline-update.service.d/flint.conf` (in
`/usr/lib`, so `/etc` stays free for the user's own changes):

```ini
[Unit]
WantsMountsFor=/boot /.snapshots
After=flint-update-repair.service
[Service]
# Flint decides what happens after the update (soft restart or power-off).
FailureAction=none
ExecStartPre=/usr/lib/flint/update-preflight
ExecStopPost=/usr/lib/flint/update-finish
TimeoutStartSec=infinity
TimeoutStopSec=infinity
```

- **Preflight exit codes.** If `update-preflight` exits 0, the update goes
  ahead. Any other exit code postpones it: `ExecStart` doesn't run, and the unit
  fails.
- **PackageKit's messages.** `Environment=PATH=` lets its installer find Flint's
  `update-screen/plymouth` first. PackageKit's own lines ("Installing Updates — 37%")
  would replace Flint's, and on a PC where the start-up screen falls back to plain
  text nothing would say "Please don't unplug". The stand-in hands the percentage to
  `update-progress` (a small service that preflight, the repair and `after-undo`
  start), which writes one whole sentence and changes it at least once a minute.
- **Why `ExecStopPost`.** It runs whether the service succeeded, failed or never
  started, with `$SERVICE_RESULT`, `$EXIT_CODE` and `$EXIT_STATUS` set
  (`systemd.service(5)`, `ExecStopPost=`: "executed even when the service failed
  to start up correctly"; `systemd.exec(5)`, environment). That makes
  `update-finish` the single place that leaves `system-update.target`.
- **Why `FailureAction=none`.** It stops systemd from racing `update-finish`
  with a hard reboot.
- **`system-update-cleanup.service`.** systemd's unit has `SuccessAction=reboot`
  and the condition `ConditionPathExists=|/system-update`. It stays inactive,
  because by the time it is checked `/system-update` has already been removed:
  by `pk-offline-update`, or by preflight when postponing. `update-finish`
  removes it too, as a safeguard.

### 3.4 `own-disk`: the one write-target rule (D3)

`/usr/lib/flint/own-disk` prints the stable path of the disk Flint is running
from, or fails. Every boot-code writer calls it: `install-bootloader --self`,
preflight, and Back up Flint's exclusion rule. It never uses a configured device
name, a label or a UUID alone.

It follows the kernel's own device links, never names or IDs:

1. the mounted root → its encryption mapping → the one partition underneath;
2. that partition's disk, and the kernel's per-start number for it (`diskseq`);
3. then it refuses unless partition 1 is a BIOS boot partition, 2 an ESP, the root
   is partition 4, and `/boot`, if mounted, is partition 3 of the same disk.

It prints `/dev/disk/by-diskseq/<N>`, or with `--part 1` to `--part 4` that
partition. `--ignore-boot` skips the `/boot` check, for callers that run while
`/boot` is being changed. It never compares UUIDs, because two copies of one image
have the same ones.

- The disk is found from the *running* root, so a second Flint stick, a backup
  stick or the host's disk can't be chosen, even when their UUIDs are identical.
- `diskseq` is a per-boot counter the kernel never reuses, so a stick that is
  replugged gets a new number, and an old path stops working instead of pointing
  at another device (`backup.md` §6 uses the same rule).
- `/boot` and the ESP are found in `/etc/fstab` by `PARTUUID` (the partition's own
  ID), which first setup makes unique per stick. `install-bootloader` doesn't rely
  on the fstab for the ESP: it opens partition 2 of `own-disk` itself (§5.1).
- **Needs a test (UP-12):** the `/dev/disk/by-diskseq/<N>-part<K>` links on
  Debian 13, with one stick and with two identical ones.

### 3.5 `update-preflight`

`/usr/lib/flint/update-preflight` runs as root in `system-update.target`, before
any package changes. In order:

1. **Save the action.** It copies the action (`reboot` or `power-off`) from
   `/var/lib/PackageKit/offline-update-action` to
   `/var/lib/flint/updates/after`, writing a temporary file, syncing it and
   renaming it. Only then does it delete PackageKit's file, so
   `pk-offline-update` won't reboot by itself. It also keeps its own copy of the
   list of prepared packages, because PackageKit deletes its list early and the
   repair (§6) needs it. If PackageKit's file is already
   gone (a pull during an earlier attempt), it keeps the saved value, or uses
   `reboot` if there is none. If GRUB's `flint_tries` is at least two, an
   earlier start never finished. In that case a saved `power-off` becomes
   `reboot` so that switching on after an interrupted password prompt leads
   back to work, even if the battery is too low to install updates. If the
   count is unavailable, the saved choice stands.
   It then replaces the "chosen" note with `rearm`. If
   this start is cut off, the next one goes to the desktop and offers the updates
   again.
2. **Setup in progress.** If `/var/lib/flint/handover/active` exists
   (first-boot-handover), it postpones with no message.
3. **Own disk.** It runs `own-disk`. If that fails, it postpones with P-5 and U-7.
4. **Battery.** It reads `/sys/class/power_supply/*`. If any `type=Battery` has
   `capacity` < 30 and no `Mains` or `USB` supply is `online=1`, it postpones
   with P-3 and U-4. Batteries of mice, keyboards and phones (`scope=Device`)
   don't count. A PC with no battery passes. Test builds read
   `/etc/flint/test-battery` instead (UP-8).
5. **Unfinished dpkg work.** `flint-update-repair.service` is ordered before
   this unit (§6), so dpkg is consistent here. If `dpkg --audit` still reports
   something, it postpones with U-3, because repair already failed. It also
   postpones while a repair still needs the internet (U-2), and while the last
   Undo isn't finished (U-6).
6. **Kernel tidy.** It keeps the running kernel (`uname -r`), the last kernel
   that started properly (`/var/lib/flint/kernel-ok`), the newest installed
   kernel, and the newest of Debian's standard kernels (6.12; the default kernel
   comes from backports, and the standard one stays as a way out, decisions M1).
   It purges every other `linux-image-*` package with `dpkg --purge`. Not with
   `apt`: an apt run in between makes PackageKit forget the prepared update.

   PackageKit never removes kernels, and Discover doesn't autoremove, so without
   this step `/boot` fills up.
7. **Room in `/boot`.** If the prepared update brings *k* new kernels, it needs
   `df /boot` available ≥ *k* × 180 MiB + 200 MiB. If that fails, it purges down
   to {running, newest} and checks again. If it still fails, it postpones with
   P-9 and U-6, because that is a Flint sizing fault.
8. **Space and snapshot.** See §8.2. It takes the snapshot, installs without
   one (U-8), or postpones (P-4, U-5).
9. **Fast writing.** With a snapshot, it switches on fast writing for this one
   installation (§3.8).
10. It exits 0.

**To postpone**, preflight:

- removes `/system-update`;
- writes `/var/lib/flint/updates/rearm`;
- writes the notice (§10);
- shows the P message for 8 seconds;
- exits 75. `update-finish` then carries out the saved action.

On the next start, `flint-update-rearm.service` (only if the rearm file exists)
runs `update-rearm`, which puts PackageKit's two files back itself: the list of
prepared packages from Flint's copy, and the "updates are ready" state. The logout
greeter then offers "Install Updates and Restart" again. (`pkcon offline-trigger`
can't do this: it needs a prepared list that PackageKit has often already
deleted.) If the downloaded packages are gone or the list no longer fits, it
drops the update, and the App Store offers it again as a normal update. **Needs a
test (UP-8):** confirm that the greeter offers the install buttons after a rearm.

### 3.6 `update-finish`

In order:

1. switches fast writing off and forces everything to the stick (one `sync`);
2. if the installation failed or stopped half-way, runs the repair (§6) straight
   away. If some of the updates still aren't installed, it prepares them again for
   the next "Install Updates and Restart" and posts U-19;
3. checks the start-up files with `install-bootloader --self --check` (§5).
   On failure it runs the repair. If that fails too, the repair marker and
   downloads stay and the restart screen skips the success message.
4. deletes the downloaded packages after a complete run.
5. carries out the saved choice: power-off; or a soft restart with the splash kept
   on screen (`plymouth quit --retain-splash`, then `soft-reboot.target`); or one
   full restart if the running kernel's own files were replaced (§3.1).

A **soft restart** (systemd 257, `systemd-soft-reboot.service(8)`) shuts down
every program and starts them again on the same kernel. It skips the firmware,
GRUB and the initramfs, so the encrypted system stays open and no password is
asked for. `/run` survives. A new kernel runs from the next full start. U-14 asks
for that restart if the running kernel is older than the newest installed one for
7 days. The old kernel works with the updated system in the meantime, because
Debian keeps its modules and the kernel tidy never removes it.

**Needs a test (UP-13):**

- check that soft-reboot works with a LUKS2 root on dm-crypt opened in the
  initramfs, i.e. that `systemd-cryptsetup@luks-….service` stopping doesn't fail
  the transition;
- check that SDDM, NetworkManager and the user session come up normally.

If any of that fails, the fallback is `systemctl reboot` (one more password
prompt).

### 3.7 Updates waiting, app installs and Flatpak

- **Updates waiting.** A plain Restart or Shut Down cancels the prepared update,
  but it stays downloaded. If `prepared-update` is older than 7 days, the daily
  job posts U-10.
- **App installs.** The App Store installs apt apps straight away. That isn't an update, and
  the user expects to use the app straight away. A pull during an install is
  handled by the same repair (§6).
- **The makers' apps at the first online start** (decisions O8,
  `/usr/lib/flint/first-apps`) are installed the same way: straight away, apt's
  lock, the `dpkg-running` note, no undo copy. So "Undo the last update" never
  removes them; an Undo to a copy from before they arrived also takes back the
  job's notes (`/var/lib/flint/first-apps` is the one folder of Flint's own that
  comes from the copy), and it installs them again when next online. It waits while an update
  is armed for the restart (installing would drop it) or a backup runs.
  If dpkg is left half finished, Flint writes both `dpkg-running` and
  `repair-online` before starting the repair. Further installs wait for it.
- **New versions of the makers' apps** (decisions E13, `/usr/lib/flint/app-updates`,
  `flint-app-updates.timer`): Brave, Signal, Element, Proton Mail and Proton Pass
  are updated in the background once a day, the same way: without a restart and
  without an undo copy. "Undo the last update" stays sound: it brings back the
  versions of the day its copy was made, and this job brings the new ones again
  the same day (that also helps apps that refuse to open files of a newer version
  of themselves). It waits during a backup, on a metered connection, with
  less than 3 GB free, or while an update is armed, postponed or under repair.
  A download alone doesn't hold up the job. While PackageKit has a prepared
  list, this job's apt reads a private view of the usual configuration
  without Debian's `20packagekit` hook. Even refreshing a maker's list would
  otherwise send `StateHasChanged` and clear the entire download list. All
  other hooks still run, including the ones for repair. Flint removes installed
  versions from both prepared lists and keeps the remaining entries' age.
  An open app waits (except Brave), as does a connected Proton VPN or an
  update that needs other packages. After an attempted install Flint
  checks that each planned package is fully installed at the planned version
  or newer. On failure it keeps the downloads and leaves the day open for
  another try when the hourly timer next runs.
- **Flatpak.** Discover's Flatpak backend updates online even in offline mode.
  Flatpak writes objects into its OSTree repository and switches the app's
  deployment in one rename, so a pull leaves either the old or the new version.
  **Needs a test (UP-16):** kill the VM during a Flatpak runtime update, then
  check `flatpak repair --system --dry-run` and that the app starts. If it
  breaks, `flatpak repair --system` must be added to the repair (§6); nothing
  repairs a half-written Flatpak app today.

### 3.8 Fast writing during the installation

`dpkg` (Debian's installer) normally forces every file to the disk before it goes
on. On a cheap USB stick that makes an ordinary update take many times longer, and
each forced write wears the flash. So:

- **Only during the installation at start-up, and only if an undo copy was just
  made,** preflight puts `force-unsafe-io` into dpkg's configuration (a
  temporary file, `95flint-fast`). Installing an app from the desktop always uses
  the careful way.
- At the end, `update-finish` forces everything out once and removes the file.
- **If the power goes or the stick is pulled meanwhile,** files can be missing or
  empty although dpkg lists them as installed. A note on the stick (`fast`) says
  so. At the next start the repair compares every package of that update with its
  checksums (`dpkg --verify`) and installs the damaged ones again from the
  downloaded packages, or online if they are gone.
- The list of packages to check (`check-list`) is saved, forced out and read back
  first; without it, dpkg writes the careful way. Until those checks have been
  done, also when they need the internet, no further updates are installed.
- The start-up files are not part of this: the wrappers in §4.3 and
  `install-bootloader` always force their files out before renaming them.

How long an update takes on a cheap stick has not been measured yet (test UP-1 on
a real stick, W5.2). dpkg still waits for the stick about 15 to 20 times per package
for its own notes, whatever this setting says, so a large update may take 5 to 20
minutes there (an estimate). `update-finish` writes the times of each update to the
log: `journalctl -u packagekit-offline-update | grep took`.

---

## 4. `/boot`: size, kernels and atomic writes

### 4.1 Keep `/boot` as ext4, outside LUKS, and make it 2 GiB

- **Outside LUKS.**
  - GRUB 2.12 can't unlock the LUKS2 argon2id slot that the password design
    uses.
  - Putting `/boot` inside LUKS would add a GRUB password prompt, with no
    keyboard-layout support, before the Plymouth one.
  - Integrity of `/boot` is covered by Secure Boot (shim → GRUB → kernel) and
    by the fact that the initramfs holds no secret after handover.
- **ext4, not btrfs.** ext4 is enough, because the atomic-rename writers below
  give the needed safety, and GRUB reads ext4 robustly.
- **Size.** The 2 GiB budget, using the dracut initramfs from M2:

| Item | Size |
|---|---|
| Up to 3 kernels kept (running, last good, newest) × (vmlinuz 10 MB + initrd ~136 MB + config/System.map 10 MB) | ~470 MB |
| One new kernel arriving in an update | ~160 MB |
| One `.flint-new` initrd while it is being rebuilt | ~140 MB |
| Back up Flint staging (`backup.md` §8.3; new kernel files only) | ~160 MB |
| GRUB modules, fonts, theme, grubenv, LUKS header copy (password design) | ~50 MB |
| **Total worst case** | **~980 MB** |

2 GiB leaves about 50 % headroom for initramfs growth. Shrinking the initramfs
(audit 4 H6/T9) adds more headroom but isn't needed.

### 4.2 The kernel-ok record

`flint-boot-ok.service` (§7.4) writes the running kernel's name to
`/var/lib/flint/kernel-ok` once a start has worked. The kernel tidy (§3.5 step 6)
never removes that kernel.

### 4.3 Atomic initramfs and `grub.cfg` (H6, M3)

**Why it's needed.**

- **The initramfs.** dracut 106 builds into a temporary directory and then
  copies onto the output with `cp --reflink=auto`, which truncates and rewrites
  the existing file. It runs `rm -f` on the output if the copy fails
  (`dracut.sh` around line 2673). Debian's trigger (`dracut.triggers`:
  `interest-await update-initramfs`) rebuilds the *newest* kernel's initramfs
  whenever cryptsetup, systemd or another hooked package updates
  (`debian/dracut.postinst`). So a pull during an ordinary update can truncate
  the initramfs that GRUB boots by default.
- **`grub.cfg`.** `grub-mkconfig` writes `grub.cfg.new` and then runs
  `cat grub.cfg.new > grub.cfg` (`util/grub-mkconfig.in`), which is also an
  in-place rewrite.

**Fix: two wrappers** in the package `flint-boot`, which takes the two names over
with `dpkg-divert` (Debian's way for one package to move another's file aside) and
gives them back when it is removed. Debian's own programs become
`/usr/bin/dracut.distrib` and `/usr/sbin/update-grub.distrib`.

Debian's `/etc/kernel/postinst.d/dracut` runs `dracut -q --force
$bootdir/initrd.img-$version $version` through `PATH`. `zz-update-grub` (shipped
by grub2-common, like `update-grub`) runs `update-grub`. The grub-efi postinst
also ends with `update-grub` (`debian/postinst.in` line 791). So every Debian
path, plus `flint-theme`'s `update-boot-splash` and `update-boot-menu` and the
build hook `90-initramfs.sh`, goes through the wrappers.

**`/usr/bin/dracut`** builds `/boot/initrd.img-X` as `initrd.img-X.flint-new`,
after checking that `/boot` is mounted and has room (1.3 times the old file),
forces it to the stick, and renames it over the old one. Only one build runs at a
time (`/run/flint/locks/initramfs`). Any other use of `dracut` is passed straight
through.

- The previous initramfs is never deleted or truncated: if anything fails, the
  old file stays, and the script exits non-zero.
- When this runs from dpkg, the kernel package stays half-configured, so the
  repair at the next start runs it again (§6).
- `/boot` is ext4 with the default `data=ordered`. `rename(2)` over an existing
  file is atomic, and the explicit `sync` of the new file before the rename makes
  the new contents durable first.

**`/usr/sbin/update-grub`** writes the new menu to `grub.cfg.flint-new`, has
`check-grub-cfg` judge it, forces it out and renames it into place. If anything is
wrong it keeps the old menu, says so in the log and still reports success, because
a failed status would make Debian's package scripts stop half-way. A caller that
must know sets `FLINT_STRICT=1` and then gets exit code 4 (the handover and
`boot-once` do). One lock, `/run/flint/locks/boot`, keeps menu changes, one-time
starts and `install-bootloader` from overlapping.

All of Flint's own locks are in `/run/flint/locks`, a folder only root can enter, and
every wait for one has a time limit. Linux lets anyone who can open a file, even just
to read it, hold a lock on it, so a readable lock file would let any program stop
updates and repairs (security review, finding 6).

**`check-grub-cfg`** is a short awk script. It accepts the file only if every
`menuentry` that has a `linux /vmlinuz-X` line also has an `initrd
/initrd.img-X` line, and both files exist in `/boot` with a non-zero size.

The reason: during one dpkg run, `linux-image-NEW` can be unpacked
(`/boot/vmlinuz-NEW` present) while another package's postinst (grub-efi-amd64,
`flint-theme`) runs `update-grub` *before* `linux-image-NEW` is configured and
its initramfs exists. Debian's `10_linux` would then write a default entry with
no initrd, and the next start would panic without unlocking. With the check, the
old menu stays until `zz-update-grub` runs after dracut, in the same kernel
postinst (`postinst.d` runs in name order: `dracut` before `zz-update-grub`).

---

## 5. Boot code on the ESP and for BIOS

### 5.1 One writer: `/usr/lib/flint/install-bootloader`

Back up Flint uses the same helper (`backup.md` §8.6). Modes:

- `--self`: the running stick, via `own-disk`.
- `--disk D --boot B --esp E`: the build, Back up Flint and the rescue.
- `--check`: compares every start-up file on the stick with the package's file and
  rewrites only what differs.
- `--force`: rewrites everything.

The ESP isn't mounted anywhere other programs can see while this runs: the helper
mounts partition 2 privately (`/run/flint/esp`, in its own mount namespace), so a
half-written ESP is never visible and the automount in §5.4 isn't involved. If the
ESP won't mount, it runs `fsck.fat -a` on it once and tries again.

**Keeping Debian's scripts off the ESP.**

- The grub-efi-amd64 postinst runs `grub-install` only if
  `/boot/grub/x86_64-efi/core.efi` exists (`debian/postinst.in` line 738).
  Flint's build no longer runs `grub-install --target=x86_64-efi`, so
  `core.efi` never exists, and `install-bootloader` deletes it if an older image
  has one.
- shim-signed's postinst acts only if `/boot/efi/EFI/$bootloader_id` exists,
  that is `EFI/flint` (shim-signed 1.51~1+deb13u1 `debian/postinst`).
  `install-bootloader` deletes `EFI/flint/` if present.
- `debconf` keeps `grub2/update_nvram` and `grub2/force_efi_extra_removable` at
  "false", set at build and again by `flint-boot`'s own package script.
- Debian's scripts then never write the ESP. Debian keeps only
  `/boot/grub/unicode.pf2` and `update-grub`, which the wrappers make safe.

**Why not Debian's way (audit L2's fix).** Debian's `grub-install` copies with
`O_TRUNC` in place. In the removable path it writes shim (`BOOTX64.EFI`) before
`grubx64.efi` (`util/grub-install.c`). It installs `fbx64.efi` when NVRAM
updates are on, and it doesn't refresh the removable `grub.cfg` stub
(`--force-extra-removable`). A pull in the middle leaves a truncated file at the
one path the firmware boots.

**What it does:**

```text
1. Find the target: own-disk, or the disk given. Take /run/flint/locks/boot.
2. Check that the source packages are installed and undamaged (dpkg --verify:
   shim-signed, shim-helpers-amd64-signed, grub-efi-amd64-signed,
   grub-efi-amd64-bin, grub-pc-bin).
3. Compare the packages' versions with the record on the ESP,
   EFI/BOOT/flint-bootloader.txt. Copy if a file is missing or different, or the
   package is newer. Never go back to an older version (after an Undo, §7).
4. If the shim on the stick carries Microsoft's 2023 signature, refuse a new one
   that lacks it (U-3). If the new one lacks the 2011 signature and the old one
   had it, take it and post U-18 (§16.1).
5. Copy, each as file.new → force out → rename, in this order:
   GRUB's modules and font (on /boot), grubx64.efi, mmx64.efi (MokManager),
   the three-line EFI/BOOT/grub.cfg that finds /boot, and BOOTX64.EFI (shim) last.
   Then remove fbx64.efi, BOOTX64.CSV and EFI/flint, and write the record.
6. BIOS start-up code (§5.3).
7. Update the list of checksums (§16.3).
```

- **Order.** GRUB goes first and shim last. A pull between the two leaves a new
  `grubx64.efi` behind the old shim, which still verifies Debian-signed GRUB.
  It never leaves a new shim without its GRUB. **Needs a test (UP-14):** boot the
  old shim with the new GRUB under Secure Boot.
- **Renames on FAT.** On vfat, a rename over an existing name rewrites directory
  entries. The `flush` mount option and the explicit syncs make each step
  durable. **Needs a test (UP-14):** use `dm-log-writes` (or a kill loop with the
  QMP `quit` command) during step 5e to check that `BOOTX64.EFI` is always
  either the old or the new file, never missing. If a gap is found, the recovery
  is starting from a spare stick and repairing the main one from there (§16.4). The risk window is
  milliseconds, a few times a year.
- **No NVRAM writes.** The helper never runs a command that writes NVRAM.
  `fbx64.efi` is absent, so shim's fallback never creates a `Boot####` entry on
  a host PC. Test UP-19 compares the OVMF variable store before and after.
- **Which modules GRUB loads.** **Needs a test (UP-14):** with Secure Boot off,
  find which modules the signed GRUB loads from `/boot/grub/x86_64-efi` for
  Flint's menu and theme (`set debug=modules`). If it loads none, step 5a is
  optional.

### 5.2 When it runs

| When | How |
|---|---|
| After every dpkg run | `/etc/apt/apt.conf.d/80flint-boot` (package `flint-boot`) runs `install-bootloader --self --quiet`. Done in well under a second if nothing changed; a failure never fails the update |
| After an offline update | `update-finish` (§3.6) |
| After an interrupted update | `update-repair` (§6) runs `install-bootloader --self --check` before the sign-in screen |
| 4 minutes after each start, in the background | `flint-boot-verify` (§16.3) finishes an interrupted run and puts Flint's files back if any of them changed |
| At build | `build.sh`, with `--disk … --boot … --esp … --force` |
| Back up Flint | `backup.md` §8.6, with `--disk` |

### 5.3 BIOS core (L3)

Step 6 of `install-bootloader` runs `grub-install --target=i386-pc` when
`/boot/grub/flint-bios.version` doesn't match. That record holds the version of
`grub-pc-bin` **and** the ID of the `/boot` filesystem, because the BIOS code has
that ID built in and first setup changes it.

- **Target.** The disk is `/dev/disk/by-diskseq/<N>` from `own-disk`, never `/dev/sdX`
  or a debconf device list.
- **What it writes.** `grub-install` writes `boot.img` into the protective MBR's
  first 440 bytes, `core.img` into partition 1, and modules into
  `/boot/grub/i386-pc`. The version record is written last, so an interrupted
  run is redone at the next start.
- **Risk window.** A pull during these roughly 2 seconds can leave old core and
  new modules, which breaks only BIOS starts. UEFI starts still work and repair
  the BIOS core.
- **Pin.** `config/apt/flint.pref` has:

  ```text
  Package: grub-pc
  Pin: release *
  Pin-Priority: -1
  ```

  This stops `grub-pc`'s postinst (`grub-pc/install_devices`) from ever choosing
  a disk.

### 5.4 Mount options (L4)

`/etc/fstab` (written by `build.sh`, and again by first setup with the stick's own
IDs):

```text
PARTUUID=<boot>  /boot      ext4  noatime,nofail                                                         0 2
PARTUUID=<esp>   /boot/efi  vfat  umask=0077,noatime,flush,noauto,nofail,x-systemd.automount,x-systemd.idle-timeout=60  0 2
```

- The ESP is mounted only while something touches it, and is unmounted (clean
  FAT dirty bit) 60 seconds after.
- A damaged ESP or `/boot` no longer stops the start at a locked emergency
  shell.
- Because of `nofail`, every writer checks `mountpoint -q /boot` before writing
  (§4.3).

---

## 6. Automatic repair after an interruption (H6, M3)

### 6.1 What marks an interruption

`/etc/apt/apt.conf.d/80flint-updates` makes every dpkg run leave a marker,
`/var/lib/flint/updates/dpkg-running`, and removes it at the end.

apt runs these around its dpkg calls (`apt-pkg/deb/dpkgpm.cc`, `RunScripts`).
PackageKit's apt backend uses the same libapt-pkg package manager, so the hooks
run for Discover too. **Needs a test (UP-17).** `Post-Invoke` is not run when
dpkg fails, so the marker stays, which is the intended behaviour.

`flint-update-repair.service` runs only if **one** of these exists, so a normal
start costs nothing:

- the marker;
- the "fast writing" note (§3.8);
- PackageKit's results file, and it says the run didn't complete;
- a file whose name is all digits in `/var/lib/dpkg/updates/`. This is the
  test apt 3.0.4 uses before refusing with "dpkg was interrupted, you must
  manually run 'dpkg --configure -a'" (`apt-pkg/deb/debsystem.cc`, `Lock`).

The slower full check (`dpkg --audit`) is part of the daily job. Damaged start-up
files without an interrupted update are found by `flint-boot-verify` (§16.3).

### 6.2 The unit

`/usr/lib/systemd/system/flint-update-repair.service` runs after the filesystems are
mounted and after `flint-after-undo`, and before the sign-in screen, PackageKit and
the offline update. It has no time limit.

### 6.3 What `update-repair` does

All steps are non-interactive (`DEBIAN_FRONTEND=noninteractive`,
`--force-confdef --force-confold`, as PackageKit's own non-interactive
transactions do):

```text
1. Show P-2.
2. dpkg --configure -a: finish what was unpacked.
3. Finish half-done removals.
4. apt-get --no-download -f install, then install again every package that is
   half-installed, from the downloaded files.
5. dpkg --configure -a again.
6. If fast writing was on (§3.8): check every package of this update against its
   checksums and install the damaged ones again. Also when the files are empty
   settings files.
7. dpkg --audit must now be clean. If not: U-2, and try again online.
8. Build any missing initramfs, update-grub, install-bootloader --check.
9. Remove the markers and PackageKit's results file.
10. If some of the prepared updates still aren't installed, prepare them again
    (§3.5) for the next "Install Updates and Restart". Otherwise delete the
    downloads, and post U-1 if anything had been cut off.
```

- **Why steps 2–5.** PackageKit's own "Repair System" (the button in Plasma's
  "Failed Offline Update" notice) only runs apt's problem resolver (`fixBroken`
  in the apt backend). It never runs `dpkg --configure -a`, so it can't fix the
  usual case. Flint deletes the results file in step 9, so that notice doesn't
  appear after Flint has repaired things.
- **Where the packages come from.** The packages being installed are still in
  `/var/cache/apt/archives`, because the install never finished and the clean
  in §3.6 didn't run. The clock-power-health design's
  `APT::Keep-Downloaded-Packages "false"` deletes downloads only after a
  successful run. **Needs a test (UP-4):** check that `--no-download
  --reinstall` picks up the cached `.deb` files.
- **If any step fails**, it touches `/var/lib/flint/updates/repair-online`,
  posts U-2 and lets the start continue. Most of the system is usually fine,
  because dpkg configures packages in dependency order.
- **`flint-update-repair-online.service`** (`ConditionPathExists=` that file,
  `After=network-online.target`, `Wants=network-online.target`) runs
  `apt-get update` and then steps 2–10 *with* downloading. On success it posts
  U-1. On failure it posts U-3, which offers Undo when an Undo snapshot exists.
- **`--inline`** is the same procedure, run from `update-finish` after a failed
  offline transaction.

---

## 7. Undo the last update and kernel fallback (last resort, no terminal)

### 7.1 The snapshot

Preflight (§3.5 step 8) runs `undo-copies create`. It makes a read-only snapshot of
`/` named `/.snapshots/updates/update-<date>-<time>`, writes `<name>.info` beside it
(the running kernel, time and sequence number), and runs `update-grub`, which
adds the Undo entry (§7.3). The sequence number puts new copies in creation
order even when moving to a PC with an earlier clock. Older copies without
a sequence number keep their date order. A name already in use is skipped.

- `@snapshots` is already mounted at `/.snapshots` (from `build.sh`). A snapshot
  without its `.info` file is incomplete and is deleted by the tidy (§8.1).
- The snapshot is taken *after* the kernel tidy, so it matches `/boot` at that
  moment.
- **Downloads are left out of the snapshot.** `/var/cache/apt/archives` becomes
  a nested btrfs subvolume, created by the build. Snapshots of `@` don't include
  nested subvolumes, so the downloaded `.deb` files aren't pinned for 30 days.
  If the subvolume is missing after an Undo, `flint-after-undo` recreates it.
- **Flatpak apps stay inside `@`.** Undo therefore also returns Flatpak apps to
  their state at the snapshot. A separate subvolume would change Back up Flint's
  layout (`backup.md` sends `@` and `@home` only), so this design doesn't make
  one.

### 7.2 The swap: `flint-undo-swap`

The same script runs in two places:

- in the initramfs, from the start-up menu (the dracut module `91flint-undo`),
  where it runs from the *old* kernel's initramfs, independent of a possibly
  broken `@`;
- from the Start menu, through the desktop restart in §7.5. This uses the
  same initramfs path.

In order: it refuses a copy that doesn't exist, is incomplete or was already used;
leaves a note (`undo-started`) so a cut-off Undo is tidied later; makes a writable
copy of the snapshot beside the current system; carries over the things below;
swaps the two in **one** step (`exch`); keeps the undone system as
`undone-<date>` for 7 days; and marks the copy as used.
The swap also checks whether the running system already is that copy, so
retrying after a cut just after the exchange leaves the kept system intact.
If the copy is missing or the swap fails and the filesystem is writable,
the startup helper leaves `undo-failed` on the system that will start.

- **What is carried over.** Accounts and passwords, Wi-Fi networks, Bluetooth
  pairings, the keyboard layout, the time zone and clock setting, `/etc/flint` and
  all of Flint's own state in `/var/lib/flint` (handover, backup, health) are
  copied from the current system into the restored one. Waiting updates are not:
  the App Store offers them again. `@home` is a separate subvolume and is never
  touched. Snapshot keys for Back up Flint live in `@snapshots` and are kept.
- **`exch`** comes from util-linux-extra, which `backup.md` §13 already ships;
  coreutils 9.7 `mv --exchange` is equivalent. Renaming or moving a subvolume's
  directory entry is allowed in btrfs even across subvolumes: the EXDEV check in
  `btrfs_rename` applies only to non-subvolume inodes. **Needs a test (UP-9):**
  check that `RENAME_EXCHANGE` on two top-level subvolumes works on the trixie
  kernel, both in the initramfs and on a running system.
- **Interruptions.** The only step that changes what boots is the `exch`, which
  is one rename. Before it, the old `@` is untouched. After it, the restored `@`
  is in place. The pending `mv` and `.used` are finished by `flint-after-undo`,
  which sees a leftover `@.undo`.

**In the initramfs:** the dracut module `91flint-undo` adds `flint-undo.service`,
which runs only with `flint.undo=<name>` on the kernel command line, after the
encryption is open and before the system is mounted. It shows P-6, finds the
encrypted container from the command line and runs `flint-undo-swap` on it.

**Needs a test (UP-9):** check the unit's ordering in the trixie initramfs: the
LUKS device is open, and `sysroot.mount` waits for the swap.

### 7.3 Start-up menu entries

All entries are written by `flint-boot`'s scripts in `/etc/grub.d`. They build the
entry the way Debian's `10_linux` does (the same `/boot` search, the same kernel
options), through the shared `grub-entry.sh`.

| ID | Written by | When | Adds to the normal command line |
|---|---|---|---|
| `flint-setup` | `05_flint` | first setup, until the new password is proven | `rd.luks.key=…:/etc/flint/factory.key`, `flint.setup=factory` |
| `flint-proof` | `05_flint` | first setup is waiting for the password to be typed | `tries=4` (3 typed attempts; W0.2), `flint.proof=handover` |
| `flint-check` | `11_flint` | a password change is waiting for its check | `tries=4`, `flint.proof=change flint.hint=changed`, `flint.kbd=<new>` if the layout changes |
| `flint-previous` | `41_flint` | there is a second kernel: the one `kernel-ok` names, or else the next newest (on a new stick Debian 13's own 6.12) | that kernel, `flint.fallback=1` |
| `flint-undo` | `41_flint` | a usable undo copy exists: complete, unused, at most 30 days old, its kernel still in `/boot` | that kernel, `flint.undo=<name>` |
| `flint-safe-graphics` | `41_flint` | always ("Flint with basic graphics") | `nomodeset` (or `module_blacklist=nouveau` on a PC remembered as having two graphics chips), `flint.safegfx=1` |

`flint-check` comes after the normal entry on purpose: in `05_flint` it would be the
first entry and so the default. `flint-setup` is the default during first setup by
name: the shipped image has `saved_entry=flint-setup`. The titles say
"Flint with the previous version of Linux (<version>)" and "Undo the last update
(back to <date>)", with the date in figures because GRUB's font may lack other
scripts. `/etc/default/grub.d/40-flint-boot.cfg` sets `GRUB_DEFAULT=saved` for
good. With no `saved_entry`, that is the first entry (the newest kernel).

**The start counter.** `01_flint_tries` counts starts in GRUB's small settings file
(`grubenv`); a start that works sets it back (§7.4). GRUB's language can't
calculate, so the steps are written out:

| Start | What GRUB does |
|---|---|
| 1st and 2nd | starts as usual |
| 3rd in a row that didn't work | shows the menu for 10 seconds, then starts `flint-previous`, or `flint-safe-graphics` if there is no previous kernel |
| 4th | the other of the two; after that they alternate |

- If Flint is already staying on the previous kernel, the order is swapped: that
  kernel is the one that isn't starting.
- Starts armed with `boot-once` (a password check, an Undo) don't count.
- During first setup the counter runs too, and its fallback is setup's own entry
  with basic graphics, because no other entry can open the stick yet.
- A start abandoned at the password prompt counts as one that didn't work. That's
  why nothing GRUB chooses because of the count is kept by itself (§7.4).
- Only GRUB and `flint-boot-ok` write `grubenv` at a start: Debian's `grub-common.service`
  (it removes `recordfail`, which Flint doesn't use) is masked (`hooks/20-services.sh`).

**Basic graphics per kind of PC.** GRUB reads the PC's maker and model from its
firmware and looks in `/boot/grub/flint-graphics/` for `<maker>/<model>.basic` or
`<maker>/<model>.hybrid`. If one exists, every normal, previous and setup entry gets
basic graphics. *(Changed 2026-12-12, decisions D11: was the PC's own ID, which
whoever finds the stick could have read.)* `pc-graphics` writes and removes these
files:

- The graphics watchdog (`research/hardware-compatibility.md` §1.5) writes one when
  Flint started but showed no picture, and then restarts the PC. On a laptop with
  two graphics chips, one of them NVIDIA, it first tries `hybrid` (only the NVIDIA
  driver off), then `basic`.
- The person can, with "Always use basic graphics on this PC" in the notice (below).
  A start that came through `flint-safe-graphics` by itself writes none.
  *(Changed 2026-12-12, decisions D11.)*
- A PC whose maker or model is empty, a placeholder ("To be filled by O.E.M.") or
  can't be a file name isn't stored. It gets the one-time fallback only.
- All PCs of that model get basic graphics then, which is nearly always right: the
  same model has the same graphics.
- `/boot` isn't encrypted, so whoever finds the stick can read that some PC of this
  model **needed basic graphics**. No other PC is ever recorded, and files named
  after a PC's ID by earlier builds are deleted.
- With `nomodeset` there is no graphics driver in Debian's kernels, so the desktop
  and setup's screens run on X11 for that start (`basic-session`, decisions K7).
- After a new kernel arrives, every PC gets a fresh try by itself, except where the
  person chose basic graphics.

**The notice.** `graphics-notice` runs at every sign-in and speaks only when the start
is different (`flint.safegfx=1` or `flint.fallback=1`). It comes a few seconds after
the desktop and stays in the list of notifications, so the way back is always there:

| This start | Says | Buttons |
|---|---|---|
| basic graphics, remembered | **This PC is using basic graphics** — Its normal graphics didn't work with Flint. Everything works, but it may be slower, and only one screen can be used. … | Try normal graphics again |
| the same, chosen by the person | **This PC is using basic graphics** — You chose that. … | Use normal graphics again |
| basic graphics, because of the count or the menu | **Flint started with basic graphics this time** — The last starts didn't finish, or you chose it. … The next start uses normal graphics again. | Restart with normal graphics · Always use basic graphics on this PC |
| without the NVIDIA card | **This PC's NVIDIA graphics are switched off** — They didn't work with Flint, so it uses this PC's other graphics. … | Try them again |
| the previous kernel, though the newest has worked before | **Flint started with its previous version this time** — … The next start uses the newest version again. If that one doesn't start on this PC, keep the previous one. | Restart now · Keep the previous version |

The buttons need no password (`org.flint.graphics.policy`). U-20 isn't posted any more.

**Waiting for the drivers.** The start-up files have no graphics drivers, so they are
loaded from the stick after the password. `flint-graphics-ready.service` holds back
the sign-in and setup's screens until every graphics card has its driver, or nothing is
being looked for any more, or 30 seconds have passed.

### 7.4 Marking a good start: `flint-boot-ok`

*(Changed 2026-12-12 after the first real-PC trial, decisions D11.)*

`flint-boot-ok.service` starts with the desktop and looks every 3 seconds whether
there is **a picture**: a screen is connected, and the desktop's window manager
answers and its taskbar runs. (Where nobody is signed in by itself: the sign-in
screen. In setup: setup's screens. With basic graphics there is no driver that knows
whether a screen is connected.) `picture-lib.sh` holds this test; the watchdog uses it
too.

- After 15 seconds of picture it sets the start counter back. A PC that is switched
  off properly before that counts as good if there was a picture at all. In setup it
  also notes the kernel and ends.
- After 2 minutes
  - it writes `kernel-ok`;
  - if the start came through `flint-previous` and the newest kernel **has never
    worked**, it makes the previous one the default until the next kernel arrives
    (`saved_entry=flint-previous`) and posts U-15. If the newest has worked before,
    nothing is kept, and the notice in §7.3 offers it;
  - it runs `update-grub` if any of that changes the menu.

`/etc/kernel/postinst.d/zz-flint-default` clears `saved_entry` whenever a kernel
newer than every installed one arrives, so each new kernel gets a fresh try.

What the user sees in each case:

- **The newest kernel fails on this PC** (it hangs, or no USB): two starts
  don't finish, the third start picks the previous kernel by itself after a
  visible 10-second menu. If that kernel has never worked anywhere, Flint keeps
  using the previous one until the next kernel update (U-15); otherwise the notice
  offers to keep it.
- **Flint starts but the screen stays black:** the watchdog restarts the PC within
  about 90 seconds and Flint comes back with basic graphics, and says so. If even
  those show nothing, plain text says that Flint can't show its desktop on this PC,
  that the files are safe, and what to try.
- **Two starts abandoned at the password prompt** count the same way. The third then
  runs one kernel version older, says so, and the one after that is normal again.
- **A failure after the desktop has been up for 15 seconds** isn't
  detected. Undo remains for that case.

### 7.5 Start menu: "Undo the last update"

`undo-copies` puts the entry (`/usr/local/share/applications/org.flint.undo.desktop`)
into the Start menu while a usable undo copy exists, and takes it away afterwards.
It runs `pkexec /usr/lib/flint/undo-request` (polkit action `org.flint.undo`,
`auth_admin_keep`, so the user's own password is asked). The script:

1. Shows a `kdialog` confirmation (U-9a) with the date of the chosen copy.
2. Runs `boot-once flint-undo COPY --check` (§7.7) to prepare the menu.
3. Asks Plasma to restart. Open programs can ask about unsaved work.
   Cancelling leaves the next start and any waiting updates alone.
4. [Plasma runs its shutdown scripts](https://github.com/KDE/plasma-workspace/blob/v6.3.6/startkde/plasma-shutdown/shutdown.cpp#L85-L177)
   after the last chance to cancel. The hook for this restart waits while
   `undo_restart.py` runs `boot-once flint-undo COPY`. Only then does Flint
   take waiting updates off the next start. It saves the chosen copy's name
   in `undo-requested` in case startup can't record its own outcome. If
   arming fails, the note is cleared and U-23 explains what happened at sign-in.

### 7.6 After an Undo: `flint-after-undo.service`

Before the display manager the service runs if any of `undone`,
`undo-requested` or `undo-failed` is present. First `undo-outcome` compares
the requested copy with the one that started. It posts U-23 once for a
failed attempt and clears the request and failure notes. The startup menu
alone can't leave a note if the filesystem never mounts.

When `undone` exists the service then

1. moves a leftover `@.undo` to `@snapshots/updates/undone-*` and writes
   `.used`, if the swap was interrupted;
2. recreates the nested `/var/cache/apt/archives` subvolume if it is missing;
3. clears the old notes and sets the notice U-9 (only at the first try);
4. makes a menu without the kernels that came with the undone update
   (`FLINT_STRICT=1 update-grub`, which leaves out every kernel whose modules the
   system doesn't have), and only once that is checked and on the stick removes
   their `/boot/{vmlinuz,initrd.img}-X`. Then it builds any missing initramfs and
   makes the menu again;
5. runs `install-bootloader --self`. The ESP stays at its newer version
   because the helper never downgrades, and a newer shim and GRUB boot an older
   system fine;
6. removes the `undone` marker, **only if all of this worked**. Otherwise it runs
   again at the next start, and updates wait until it has worked (U-6). If Flint
   was started with the undone update's kernel, it restarts once.

### 7.7 `boot-once`: the only way to arm a one-time start (W0.2)

`grub-reboot` accepts any string. If the id is missing from `grub.cfg` (for
example `update-grub` ran before the state that makes `05_flint` emit it),
GRUB silently starts the default. W0.2 hit exactly this: six "proof" starts
were really factory-key starts. `/usr/lib/flint/boot-once <id>` (package
`flint-boot`):

1. takes the lock `/run/flint/locks/boot`;
2. runs `update-grub` if the entry is missing from `grub.cfg` or the menu is older
   than the state it depends on;
3. if the entry is still missing, exits 3 and does **not** arm anything; the caller
   shows an error instead of restarting;
4. otherwise arms it and reads `grubenv` back to be sure (exit 0; exit 1 means the
   settings file couldn't be written).

For Undo the entry must have exactly one `flint.undo=` argument naming the
chosen copy on its Linux line. Flint rebuilds a stale menu and checks again.
If the newest usable copy changed, it stops. With `--check` it stops before
arming the entry. `boot-once --clear` takes an armed entry back.

Callers: the handover (`flint-setup`, `flint-proof`), Change password (`flint-check`), Undo
(`flint-undo`). Nobody calls `grub-reboot` directly; a smoke check greps the
Flint packages for it (UP-26).

## 8. Snapshot retention, space and battery

### 8.1 Retention

`undo-copies` does this, in preflight (right after the new copy is made) and after
an Undo. While the person works, `flint-updates-daily` does it only if less than
8 GiB are free: taking a whole old system apart keeps a slow stick busy all over, and
the kernel does that work whatever priority the job has. (`flint-updates-daily`
starts 10 minutes after each start and then every 4 hours: Flint may be on for only an
hour a day, so a fixed time of day wouldn't do. It knows what it has already done
today.) It touches only names under `/.snapshots/updates/`. It never
touches `flint-space-reserve` or `flint-backup/` (clock-power-health §4.2,
`backup.md` §4).

It deletes:

- incomplete snapshots (no `.info`);
- `update-*` snapshots older than 30 days, keeping at most two including
  the protected copy below.
- `undone-*` older than 7 days;
- everything except the newest `update-*` when free space is below 3 GiB;
- everything when free space is below 1.5 GiB.

**Except** the copy from before the updates that haven't had a good full start yet
(§16.2). Its name is written down when it's made (`pending-copy`). It stays and
Undo offers it, whatever its age, and U-16 asks for a restart if room runs out.

It deletes with `btrfs subvolume delete --commit-after`, then runs
`update-grub`.

"Free space" is `btrfs filesystem usage -b /`, "Free (estimated)". Space freed
by deleting a subvolume appears only after the cleaner thread runs, so the next
check waits for `btrfs subvolume sync /`.

### 8.2 The space rule in preflight

`S` is the sum of `Installed-Size` (KiB) of the new versions in `prepared_ids`
(`apt-cache show "$name:$arch=$ver"`). The downloaded `.deb` files are already
on disk and are not counted.

| Free space (after the kernel tidy) | Action |
|---|---|
| ≥ S + 3 GiB | Take the snapshot and install |
| Otherwise: delete older Flint snapshots (as above) and measure again. ≥ S + 3 GiB | Take the snapshot and install |
| ≥ S/2 + 1.5 GiB | Install **without** a snapshot. U-8 tells the user that there's no undo copy this time |
| Less | Postpone with P-4 and U-5, naming how many GB to free: `S + 3 GiB − free`, rounded up to 0.1 GB |

The constants are starting values. Test UP-7 measures the real peak use of a
large update and adjusts them. The clock-power-health emergency reserve (1 GiB)
counts as used space, so it remains for the user.

### 8.3 Battery

See §3.5 step 4. The threshold of 30 % covers a typical kernel-plus-desktop
update of 5–15 minutes on a good USB 3 stick with plenty of margin. On a cheap stick
the time is not yet measured (§3.8; it may be several times longer, which 30 % of a
laptop battery still usually covers). The check happens
only once, before installing. If the battery dies during the install anyway, it
is a power loss and is repaired at the next start (§6). Lid-close suspend
during the install pauses it and is harmless. During `system-update.target`
logind usually isn't running, and then nothing happens on lid close at all.

---

## 9. A stick unused for a year or two

### 9.1 What can go wrong, and the answer

| Problem | Effect | Answer |
|---|---|---|
| Debian archive key | Debian signs with long-lived keys that are rotated through `debian-archive-keyring` stable updates. A stick a year or two old still trusts the current keys | Nothing to do. Test UP-10 builds from an old snapshot and updates |
| Vendor key expired (Proton VPN 2027-03-03, Element subkey 2027-03-15, Flathub 2027-06-14; Signal has no expiry and no keyring package) | apt reports `EXPKEYSIG` and ignores that source; the app stops updating, and Discover may show nothing | §9.2 and §9.3 |
| apt's algorithm policy (`/usr/share/apt/default-sequoia.config`: SHA-1 signatures refused since 2026-02-01, RSA-2048 allowed until 2030-02-01) | A vendor still signing with RSA-2048 after 2030 is rejected | The daily check reports it like an expired key (U-11) |
| Debian stops supporting trixie (regular support until about August 2028, LTS until about June 2030; exact dates from `distro-info-data`) | No more security updates | U-13, 90 days before the LTS end, read from `/usr/share/distro-info/debian.csv` (package `distro-info-data`, which stable updates refresh) |
| The suite moves to archive.debian.org | `apt update` fails | Same notice; Flint doesn't switch suites on its own (sources use the codename `trixie`, never `stable`) |
| Wrong clock | Release files "not valid yet" or "expired" | Clock design (clock-power-health §1) |
| SBAT or dbx revocation raised by a host PC | Secure Boot refuses the old shim or GRUB: "Security Policy Violation" | §9.4 |

### 9.2 Build gate and daily check

- **Build gate** (`build.sh`). For every
  `Signed-By` keyring and the Flathub key it runs `gpg --show-keys
  --with-colons`. A release build fails if a signing-capable key expires within
  45 days (dev builds only warn); below 120 days every build warns. Until
  2026-12-12 the one limit was 120 days.
  - On 2026-12-11 this **fails** for Proton VPN (82 days) and warns for Element and
    Flathub.
  - The fix is to fetch each vendor's refreshed key and record it in
    `config/apt/keys/README`.
- **Daily check** (`flint-updates-daily`; the parts that need the internet at most
  once a day):
  - `gpg --show-keys` on each source's keyrings: if all of a source's keys
    have expired or expire within 30 days, it posts U-11.
  - It asks each source separately, with apt in a temporary folder, whether it
    still answers with a valid signature. (The age of apt's own list files says
    nothing: apt leaves the date alone when nothing is new.) A source that failed on
    3 different days **and** hasn't worked for 30 days gets U-12.
  - Flathub's apps: §16.5.
  - **Needs a test (UP-11):** what the App Store shows when a source fails
    verification.

### 9.3 `flint-vendor-keys` (decision 5)

Not built yet: it needs Flint's own package source and the owner's signing key (task
W4.3, design in `flint-apt-repo.md`). The app makers' `.sources` files already list
the second keyring.

- **The package.** A small Flint package in Flint's own apt source, signed with
  Flint's own archive key (Ed25519; no expiry, or 10 years). Its keyring
  package `flint-archive-keyring` is in the image from the start.
- **What it ships.** `/usr/share/flint/keyrings/<vendor>.gpg` for Brave,
  Element, Proton VPN, Signal and Flathub.
- **How apt uses it.** Every vendor `.sources` file in the image lists two
  keyrings:

  ```text
  Signed-By: /usr/share/keyrings/element-io-archive-keyring.gpg /usr/share/flint/keyrings/element.gpg
  ```

  apt accepts a space-separated list (`sources.list(5)`, `Signed-By`). When a
  vendor's own key package stops updating, Flint's copy still verifies.
- **Flathub.** Its postinst runs `flatpak remote-modify --system
  --gpg-import=/usr/share/flint/keyrings/flathub.gpg flathub`.
- **Why it can always arrive.** Flint's own source is independent of every
  vendor key, so its updates arrive even when a vendor's key has expired.
- **Risk.** Flint's archive key becomes a root of trust for every stick. Keep it
  offline (on the owner's PC, never in CI), and sign with a passphrase.
- **What else it fixes.** The same source can deliver fixes to `flint-updates`,
  `flint-theme` and Flint's other packages, which until then only
  change with a new image.

**Needs a test (UP-11):** with `-rtc base=2027-03-10` on a stick that has the
current Proton key, confirm that Proton updates fail. After installing
`flint-vendor-keys` with a refreshed key, they must work again. Check whether
Flathub key rotation works through its metadata alone, or needs the import.

If decision 5 is declined, the only answer for an expired vendor key is a new
Flint stick. The U-11 text then says so honestly.

### 9.4 SBAT and "Security Policy Violation" (L2, L6)

- **The problem.** Windows Update and firmware updates raise a PC's `SbatLevel`
  and dbx. A Flint stick whose shim or GRUB is older than that PC's revocations
  is refused under Secure Boot.
- **What the user does.** Start Flint on any other PC, or on the same PC with
  Secure Boot turned off or in legacy/BIOS mode, connect to the internet, and
  run Update. `install-bootloader` installs the current shim and GRUB
  (Debian publishes them through stable updates), and the stick starts
  everywhere again. Exception: when the stick carries a shim signed only by
  Microsoft's 2023 certificate (after Debian's first such shim, §16.1) and the PC
  never got that certificate, updating Flint changes nothing; the PC needs Windows
  Update or its maker's firmware update, or Secure Boot off (proven in W0.7).
- **The spare path:** start from the spare, then Back up Flint's "Repair a Flint stick that won't
  start" writes current start-up code to the main stick (§16.4).
- **Wording.** Help's section "When a computer won't start Flint" carries the
  wording in §10.3. Three different screens lead there (W0.7 §5): the firmware's
  own refusal (in the test PC: "Access Denied"), shim's "SBAT self-check failed:
  Security Policy Violation" followed by power-off, and shim's "Verification
  failed: (0x1A) Security Violation" box followed by a countdown that comes back
  again and again (MokManager, shim's own key tool).
- **L6.** Booting Flint's shim on a PC with an *older* `SbatLevel` raises that
  PC's level. This is inherent to shim and can't be avoided while keeping Secure
  Boot support. SPEC "Host disks: hands off" names it as the one known
  host change, and UP-15 measures it. MokManager (`mmx64.efi`, shipped with shim)
  appears after a refused GRUB and would write `MokList` variables if the user
  enrolled anything there; Help tells the user not to press keys in it. Removing
  `mmx64.efi` would make shim fail in a different way that hasn't been tested, so it
  stays.
- **The Microsoft 2023 CA** (verified 2026-12-11, §16.1). The 2011 UEFI CA
  expired in June 2026. Existing signatures still verify (UEFI doesn't check
  time), but some 2024+ PCs trust only the 2023 CA (Debian bug #1112197).
  Debian 13.6 ships a shim signed with **both** CAs; shims Microsoft signs
  from now on carry only the 2023 CA. `install-bootloader` refuses to replace
  a 2023-signed shim with one that lacks the 2023 signature (§5.1 step 4),
  and the build fails unless the shipped shim carries both (§16.1).

### 9.5 Updaters outside apt (I4)

Brave's component updater is fine as is. Signal and Element ship electron-builder
`app-update.yml`, but their `.deb` builds update through apt. **Needs a test
(UP-18):** start each app from `/opt` with the clock set 60 days ahead, and with
a newer version in its apt source. No "update available" banner may appear, and
no download may start (watch `ss -tp` or the journal). If a banner appears, set
the app's documented setting to disable it in `/etc/skel` or through policy.

---

## 10. Every message the user can see

Rules: say what happened, what it means for the user, and the one thing to do.
Never say "error", "dpkg", "package" or "kernel". Never claim a guarantee the
design doesn't give.

### 10.1 Start-up screen (Plymouth)

`flint.plymouth` (in `flint-theme`) has a section for each: `[updates]` (P-1),
`[system-upgrade]` (P-2, the repair), `[firmware-upgrade]` (P-6, Undo: Flint never
updates firmware, so the name is free), and `[boot-up]`, which shows the
"updates will wait" lines for 8 seconds.

**Needs a test (UP-13):** confirm visually that the lines appear and that no
systemd status text leaks through.

| # | When | Title / text |
|---|---|---|
| P-1 | Offline update installing (existing `[updates]` section) | **Installing updates** — Please don't unplug Flint or turn off the computer. *(progress bar)* Line below: {Getting the updates ready / Installing updates: 37% / Preparing Flint's start-up files / Finishing the updates}, {n} minutes so far. Please don't unplug Flint or turn off the computer. |
| P-2 | Repair running (`[system-upgrade]`) | **Finishing an update** — Please don't unplug Flint or turn off the computer. |
| P-3 | Postponed: battery | Updates will wait: the battery is low. Plug in the charger and restart to install them. |
| P-4 | Postponed: space | Updates will wait: your Flint stick is too full. Flint will tell you how much space to free. |
| P-5 | Postponed: other stick | Updates will wait: Flint couldn't be sure which stick it is running from. Unplug other USB sticks and restart. |
| P-6 | Undo (`[firmware-upgrade]`) | **Undoing the last update** — Please don't unplug Flint or turn off the computer. |
| P-7 | Done, power-off | Updates installed. Switching off… |
| P-8 | Done, back to Flint | Updates installed. Starting Flint… |
| P-9 | Postponed: `/boot` | Updates will wait because of a fault in Flint's start-up area. Flint will explain after you sign in. |

### 10.2 Desktop notices

Every notice, with its exact text and buttons, is in **one table:
`clock-power-health.md` §4.3**. The ones about updates are U-1 to U-20 (with U-12b).
Root programs post them by writing `/var/lib/flint/updates/notices/<id>.json` (mode
0644, no secrets: `{"id","created","args"}`) and delete the file when the cause is
gone; `flint-health` shows them and remembers what it has shown.

| Posted by | Notices |
|---|---|
| `update-preflight` | U-3, U-4, U-5, U-6, U-7 |
| `update-finish` | U-8, U-19 |
| `undo-request` | U-23 |
| `update-repair` (and its online run) | U-1, U-2, U-3 |
| `after-undo` | U-9 |
| `flint-updates-daily` | U-10 to U-14, U-12b, U-16 |
| `flint-boot-ok` | U-15 (U-20 is replaced by `graphics-notice`, §7.3) |
| `flint-boot-verify` | U-17 |
| `install-bootloader` | U-3 (a new shim without the 2023 signature), U-18 |

One text is a question, not a notice, and belongs here. **U-9a**, before an Undo:

> **Undo the last update?** Flint will restart and go back to how its programs and
> settings were on {date}. Your files, passwords and Wi-Fi networks are kept. Apps
> installed since then will be removed.
>
> Apps that were updated since then may have changed their own data. Usually they
> still open it; if one doesn't, install the updates again.
>
> [Undo and restart] [Cancel]

### 10.3 Help text (user guide and Help's "When a computer won't start Flint")

> **Flint doesn't start, and the screen talks about security.** You may see
> "Security Policy Violation", "Verification failed: Security Violation", "Access
> Denied", "Secure Boot Violation" or "Invalid signature", or the PC may skip the
> stick and start Windows. This PC's security check refused Flint's start-up code.
> Your files are fine, and nothing on the stick or the PC was changed.
>
> First switch the PC off: hold the power button for a few seconds. If a blue screen
> says "Shim UEFI key management" or "MOK management", don't press any keys in it:
> it can't fix this, and the message just comes back.
>
> Then:
> - **If Flint updated itself recently and this PC is a few years old**, the PC's
>   list of trusted makers is out of date. If the PC is yours and runs Windows,
>   start Windows, let Windows Update finish (restart when it asks), then try Flint
>   again. The PC maker's "BIOS" or "firmware" update also brings the new list.
>   Updating Flint does not help in this case.
> - **Otherwise**, this PC has blocked an older part of Flint's start-up code. Start
>   Flint on another computer, connect to the internet and let it install updates;
>   afterwards Flint starts on this PC again. Or start from your spare Flint stick.
>
> Turning Secure Boot off for one start also works, **but on a PC with BitLocker,
> Windows then asks for its BitLocker recovery key** the next time it starts, until
> Secure Boot is back on. Have that key ready (it's in the owner's Microsoft
> account) and turn Secure Boot on again afterwards.

Help's current text is shorter than this and leaves out the first case and the blue
screen; bringing it in line is on the integration task's list (`decisions.md`,
"For the integration task to check").

> **Flint doesn't start after an update.** Restart and watch the menu that
> appears for a few seconds. Choose "Undo the last update". Flint goes back to
> how it was before the update. Your files are kept.

---

## 11. Required changes

These changes are made; this section only says where they live.

| Part | Where |
|---|---|
| Partition sizes, `fstab`, the nested downloads subvolume, the key-expiry gate, the two-signature shim check, the "no `fbx64.efi`, no `EFI/flint`, no `core.efi`" checks, the test-only switches | `build.sh` |
| `force_efi_extra_removable` and `update_nvram` = false | `config/debconf.preseed`, and `flint-boot`'s package script |
| `grub-pc` pin, second keyring per app maker | `config/apt/` |
| Plymouth screens | `packages/flint-theme` |
| `UseOfflineUpdates` | `packages/flint-apps` (`/etc/xdg/discoverrc`) |
| Wrappers, `own-disk`, `install-bootloader`, `boot-once`, `boot-files`, `boot-ok`, `graphics-watchdog`, `pc-graphics`, `flint-boot-verify`, the GRUB scripts | `packages/flint-boot` |
| Preflight, finish, rearm, repair, Undo (`undo-copies`, `flint-undo-swap`, `undo-request`, `after-undo`, dracut module `91flint-undo`), the daily job, the update lines in About this System | `packages/flint-updates` |
| Showing the notices | `packages/flint-system` (`flint-health`) |

`build.sh` accepts a shim without Microsoft's 2011 signature only with
`ALLOW_2023_ONLY_SHIM=1`, which the owner sets on the day Debian ships one (§16.1).

`flint-updates` also answers one of Debian's questions for its packages.
`shim-signed` refuses to install if the PC it runs on wouldn't accept the new shim.
That makes sense for a computer with its own disk; Flint's stick moves from PC to PC,
and one old PC must not stop every update. So while packages are being installed, a
small stand-in for `mokutil` (`/usr/lib/flint/dpkg-path/`) reports "no Secure Boot".
What goes onto the stick is decided by `install-bootloader` alone. **The consequence**
is listed in `decisions.md`, "For the integration task to check": the user's own old
PC could be one that refuses.

---

## 12. Failure walk-throughs: a pull at each stage of a kernel update

A pull means the stick is removed, and `flint-unplugd` powers off at once, or
the power or battery fails. Either way the PC stops with no further writes. The
update in this walk-through contains `linux-image-NEW`, a new `systemd`,
`grub-efi-amd64-signed` and `shim-signed`. "Next start" means the stick is put
back and the PC switched on.

| # | Stage | What is on the stick | Next start | What the user sees |
|---|---|---|---|---|
| S0 | The App Store downloading | Partial files in `/var/cache/apt/archives/partial` | Normal | Nothing; the App Store downloads again (apt resumes partial files) |
| S0a | Downloaded and waiting; nobody has chosen to restart for it | `/system-update` without the "chosen" note | Normal (§3.1) | The desktop as usual. The updates are offered at the next Restart |
| S1 | Restarted with "Install Updates", at the password prompt | `/system-update`, the action file and the "chosen" note exist | The offline update runs | "Installing updates" after the password |
| S2 | Preflight: action saved, checks running | `/var/lib/flint/updates/after` and `rearm` written, "chosen" gone; PackageKit action file maybe deleted | Normal; `update-rearm` offers the updates again | Same as S0a |
| S3 | Kernel tidy (apt purges an old kernel) | dpkg run cut off: the old kernel half-removed; marker present. The running and newest kernels are untouched, and the `grub.cfg` default entry is still valid (the check refuses a menu with missing files) | `flint-update-repair` runs first (P-2): purges the half-removed kernel; the updates are offered again | "Finishing an update", then the desktop |
| S4 | Snapshot being taken | Snapshot either exists or doesn't (one btrfs transaction); `.info` missing | Normal; the next update deletes the incomplete one | Same as S0a |
| S5 | `pk-offline-update` started: trigger and action deleted, dummy "did not complete" result written, nothing installed yet | `prepared-update` still present | Normal start (no trigger). Repair sees the dummy result: dpkg is clean, so it only prepares the update again and deletes the result (§6.3 steps 9–10) | Sign-in screen as usual. The updates are offered at the next Restart |
| S6 | dpkg unpacking `linux-image-NEW` | `/boot/vmlinuz-NEW` maybe present; `NEW` half-installed; `grub.cfg` unchanged (its default is still the old kernel) | The old kernel starts. Repair: `dpkg --configure -a`, reinstall `NEW` from the cache, kernel postinst → dracut (atomic) → update-grub (atomic) → install-bootloader | "Finishing an update", sign-in screen, U-1 |
| S6a | Between two packages, with fast writing on (§3.8) | Packages dpkg lists as installed may have missing or empty files; the "fast" note is present | The repair compares every package of this update with its checksums and installs the damaged ones again | "Finishing an update" (longer than usual), sign-in screen, U-1 |
| S7 | Another package's postinst runs `update-grub` while `NEW` is unpacked but not configured | — | `check-grub-cfg` refused that menu, so the old `grub.cfg` is still in place | As S6 |
| S8 | dracut building `initrd.img-NEW.flint-new` | Partial `.flint-new`; no `initrd.img-NEW`; old `grub.cfg` | As S6; the wrapper deletes the stale `.flint-new` first | As S6 |
| S9 | dracut trigger rebuilding the *current* kernel's initramfs (new systemd) | Old `initrd.img-OLD` intact; partial `.flint-new` | The old kernel starts with its old, complete initramfs. Repair reruns the trigger | As S6 |
| S10 | `mv` of an initramfs or `grub.cfg` | Either old or new (`rename(2)` on ext4) | Either is consistent with the menu | As S6 |
| S11 | `install-bootloader`: ESP `.new` files being written | Old `BOOTX64.EFI` and `grubx64.efi` intact; stray `.new` files | Repair: `install-bootloader --check` compares every file and copies again | As S6 |
| S12 | ESP renames between `grubx64.efi` (new) and `BOOTX64.EFI` (old) | New GRUB behind the old shim | Boots (old shim verifies Debian-signed GRUB; **UP-14**). The check finishes the shim | As S6 |
| S13 | BIOS `grub-install` (2 s window) | Possibly old core with new modules | A UEFI start works and repairs the BIOS core. A BIOS-only PC may fail to start until then | On a BIOS-only PC: the stick doesn't start there until it has been started once on a UEFI PC (rare: GRUB updates a few times a year) |
| S14 | `update-finish`: `apt-get clean` or soft-reboot | Update complete | Normal | Sign-in screen; the next cold start uses `NEW` |
| S15 | First start of `NEW` fails on this PC (driver regression) | — | Starts 1 and 2 don't finish. Start 3 picks "previous version" automatically (10 s menu); if that fails too, start 4 picks basic graphics | U-15. If programs misbehave as well, the user can use "Undo the last update" |
| S16 | Pull during Undo (any step) | Before `exch`: old `@` intact. After: restored `@` | Boots whichever `@` is in place. `flint-after-undo` finishes the bookkeeping | The Undo either happened (U-9) or not. Choosing Undo again works, because `.used` isn't written until the end |
| S17 | Pull during an app install from the App Store | As S6, for that app | Repair at the next start | U-1 |
| S18 | Pull during Flatpak update | OSTree objects written; the deployment switch is one rename | Old or new app (**UP-16**) | Nothing |
| S19 | Pull during repair itself | dpkg still incomplete; marker still present | Repair runs again (it can be run any number of times) | P-2 again |

The one path with no automatic fix is S13 on a BIOS-only PC. That stick needs
one start on any UEFI PC, or a start from a spare stick (decisions N6). Every
other stage ends with a working Flint at the next start, with no input beyond
the disk password.

---

## 13. Sources checked

Debian 13 versions, read on sources.debian.org at these versions:

| Package | Version | What was read |
|---|---|---|
| packagekit | 1.3.1-1+deb13u1 | `client/pk-offline-update.c` (action and trigger handling, dummy results, final action); `data/packagekit-offline-update.service.in` (`FailureAction=reboot`); `src/pk-transaction.c` (no authorisation for `ONLY_DOWNLOAD`, about line 2902); `backends/apt/pk-backend-apt.cpp` and `apt-job.cpp` (RepairSystem = `fixBroken`; `--force-confdef --force-confold` for non-interactive work; no kernel autoremove); `client/pk-console.c` (`offline-trigger`, `offline-cancel`, `offline-status`, `offline-get-prepared`) |
| plasma-discover | 6.3.6-1 | PackageKit backend: `UseOfflineUpdates` in `discoverrc [Software]`, download with `ONLY_DOWNLOAD` then trigger; notifier `PlasmaDiscoverUpdates [Global]` (`UseUnattendedUpdates`, `RequiredNotificationInterval`); "Failed Offline Update" with "Repair System" |
| plasma-workspace | 6.3.6-2 | `ksmserver/…/shutdowndlg.cpp`, `lookandfeel/org.kde.breeze/contents/logout/Logout.qml` (Install Updates and Restart / Shut Down; plain buttons cancel; the countdown default installs) |
| systemd | 257.13-1~deb13u1 | `systemd-soft-reboot.service(8)`; `systemd.offline-updates(7)`; `system-update-cleanup.service`; `systemd.service(5)` `ExecStopPost=`; `systemd.exec(5)` `$SERVICE_RESULT` |
| apt | 3.0.4 | `apt-pkg/deb/debsystem.cc` (the "dpkg was interrupted" check on `updates/`); `apt-pkg/deb/dpkgpm.cc` (`DPkg::Pre-Invoke`, `Post-Invoke`); kernel autoremove protection (`APT::NeverAutoRemove::KernelCount`, default 2); `default-sequoia.config` (SHA-1 until 2026-02-01, RSA-2048 until 2030-02-01); `sources.list(5)` (`Signed-By` list) |
| dracut | 106-6 | `debian/dracut.triggers`, `debian/dracut.postinst`, `debian/kernel/postinst.d/dracut`; `dracut.sh` output copy (about line 2673) |
| grub2 | 2.12-9+deb13u4 | `debian/postinst.in` lines 738–791 (`core.efi` gate, `force_efi_extra_removable`, `update-grub`); `debian/grub2-common.install` (`update-grub`, `zz-update-grub`); `util/grub-mkconfig.in` (`cat .new > grub.cfg`); `util/grub-install.c` and `grub-install-common.c` (in-place copy, removable order, `fbx64.efi` only with NVRAM) |
| shim-signed | 1.51~1+deb13u1 | `debian/postinst` (`/sys/firmware/efi` exit; `EFI/$bootloader_id` gate) |
| coreutils / util-linux | 9.7-3 / 2.41 | `mv --exchange` (≥ 9.5); `exch` in util-linux-extra |
| others | extrepo-data 1.0.6~deb13u1, btrfsmaintenance 0.5.2-1, snapper 0.10.6-1.2, libnotify 0.8.6-1, linux-base 4.12.1 | Availability. Snapper and btrfsmaintenance were considered and are **not** used: Flint needs only one snapshot type and its own retention. apt-btrfs-snapshot and grub-btrfs are not in trixie |

Flint sources (read-only):

- SPEC.md: Disk layout, Booting, Updates, Non-goals.
- `build.sh` lines 43, 175–184, 243, 277–320.
- `config/debconf.preseed`, `config/apt/*`.
- `hooks/60-apps.sh:53`, `hooks/90-initramfs.sh:10`.
- `overlay/etc/xdg/PlasmaDiscoverUpdates`,
  `overlay/etc/default/grub.d/10-flint.cfg`.
- `packages/flint-theme` (`update-boot-splash`, `update-boot-menu`,
  `flint.plymouth`).
- `tools/run-vm.sh`, `tools/vm-ctl.py`.

Audits: 4-unbuilt-design H6, M7 and T1–T13; 2-supply-chain M2, M3 and I4;
1-encryption-boot L2, L3, L4 and L6; security-sol I1 and D3.

---
## 14. QEMU test plan

None of these has run. The checks written for them are `tools/test/checks/35–39`
and `55–59`; the single integration task runs them (`docs/build-plan.md` §4).

### 14.1 Tools needed

- **`tools/run-vm.sh`** gains these options:
  - `--serial <file>`, which writes the guest's `ttyS0` to a file;
  - `--rtc <ISO date>`, which passes `-rtc base=…`;
  - `--disk2 <img>`, a second USB stick;
  - `--hostdisk <img>`, an internal SATA disk with its own GPT, ESP and MBR
    boot code;
  - `--vars <OVMF_VARS.fd>`, which keeps the variable store between runs.
- **`tools/vm-ctl.py`** gains:
  - `qmp '<json>'`, a raw QMP command (e.g. `{"execute":"quit"}` for a power
    cut, or `device_del` of the stick for a pull);
  - `send-key`;
  - `wait-serial <regex> [--timeout s]`.
- **`FLINT_TEST=1` images** add four things:
  - `/usr/lib/flint/test-point NAME`. It is called at named places in the Flint
    scripts (`preflight-saved`, `pruned`, `snapshot`, `bootloader-esp-grub`,
    `bootloader-esp-shim`, `bios`, `finish`, `undo-pre-exch`,
    `undo-post-exch`). If `/etc/flint/test-kill` names that place, it prints
    `FLINT-TEST-POINT NAME` to `/dev/ttyS0` and blocks.
  - `tail -F /var/log/dpkg.log > /dev/ttyS0` during updates, so the harness can
    cut at dpkg states (`status half-installed linux-image-…`,
    `status unpacked …`, `status half-configured …`, `trigproc dracut`).
  - `/etc/flint/test-battery` (for example `20 discharging`).
  - A test apt source on `snapshot.debian.org` with
    `Acquire::Check-Valid-Until "false"`.
- **Update content.** Build the image with `DEBIAN_SNAPSHOT=<T0>`, where T0 is
  a date with older linux-image, systemd, grub2 and shim-signed versions. Then
  point the test source at `T1`, a later snapshot. That gives a real kernel,
  systemd, GRUB and shim update.
- **Healthy** means all of the following:
  - The image boots to SDDM in `uefi-sb`, `uefi` and `bios`.
  - `dpkg --audit` prints nothing, and `apt-get check` passes.
  - Every `/boot/initrd.img-*` passes `lsinitrd` and contains `cryptsetup`.
  - `check-grub-cfg /boot/grub/grub.cfg` passes.
  - Every ESP file is byte-identical to the package file for the version in
    `flint-bootloader.txt`.
  - No `*.flint-new` or `*.new` files remain in `/boot` or on the ESP.
  - The update ends up installed, at once or after the next Install Updates and
    Restart.

### 14.2 Tests

| ID | What | Steps | Pass |
|---|---|---|---|
| UP-1 | Happy path | T0 image → App Store, Update → Install Updates and Restart, in each of `uefi-sb`, `uefi`, `bios` | Healthy; one password prompt; P-1 shown; sign-in screen after soft-reboot; `uname -r` = old, newest kernel present; after power-off and start, `uname -r` = new |
| UP-2 | Cut at every stage | For each test point and each dpkg state in §12 (S2–S14), run the update and send QMP `quit` when the line appears. Repeat each with `device_del` (pull → `flint-unplugd`) | Next start: Healthy, with no input except the password; P-2 shown where §12 says; U-1 shown after sign-in |
| UP-3 | Random cuts | 50 runs; cut at a random time 0–T after `Installing updates` appears (T = measured install time); restore the qcow2 overlay each run | All 50 Healthy. Record any start that needed more than one repair |
| UP-4 | Repair from cache and online | At S6, cut; then before the next start delete `/var/cache/apt/archives/*.deb` in one variant (from a rescue boot) | With the cache: repaired offline. Without: U-2, then repaired after network; U-1 |
| UP-5 | `/boot` full | Fill `/boot` with a dummy file until 300 MiB is free; run an update with a new kernel | Preflight purges down to {running, newest}; if still short, P-9 and U-6, nothing installed, Flint starts normally |
| UP-6 | Write target | (a) `--disk2` with a byte-copy of the same image (identical UUIDs); (b) `--hostdisk` with GPT, ESP and MBR code. `sha256sum` both before. Run UP-1 with a GRUB and shim update, plus a forced BIOS refresh | Both other disks' `sha256` unchanged. With (a) attached at boot in both orders, the running stick is updated, or the update is postponed with U-7; never the other stick |
| UP-7 | Space | Fill root to leave S + 2 GiB, then S/2 + 2 GiB, then S/2 | Snapshot after tidy / install without snapshot + U-8 / postpone + U-5 with the right GB. Record peak use (`btrfs filesystem usage` every second) and adjust the §8.2 constants |
| UP-8 | Battery and rearm | `test-battery` = `20 discharging`, then `20 charging`, then absent | Postponed with P-3/U-4; `/system-update` removed; after the next start, `pkcon offline-status` shows a prepared update and the logout greeter offers "Install Updates and Restart"; installs when charging |
| UP-9 | Undo | (a) start menu → Undo; (b) start-up menu → Undo; (c) cut at `undo-pre-exch` and `undo-post-exch`; (d) change the user password and add a Wi-Fi network after the update, then Undo | Back to the snapshot's package versions; `@home` files, the new password and the Wi-Fi network kept; `/boot` holds no kernels dpkg doesn't list; Healthy; U-9; the Undo entry is gone (`.used`). The initramfs unit order is checked with `systemd-analyze` in the initramfs (`rd.break` variant) |
| UP-10 | Old stick | Image from `DEBIAN_SNAPSHOT` about 18 months before T1, started with `--rtc` = now; update | Healthy; Debian keys still valid; vendor sources behave as UP-11 predicts |
| UP-11 | Expired vendor key | `--rtc 2027-03-10` on today's image; `apt update`; open Discover; wait for the daily job; then install `flint-vendor-keys` (local test copy) | Record exactly what apt, PackageKit and Discover show. U-11 for Proton VPN; after `flint-vendor-keys`, Proton VPN updates again. Flathub: try a key rotation with and without `--gpg-import` |
| UP-12 | Device paths | `ls -l /dev/disk/by-diskseq/`; `own-disk` with one and two sticks; `install-bootloader --self --force` while the ESP is mounted and while it isn't | Links exist with `-partN`; `own-disk` prints the running stick or fails (never the other stick); the ESP isn't left mounted |
| UP-13 | Soft-reboot and screens | After UP-1, check `journalctl -b` (boot ID kept or not), `systemctl --failed`, Wi-Fi, sound, sign-in; take screenshots of P-1 to P-9 | No failed units; no password prompt; all texts legible and no stray systemd text |
| UP-14 | ESP order and FAT | (a) cut at `bootloader-esp-shim` (new GRUB, old shim) under Secure Boot; (b) 200 cuts at random times inside step 5e; (c) Secure Boot off with `set debug=modules` in the stub | (a) boots; (b) every start finds `BOOTX64.EFI` (old or new) and boots; (c) record which modules are loaded from disk |
| UP-15 | SBAT | OVMF with an `SbatLevel` newer than the image's shim (set with `virt-fw-vars`); and one with an older level | Newer, revoking shim: "Security Policy Violation", then the PC powers off; newer, revoking GRUB: the "Verification failed: (0x1A) Security Violation" box and a MokManager loop (both seen in W0.7). Then start the same stick with Secure Boot off, update, Secure Boot on → boots. Older: record `SbatLevel` before and after one Flint start (L6) |
| UP-16 | Flatpak cut | Update a Flatpak runtime in Discover; cut at a random point during the deploy | App starts afterwards; `flatpak repair --system --dry-run` is clean |
| UP-17 | Permissions and hooks | Remove `50-flint-updates.rules`; run UP-1 as the desktop user; `strace -f -e trace=execve` PackageKit during an online app install | Record whether any password is asked and for which action; `dpkg-running` marker created and removed by PackageKit transactions |
| UP-18 | Electron updaters | Signal and Element with `--rtc` +60 days and a newer version in their source | No update banner, no download outside apt |
| UP-19 | NVRAM | `sha256sum` of the OVMF vars file before and after UP-1 and UP-2 | Unchanged; no `fbx64.efi` anywhere |
| UP-20 | Kernel fallback | Test-only kernel hook makes `NEW`'s initramfs stop before `sysroot.mount`; start three times; then break the previous kernel too | Starts 1–2 fail, start 3 uses `flint-previous` after a 10 s menu; U-15; later starts stay on it; with both broken, start 4 uses basic graphics; installing a newer kernel clears `saved_entry` |
| UP-21 | Atomic initramfs | Note the inode and `sha256` of `initrd.img-OLD`; cut during the systemd trigger rebuild (S9) | After the cut the file has the old inode and old checksum; after repair it has a new inode |
| UP-22 | Retention | Fake `created=` dates in `.info`; run `flint-updates-daily` | At most two `update-*`; nothing older than 30 days; `flint-space-reserve` and `flint-backup/` untouched; Undo menu entry follows |

**Deep check (optional, before the first release).** Expose a host loop device
through `dm-log-writes` as the stick's backing file. Run UP-1 and `replay-log`
the stick to every flush mark. At each mark, run `fsck.vfat -n` and
`e2fsck -n`, check that `EFI/BOOT/BOOTX64.EFI` and `grubx64.efi` each equal the
old or the new file, and check that every `initrd.img-*` is complete. This
covers every possible cut, not a sample.

### 14.3 Needs-a-test list

| Unconfirmed behaviour | Test |
|---|---|
| `systemctl soft-reboot` with a LUKS2 root opened in the initramfs, and SDDM, network and session afterwards | UP-13 |
| btrfs `RENAME_EXCHANGE` (`exch`) on two top-level subvolumes, in the initramfs and on a running system | UP-9 |
| A vfat rename over an existing name is never seen half-done across a power cut | UP-14 (b), deep check |
| The polkit rule is unnecessary with offline updates | UP-17 |
| `apt-get --no-download install --reinstall` uses the cached `.deb` files | UP-4 |
| What apt, PackageKit and Discover show for an expired vendor key | UP-11 |
| Flathub key rotation without an explicit import | UP-11 |
| `/dev/disk/by-diskseq/*-partN` links, with two identical sticks | UP-12 |
| Fast writing really leaves nothing damaged behind after a cut (§3.8) | UP-2, UP-3 (check 57 covers the repair with made damage) |
| Which modules signed GRUB loads from `/boot/grub/x86_64-efi` | UP-14 (c) |
| An old shim with a new GRUB under Secure Boot | UP-14 (a) |
| Exact `/etc/kernel/postinst.d` contents and order on the built image (`dracut`, `zz-flint-default`, `zz-update-grub`) | `ls /etc/kernel/postinst.d` in UP-1 |
| Signal and Element show no update banner | UP-18 |
| The initramfs Undo unit runs after unlock and before `sysroot.mount` | UP-9 |
| `DPkg::Pre-Invoke`/`Post-Invoke` run for PackageKit transactions | UP-17 |
| The logout greeter offers the install buttons after `update-rearm` | UP-8 |
| Plymouth shows `display-message` text with the changed sections | UP-13 |
| Flatpak is safe against a cut | UP-16 |
| shim raises an older `SbatLevel` (L6) | UP-15 |
| The §8.2 space constants | UP-7 |

### 14.4 Remaining risks

- **S13.** The BIOS core can be cut mid-write: a 2-second window, a few times a
  year, affecting BIOS-only PCs until one UEFI start.
- **FAT rename.** The ESP rename window (UP-14). The fallback is starting from a spare
  stick.
- **Kernel fallback.** Two starts abandoned at the password prompt make Flint
  use the previous kernel until the next kernel update. This is harmless but
  surprising.
- **Flint's archive key** (decision 5) becomes a root of trust for every stick.
  Keep it offline.
- **Undo** returns apt and Flatpak apps and system settings to the snapshot
  date. U-9a says so before the swap.

---

## 15. What SPEC.md says

`SPEC.md` ("Disk layout", "Booting", "Updates", "Host disks: hands off") holds the
short version of this document. Change both together.

---

## 16. Secure Boot, start-up file checks, rescue and stale apps

Sources: `tools/exp/boot-unlock/RESULTS.md` (W0.2) and
`docs/research/portable-os-gap-analysis.md`, `tools/exp/secureboot/RESULTS.md`
(W0.7); decisions E7, E9–E13 and D8–D9 in `docs/decisions.md`.

### 16.1 Secure Boot certificates: what was verified and what Flint does

Verified on 2026-12-11:
- Microsoft's 2011 third-party UEFI CA expired on 26–27 June 2026. Firmware
  doesn't check expiry, so binaries already signed with it keep starting
  ([LWN](https://lwn.net/Articles/1079808/),
  [Red Hat](https://developers.redhat.com/articles/2026/02/04/secure-boot-certificate-changes-2026-guidance-rhel-environments)).
- Debian 13.6 (11 July 2026) updated `shim` and `shim-signed` "to ensure
  Secure Boot compatibility with 2023 Microsoft UEFI CA"; Debian's wiki says
  the trixie shim is the dual-signed 16.1 build, signed with both CAs
  ([announcement](https://www.debian.org/News/2026/20260711),
  [wiki](https://wiki.debian.org/SecureBoot/CAChanges)). W0.2's image had
  `shim-signed 1.51~1+deb13u1`.
- The next shim update can only be signed with the 2023 CA. It will then not
  start on PCs whose db lacks the 2023 CA and that never got the update from
  Windows Update or the maker (Debian wiki; Microsoft KB 5103014 says update
  the firmware's db before the shim).
- New PCs that trust only the 2023 CA refused older 2011-only shims (Debian
  bug [#1112197](https://bugs.debian.org/cgi-bin/bugreport.cgi?bug=1112197)).

What Flint does:
- **Build check** (`build.sh`): the
  removable `EFI/BOOT/BOOTX64.EFI` must carry two signatures, one chaining to
  "Microsoft Corporation UEFI CA 2011" and one to "Microsoft UEFI CA 2023":
  `sbverify --list` shows exactly two signatures, and `sbverify --cert` succeeds
  with each of the two certificates. (`sbverify` warns "data remaining … gaps
  between PE/COFF sections?" on Debian's shim; that is harmless.) The shim's version
  and its `.sbat` section (the list PCs use to block old versions) are recorded in
  `/etc/flint/build-info`.
- **VM proof** (done in W0.7, `tools/exp/secureboot/RESULTS.md`; permanent as check
  38): the image starts on a test PC that trusts (a) both certificates, (b) only
  2011, (c) only 2023, and (d) with Secure Boot off. It is refused (e) when the
  PC's block list (`dbx`) names its shim (firmware: "Access Denied"), (f) when the
  PC's `SbatLevel` blocks its shim (shim: "SBAT self-check failed: Security Policy
  Violation", then power-off), and (g) when `SbatLevel` blocks its GRUB (shim:
  "Verification failed: (0x1A) Security Violation"). Copies of the same shim with
  only one signature prove that the firmware checks each certificate: 2011-only is
  refused on (c), 2023-only on (b). The test PCs' settings are made with
  `python3-virt-firmware`'s library (`tools/exp/secureboot/make-vars.py`), not
  Debian's `OVMF_VARS_4M.ms.fd`, which holds **only** the 2011 certificates. So the
  smoke test's `uefi-sb` mode is a 2011-only PC.
- **When Debian ships a 2023-only shim**, Flint takes it (security fixes and
  blocked-version updates come that way), once `build.sh` has been told to
  (`ALLOW_2023_ONLY_SHIM=1`); on sticks already in use it arrives as an ordinary
  update. `install-bootloader` then posts **U-18** once. An old PC that never got
  the 2023 certificate refuses Flint from then on (proven in W0.7,
  `next-shim-on-2011pc`). Flint never writes the PC's own list. The release notes
  for that update must say the same. Whether Back up Flint should leave a spare on
  the old shim for a while, so that it still starts on old PCs, is an untested
  suggestion and not built.
- **Firmware variables:** read-only efivarfs starts only after shim has run;
  shim's own `SbatLevel` write stays the one documented exception (H3).

### 16.2 Installed versus active

A soft restart after updates (decisions E2) runs the new user space on the old
kernel. So:
- Settings → About this System has a "Start-up version" line. Until `kernel-ok`
  (§4.2) names the newest kernel it says that a new version is installed and will be
  used the next time the PC is switched on.
- The newest pre-update snapshot and the previous kernel are never deleted
  until the new kernel has had one good **full** start (`kernel-ok` equals the
  newest kernel). Retention (§8.1) skips them; under space pressure it asks for
  a full restart first (U-16).
- Shim, GRUB and initramfs changes count the same way: the repair and the update
  compare a fingerprint of the start-up files before and after and leave a note
  (`need-start`) if they changed.

### 16.3 Start-up file check (decisions D8)

The initramfs is outside Secure Boot's signature (decisions A3), and a signed
unified kernel image is not achievable for a stick that must start on any PC
without enrolling keys (decisions D8). v1 therefore detects, rather than
prevents:
- `boot-files` keeps SHA-256 sums (checksums that change if one byte changes) of
  every file in `/boot` and the ESP, whatever its name, the BIOS start-up code and
  its partition in
  `/var/lib/flint/boot-files.sha256`, inside the encryption. Every Flint writer
  updates the list in the same step; a `.busy` file beside it marks a write that was
  cut off.
- Not listed, because others write them (`exceptions()` in `boot-files`): `grubenv`
  and `flint-graphics/` (the menu takes only named choices from them), the files of a
  change that is going on, `lost+found`, and what Windows and macOS leave on an ESP.
- **A new file that nobody explains counts as changed**, in the check after a start
  and in the one from the spare. Explained is a file that a Flint writer put on the
  list, or an exact copy of an installed package's file. The others raise U-17 and are
  moved to `/var/lib/flint/boot-files.found`, inside the encryption.
- **The menu reads no other menu file.** Debian's `40_custom` and `41_custom` (which
  runs `/boot/grub/custom.cfg`, a file anyone with the stick could add) are diverted
  out of `/etc/grub.d`, and `update-grub` refuses a menu with a `source`,
  `configfile` or similar line (`check-grub-cfg`, exit status 3). `load_env` gets a
  list of allowed names, so that `grubenv` can't redirect GRUB (security review,
  finding 3).
- `flint-boot-verify` runs 4 minutes after the desktop, at idle priority, not during
  setup or a repair. Its first run after setup makes the list. On a mismatch it
  posts U-17 and **puts Flint's own start-up files back** from the installed
  packages; a changed kernel can't be put back this way.
- **A missing file counts like a changed one** if it should be there: the menu,
  anything of GRUB and the ESP, and the kernel or initramfs of a kernel whose package
  is installed and whose modules are in `/lib/modules`. It stays on the list until
  it's back, so it's reported at every start until then. A missing initramfs is built
  again; a missing kernel can't be (the next kernel update ends it) and is left out
  of the menu. Only the files of a kernel that was really removed go off the list
  silently.
- Honest limit, said in Help: a skilled attacker who changes the initramfs can
  also fake this check, because the check runs after that initramfs. It
  catches damage and careless tampering. The check from the spare (§16.4) doesn't
  have that gap.
- Test UP-24.

### 16.4 Rescue from the spare (decisions N6, changed)

A spare made by Back up Flint has its own start-up chain, so it is the
independent rescue medium the gap analysis asks for. From the spare, Back up
Flint offers **"Check or repair another Flint stick"**:
1. **Check:** open the other stick (pairing key or password) and compare its ESP,
   `/boot` and BIOS code with the list stored inside its own encryption
   (`boot-files compare`). It runs on the spare's start-up chain, so changed start-up
   files can't hide from it. Its limit: the list is in the other stick's encrypted
   part, so whoever got in there can have changed it too. The check can be relied on
   only if the password hasn't been typed into that stick since it was out of the
   owner's hands. The result page says "Its start-up files match Flint's list", and
   this limit with it.
2. **Repair start-up files.** Asks for the password of the person at the PC first
   (polkit action `org.flint.backup.repair`). Only for a stick that provably belongs
   with this one: the pairing key opens it, the copy of its lock kept here is for the
   same key, or its `origin.json` agrees. For any other stick only its files can be
   copied, and the page says why.
   **Nothing on the other stick is ever run**, because someone else may have prepared
   it (security review, finding 1). The running stick's own `dracut`,
   `install-bootloader`, `boot-files` and `update-grub` do the work, in a private
   list of mounts (`rescue-view`) where the other stick's `/boot` and kernel drivers
   are shown to them as plain files, with its IDs and its start-up keyboard. If its
   shim and GRUB packages are newer, their files are used, never their scripts.
   Every mount of another stick has `nosymfollow`, `nodev`, `nosuid` and `noexec`, and
   every path on it goes through one helper that refuses links. At its next start the
   repaired stick makes its menu again itself. Start-up partitions that were wiped are
   made anew. Check 47-hostile-stick.
3. **Copy my files to this spare first** if the stick shows read errors.

The details and the screens are in `backup.md` §8.9 and §9.6. Tests BK-25 to BK-27.

### 16.5 Which apps have stopped getting updates (decisions E10)

`flint-updates-daily` extends §9.2:
- For each apt source it also reads the
  `Date:` field of the source's `InRelease`. A source whose newest `Date:` is
  over 120 days old while downloads work is treated as **abandoned by its
  maker** (U-12b: "<App> hasn't received updates from its maker for 4 months").
- The Proton local repository counts its last accepted release the same way.
- Flatpak apps that Flathub or their maker has marked as no longer maintained
  (`end-of-life`) post the same notice. Apps a user installed for themselves only
  aren't looked at.
- **Settings → About this System** has lines for this ("Software updates"): when
  Flint last checked, and for each source the newest version from its maker, so the
  owner can see an app falling behind without a terminal. They are lines on the
  existing page, not a page of their own, because Plasma's settings pages must be
  compiled programs.
Test UP-25.

### 16.6 More tests

| ID | Test | Pass |
|---|---|---|
| UP-23 | Secure Boot variants (a) to (g) of §16.1 (check 38; scripts `tools/exp/secureboot/`; needs `python3-virt-firmware`, `sbsigntool` and `qemu-utils` with `nbd` on the test host) | Starts in (a)–(d); refused in (e) with the firmware's message, in (f) with "Security Policy Violation" then power-off, in (g) with "Verification failed: (0x1A) Security Violation"; single-signed shim copies refused where their certificate is missing and started where it is present; firmware variables: shim's `SbatLevel` written only when missing or older, PK/KEK/db/dbx/MokList unchanged, no Flint boot entry (the firmware's own `Boot####`/`ConOut`/… bookkeeping is ignored). **Passed once as an experiment** (W0.7); the permanent check hasn't run |
| UP-24 | Start-up file check (§16.3): change one byte in an initramfs and in `grubx64.efi` on a test image; add `/boot/grub/custom.cfg`, an image with an odd name and another loader on the ESP; delete an initramfs, a kernel, GRUB's core and the menu | U-17 appears after the next start and Flint's own files are back; a deleted kernel is out of the menu and stays on the list; a kernel that was really removed goes off it without a notice; nothing appears after a normal kernel update |
| UP-25 | Stale sources (§16.5): serve a vendor repo whose `InRelease` `Date:` is 150 days old; put a Flatpak on an EOL runtime | U-12b names the app; About → Software updates lists it |
| UP-26 | `boot-once` (§7.7): arm an id missing from `grub.cfg`; arm an id `05_flint` never emits; grep Flint packages for direct `grub-reboot` calls | Regenerates and boots the first; refuses the second without restarting; no direct calls |
| UP-27 | Dormant stick catch-up: start an image built 6 months earlier, with an expired vendor key and an older shim, under OVMF with a newer `SbatLevel` with Secure Boot off; update; then Secure Boot on | Catches up in one Update; starts under Secure Boot afterwards; the stale-key notice appears and clears |
| UP-28 | Undo after an app moved its data forward: update Brave Origin and Element to a newer major version, use them, then Undo | Undo restores the system only; each app either opens its newer data or says plainly that it must reset its settings; no files in Home change. The Undo question (U-9a) and Help say this |
