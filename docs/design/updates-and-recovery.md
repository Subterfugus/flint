# Updates and recovery: design

Status: design only, written 2026-12-11. Nothing in the repository has been
changed. Based on the `m2-integration` worktree (SPEC.md, build.sh, config/,
hooks/, overlay/, packages/), the four audits in `out/audit/`, the sibling
designs in `docs/design/` (backup, clock-power-health, first-boot-handover,
password-and-unlock, usb-creator-and-distribution), and Debian 13 sources at the
versions listed in section 13. Anything not confirmed from a source is marked
**needs a test**, and section 14 gives the exact test.

> **Reconciled 2026-12-11.** Where this document and `docs/decisions.md`
> differ, `decisions.md` wins; the edits below are already applied in the text.
> This document **owns** every mechanism that writes or chooses start-up code:
> `own-disk`, `install-bootloader`, the `dracut`/`update-grub` wrappers,
> `check-grub-cfg`, all Flint GRUB scripts and menu entries, the start
> counter and `flint-boot-ok`, plus offline updates, repair, Undo and the
> snapshot rules. Changes made in reconciliation:
>
> 1. **Package split (decisions D1).** The start-up code moves from
>    `flint-updates` into a new package **`flint-boot`**: the two wrappers and
>    their diversions, `own-disk`, `install-bootloader`, `check-grub-cfg`,
>    `01_flint_tries`, a new `05_flint`, `41_flint`, `40-flint-updates.cfg`
>    (`GRUB_DEFAULT=saved`), `zz-flint-default`, `flint-boot-ok` and the
>    graphics watchdog. `flint-updates` keeps preflight, finish, repair,
>    Undo, retention and the daily check, and depends on `flint-boot`. The
>    handover, Change password and Back up Flint call `flint-boot`'s tools and
>    never run `grub-install` or `grub-set-default` themselves.
> 2. **All one-time entries** (decisions D3) are listed in §7.3: `flint-setup`
>    and `flint-proof` (handover), `flint-check` (password change),
>    `flint-undo`, `flint-previous` and `flint-safe-graphics`. One mechanism:
>    `grub-reboot <id>`, always through the checked wrapper `boot-once` (§7.7).
> 3. **Third failed start** (decisions D5): the default becomes
>    `flint-previous` if `41_flint` emits it, otherwise `flint-safe-graphics`
>    (from `research/hardware-compatibility.md` §1.5). One counter; HW's 30-s
>    counter is dropped and replaced by its graphics watchdog.
> 4. **Key-expiry gate** (decisions E6): a release build fails at 120 days, dev
>    builds warn (as built in `ecae43e`), replacing 90/180 days.
> 5. **Sizes** (decisions D6): `/boot` 2 GiB; shipped image about 8.7 GB
>    (system plus 256 MiB, `first-boot-handover.md` §8.1), not 12 GiB.
> 6. **Kernels** (decisions M1): the backports kernel is the default once
>    test HW-T1 passes; Debian's 6.12 kernel stays installed and is never
>    removed by the kernel tidy; it appears under GRUB's "Advanced options".
> 7. **Notices** U-1…U-15 go through `flint-health` (`clock-power-health.md`
>    §4), the single notifier.
> 8. §11.4's proposals are applied in the other documents. "Repair start-up
>    files" from Windows is not in v1 (decisions N6); repairing a stick from
>    its spare is (§16.4, task W4.4).
> 9. Test IDs `T-Un` are now `UP-n`.
>
> **Changed after W0.2 and the gap analysis (2026-12-11).** §16 at the end
> holds the full list; in short: every one-time start goes through
> `/usr/lib/flint/boot-once`, which refuses an id missing from `grub.cfg`
> (W0.2 Q7.2); the check entries use `tries=4`; W0.2 confirmed `grub-reboot`,
> `save_env`, `load_env` and `smbios` in Debian's signed GRUB in all three
> modes, and that a one-time entry is spent even after a power cut (HO-4,
> PW-G1, HW-T3 passed as prototypes); the Secure Boot CA facts in §9.4 are
> verified; a new kernel counts as *installed* after the soft restart and
> *active* only after a full start (§16.2); a start-up file check (§16.3);
> per-app update freshness (§16.5); new tests UP-23 to UP-28.

---

## 0. Decisions for the owner

1. **Updates install while Flint restarts, on a "Please don't unplug" screen,
   not while you work.**
   *Recommended: yes.* This is the safest choice, because nothing else is running
   while system files are replaced. Clicking "Update" in Discover downloads the
   updates, and you then choose "Install Updates and Restart".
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
- **Every boot-file write is atomic.** The initramfs and `grub.cfg` are written
  next to the old file and renamed over it. A new `grub.cfg` is refused if any
  of its menu entries points to a kernel that has no finished initramfs.
- **One helper writes the boot code: `install-bootloader`.**
  - On the ESP it writes shim, GRUB and MokManager into `EFI/BOOT`, using the
    same atomic copy, in a safe order, and never downgrading.
  - It refreshes the BIOS core.
  - It writes only to the disk derived from the running root (`own-disk`).
  - No Debian maintainer script touches the ESP any more.
- **Interrupted updates are repaired at the next start, with no questions.** If
  an update was cut off, `flint-update-repair` runs before the sign-in screen on
  the next boot. It runs `dpkg --configure -a`, finishes or reinstalls
  half-installed packages from the download cache, and redoes the boot files.
  If that isn't enough, it tries again online.
- **The last resorts need no terminal.**
  - The start-up menu falls back to the previous kernel automatically after two
    starts that didn't finish.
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

1. Discover's notifier says that updates are available, and the user clicks
   **Update**. Discover downloads them; the desktop keeps working. Discover then
   shows "Restart to install updates" and a **Restart** button.
2. Restart, from Discover or from the logout screen, shows Plasma's logout
   greeter. Its default button and countdown action are **Install Updates and
   Restart**, and it also offers **Install Updates and Shut Down**. (Plasma 6.3.6
   `Logout.qml` and `shutdowndlg.cpp`; plain "Restart" and plain "Shut Down" call
   `cancelSoftwareUpdate` and leave the updates waiting.)
3. The PC restarts, GRUB starts Flint, and the user types the disk password.
4. Plymouth shows **Installing updates / Please don't unplug Flint or turn off
   the computer** with a progress bar. This screen is P-1, the existing `[updates]`
   section of `flint.plymouth`.
5. Then one of two things happens:
   - after "Install Updates and Restart", Flint shows the sign-in screen with no
     second password prompt (`soft-reboot`, §3.6);
   - after "Install Updates and Shut Down", the PC switches off.
   The second path still asks for the disk password once, at step 3, because the
   installation needs the unlocked system. The "updates waiting" reminder (U-10)
   therefore points to *Restart*, which is the more natural choice.

### 3.2 Configuration

`/etc/xdg/discoverrc` (owned by `flint-apps`, which already ships this file;
two packages can't ship the same path, so the task building updates adds
these lines to `flint-apps`' file; W1.3 left a note there saying so):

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
`/etc/polkit-1/rules.d/50-flint-updates.rules` (`hooks/60-apps.sh:53`) may
therefore no longer be needed. **Needs a test (UP-17):** run the update with the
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

Flint adds
`/etc/systemd/system/packagekit-offline-update.service.d/flint.conf`:

```ini
[Service]
# Flint decides what happens after the update (soft-reboot or power-off).
FailureAction=none
ExecStartPre=/usr/lib/flint/update-preflight
ExecStopPost=/usr/lib/flint/update-finish
```

- **Preflight exit codes.** If `update-preflight` exits 0, the update goes
  ahead. Any other exit code postpones it: `ExecStart` doesn't run, and the unit
  fails.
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

```sh
#!/bin/sh
# own-disk: print /dev/disk/by-diskseq/<N> of the disk the running root is on.
set -eu
fail() { echo "own-disk: $*" >&2; exit 1; }
dm=$(basename "$(readlink -f "$(findmnt -no SOURCE -T / | sed 's/\[.*//')")")   # dm-0
[ "$(cat /sys/class/block/$dm/dm/uuid | cut -c1-6)" = CRYPT- ] || fail "root is not on LUKS"
set -- /sys/class/block/$dm/slaves/*; [ $# -eq 1 ] || fail "root has $# backing devices"
part=$(basename "$1")                                   # sdb4
[ "$(cat /sys/class/block/$part/partition)" = 4 ] || fail "root is not partition 4"
disk=$(basename "$(readlink -f /sys/class/block/$part/..)")   # sdb
seq=$(cat /sys/class/block/$disk/diskseq)
D=/dev/disk/by-diskseq/$seq
want=$(sed -n 's/.*rd\.luks\.uuid=\(luks-\)\{0,1\}\([^ ]*\).*/\2/p' /proc/cmdline)
[ "$(cryptsetup luksUUID "$D-part4")" = "$want" ] || fail "LUKS UUID differs from the boot command line"
[ "$(lsblk -ndo PARTTYPE "$D-part1")" = 21686148-6449-6e6f-744e-656564454649 ] || fail "partition 1 is not BIOS boot"
[ "$(lsblk -ndo PARTTYPE "$D-part2")" = c12a7328-f81f-11d2-ba4b-00a0c93ec93b ] || fail "partition 2 is not an ESP"
[ "$(findmnt -no MAJ:MIN /boot)" = "$(lsblk -ndo MAJ:MIN "$D-part3")" ] || fail "/boot is not partition 3 of this disk"
esp=$(findmnt --fstab --evaluate -no SOURCE /boot/efi)
[ "$(lsblk -ndo MAJ:MIN "$esp")" = "$(lsblk -ndo MAJ:MIN "$D-part2")" ] || fail "/boot/efi is not partition 2 of this disk"
echo "$D"
```

- The disk is found from the *running* root, so a second Flint stick, a backup
  stick or the host's disk can't be chosen, even when their UUIDs are identical.
  First-boot handover decision 5 makes them unique anyway.
- `diskseq` is a per-boot counter the kernel never reuses, so a stick that is
  replugged gets a new number, and an old path stops working instead of pointing
  at another device (`backup.md` §6 uses the same rule).
- The ESP check uses the fstab entry resolved by tag. If two sticks share the
  ESP UUID, `--evaluate` can resolve to the other one, the check fails, and
  nothing is written. That is the safe outcome.
- **Needs a test (UP-12):**
  - check that `/dev/disk/by-diskseq/<N>-part<K>` links exist on Debian 13 (udev
    257 `60-persistent-storage.rules`);
  - check that `findmnt --fstab --evaluate` resolves `UUID=` with two identical
    sticks attached.

### 3.5 `update-preflight`

`/usr/lib/flint/update-preflight` runs as root in `system-update.target`, before
any package changes. In order:

1. **Save the action.** It copies the action (`reboot` or `power-off`) from
   `/var/lib/PackageKit/offline-update-action` to
   `/var/lib/flint/updates/after`, writing a temporary file, syncing it and
   renaming it. Only then does it delete PackageKit's file, so
   `pk-offline-update` won't reboot by itself. If PackageKit's file is already
   gone (a pull during an earlier attempt), it keeps the saved value, or uses
   `reboot` if there is none.
2. **Setup in progress.** If `/var/lib/flint/handover/active` exists
   (first-boot-handover), it postpones with no message.
3. **Own disk.** It runs `own-disk`. If that fails, it postpones with P-5 and U-7.
4. **Battery.** It reads `/sys/class/power_supply/*`. If any `type=Battery` has
   `capacity` < 30 and no `Mains` or `USB` supply is `online=1`, it postpones
   with P-3 and U-4. A PC with no battery passes. Test builds read
   `/etc/flint/test-battery` instead (UP-8).
5. **Unfinished dpkg work.** `flint-update-repair.service` is ordered before
   this unit (§6), so dpkg is consistent here. If `dpkg --audit` still reports
   something, it postpones with U-3, because repair already failed.
6. **Kernel tidy.** It keeps the running kernel (`uname -r`), the last kernel
   that started properly (`/var/lib/flint/kernel-ok`), and the newest installed
   kernel. It purges every other `linux-image-*` package:

   ```sh
   DEBIAN_FRONTEND=noninteractive apt-get -y -o Dpkg::Options::=--force-confdef \
       -o Dpkg::Options::=--force-confold purge <list>
   ```

   PackageKit never removes kernels, and Discover doesn't autoremove (apt's
   `APT::NeverAutoRemove::KernelCount` only acts on `autoremove`), so without
   this step `/boot` fills up.
7. **Room in `/boot`.** If the prepared update brings *k* new kernels, it needs
   `df /boot` available ≥ *k* × 180 MiB + 200 MiB. If that fails, it purges down
   to {running, newest} and checks again. If it still fails, it postpones with
   P-9 and U-6, because that is a Flint sizing fault.
8. **Space and snapshot.** See §8.2. It takes the snapshot, installs without
   one (U-8), or postpones (P-4, U-5).
9. It exits 0.

**To postpone**, preflight:

- removes `/system-update`;
- writes `/var/lib/flint/updates/rearm`;
- writes the notice (§10);
- shows the P message for 8 seconds;
- exits 75. `update-finish` then carries out the saved action.

On the next start, `flint-update-rearm.service` (`ConditionPathExists=` the rearm
file, `After=packagekit.service`, `WantedBy=multi-user.target`) runs
`pkcon offline-trigger` and deletes the rearm file. The logout greeter then
offers "Install Updates and Restart" again.

`pkcon offline-trigger` exists in packagekit-tools 1.3.1, and it recreates the
trigger from the still-present `prepared-update` file. **Needs a test (UP-8):**
confirm that the greeter offers the install buttons after a rearm.

### 3.6 `update-finish`

```sh
#!/bin/sh
# ExecStopPost of packagekit-offline-update.service
after=$(cat /var/lib/flint/updates/after 2>/dev/null || echo reboot)
rm -f /system-update /var/lib/flint/updates/after
if [ "$SERVICE_RESULT" != success ] && [ ! -e /var/lib/flint/updates/rearm ]; then
    /usr/lib/flint/update-repair --inline        # §6; same steps as at boot
fi
[ -e /var/lib/flint/updates/rearm ] || apt-get clean
/usr/lib/flint/install-bootloader --self || true # no-op if nothing changed (§5)
sync
case $after in
  power-off) plymouth display-message --text="$P7"; systemctl --no-block poweroff ;;
  *)         plymouth display-message --text="$P8"
             systemctl --no-block soft-reboot || systemctl --no-block reboot ;;
esac
```

`systemctl soft-reboot` (systemd 257, `systemd-soft-reboot.service(8)`) shuts
down userspace and starts it again on the same kernel. It skips the firmware,
GRUB and the initramfs, so the LUKS root stays unlocked and no password is asked
for. `/run` survives. A new kernel runs from the next cold start. U-14 asks for
that restart if the running kernel is older than the newest installed one for 7
days. An update that brings a new kernel works with the old kernel in the
meantime, because Debian keeps the old kernel's modules. The kernel tidy never
removes the running kernel.

**Needs a test (UP-13):**

- check that soft-reboot works with a LUKS2 root on dm-crypt opened in the
  initramfs, i.e. that `systemd-cryptsetup@luks-….service` stopping doesn't fail
  the transition;
- check that SDDM, NetworkManager and the user session come up normally.

If any of that fails, the fallback is `systemctl reboot` (one more password
prompt) and decision 2 becomes moot.

### 3.7 Updates waiting, app installs and Flatpak

- **Updates waiting.** A plain Restart or Shut Down cancels the prepared update,
  but it stays downloaded. If `prepared-update` is older than 7 days, the daily
  job posts U-10.
- **App installs.** Discover installs apt apps online. That isn't an update, and
  the user expects to use the app straight away. A pull during an install is
  handled by the same repair (§6).
- **Flatpak.** Discover's Flatpak backend updates online even in offline mode.
  Flatpak writes objects into its OSTree repository and switches the app's
  deployment in one rename, so a pull leaves either the old or the new version.
  **Needs a test (UP-16):** kill the VM during a Flatpak runtime update, then
  check `flatpak repair --system --dry-run` and that the app starts. If it
  breaks, add `flatpak repair --system` to the repair service, gated on the
  unclean-shutdown marker from clock-power-health §8.4.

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

`flint-boot-ok.service` (§7.4) writes `/var/lib/flint/kernel-ok` with
`uname -r` once a start reached the sign-in screen and stayed up for 2 minutes.
The kernel tidy (§3.5 step 6) never removes that kernel.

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

**Fix: two wrappers installed with `dpkg-divert`** by `flint-updates`' preinst,
and removed again in its postrm:

```sh
dpkg-divert --package flint-updates --rename --divert /usr/bin/dracut.distrib --add /usr/bin/dracut
dpkg-divert --package flint-updates --rename --divert /usr/sbin/update-grub.distrib --add /usr/sbin/update-grub
```

Debian's `/etc/kernel/postinst.d/dracut` runs `dracut -q --force
$bootdir/initrd.img-$version $version` through `PATH`. `zz-update-grub` (shipped
by grub2-common, like `update-grub`) runs `update-grub`. The grub-efi postinst
also ends with `update-grub` (`debian/postinst.in` line 791). So every Debian
path, plus `flint-theme`'s `update-boot-splash` and `update-boot-menu` and the
build hook `90-initramfs.sh`, goes through the wrappers.

`/usr/bin/dracut` (Flint wrapper):

```sh
#!/bin/sh
# Builds /boot/initrd.img-* as <file>.flint-new, then renames it into place.
set -eu
REAL=/usr/bin/dracut.distrib
out=
first=1
for a do
  [ $first = 1 ] && { set --; first=0; }
  case $a in /boot/initrd.img-*[!w]) out=$a; a=$a.flint-new ;; esac   # not *.flint-new
  set -- "$@" "$a"
done
[ -n "$out" ] || exec "$REAL" "$@"
if [ "$(stat -c %d:%i /)" = "$(stat -Lc %d:%i /proc/1/root 2>/dev/null)" ]; then
  mountpoint -q /boot || { echo "flint: /boot is not mounted; not building $out" >&2; exit 1; }
fi
rm -f "$out.flint-new"
old=$(stat -c %s "$out" 2>/dev/null || echo 157286400)
need=$(( old * 13 / 10 / 1024 ))
avail=$(df -Pk /boot | awk 'NR==2 {print $4}')
[ "$avail" -ge "$need" ] || { echo "flint: not enough room in /boot for $out" >&2; exit 1; }
if ! "$REAL" "$@" || [ ! -s "$out.flint-new" ]; then
  rm -f "$out.flint-new"; exit 1
fi
sync "$out.flint-new"
mv -f "$out.flint-new" "$out"
sync -f /boot/
```

- The previous initramfs is never deleted or truncated: if anything fails, the
  old file stays, and the script exits non-zero.
- When this runs from dpkg, the kernel package stays half-configured, so the
  repair at the next start runs it again (§6).
- `/boot` is ext4 with the default `data=ordered`. `rename(2)` over an existing
  file is atomic, and the explicit `sync` of the new file before the rename makes
  the new contents durable first.
- The case pattern `*[!w]` excludes names that already end in `.flint-new`.

`/usr/sbin/update-grub` (Flint wrapper):

```sh
#!/bin/sh
set -eu
cfg=/boot/grub/grub.cfg
new=$cfg.flint-new
if [ "$(stat -c %d:%i /)" = "$(stat -Lc %d:%i /proc/1/root 2>/dev/null)" ]; then
  mountpoint -q /boot || { echo "flint: /boot is not mounted" >&2; exit 1; }
fi
rm -f "$new"
grub-mkconfig -o "$new"
if ! /usr/lib/flint/check-grub-cfg "$new"; then
  rm -f "$new"
  echo "flint: kept the previous start-up menu; a kernel is not ready yet" >&2
  exit 0
fi
sync "$new"
mv -f "$new" "$cfg"
sync -f /boot/grub/
```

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

This is the same helper `backup.md` §8.6 asks for, with these modes:

- `--self`: the running stick, via `own-disk`.
- `--disk D --boot B --esp E`: build and backup.
- `--force`: rewrite everything, used by repair and the build.

**Keeping Debian's scripts off the ESP.**

- The grub-efi-amd64 postinst runs `grub-install` only if
  `/boot/grub/x86_64-efi/core.efi` exists (`debian/postinst.in` line 738).
  Flint's build no longer runs `grub-install --target=x86_64-efi`, so
  `core.efi` never exists, and `install-bootloader` deletes it if an older image
  has one.
- shim-signed's postinst acts only if `/boot/efi/EFI/$bootloader_id` exists,
  that is `EFI/flint` (shim-signed 1.51~1+deb13u1 `debian/postinst`).
  `install-bootloader` deletes `EFI/flint/` if present.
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
1. T=$(own-disk) (or --disk). ESP=/boot/efi (automounted, §5.4), BOOT=/boot.
2. Verify source files: dpkg --verify shim-signed shim-helpers-amd64-signed
   grub-efi-amd64-signed grub-efi-amd64-bin grub-pc-bin  → must print nothing.
3. Versions now:  shim=$(dpkg-query -W -f '${Version}' shim-signed)
                  grub=$(dpkg-query -W -f '${Version}' grub-efi-amd64-signed)
   Versions on the stick: $ESP/EFI/BOOT/flint-bootloader.txt (shim=…, grub=…).
   Copy only if a file is missing, --force is given, or the package version is
   newer (dpkg --compare-versions gt). Never downgrade (after an Undo, §7).
4. Secure Boot CA check (usb-creator design item 5): if the shim on the ESP has a
   signature chaining to "Microsoft UEFI CA 2023" (sbverify --list), refuse a
   new shim that lacks it, and post U-3.
5. Copy, each as: cp SRC DST.new; sync DST.new; mv -f DST.new DST; sync -f DIR
   a. /usr/lib/grub/x86_64-efi/*.mod,*.lst → /boot/grub/x86_64-efi/  (minus core.efi)
      /usr/share/grub/unicode.pf2         → /boot/grub/fonts/unicode.pf2
   b. /usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed → EFI/BOOT/grubx64.efi
   c. /usr/lib/shim/mmx64.efi.signed                    → EFI/BOOT/mmx64.efi
   d. generated stub                                    → EFI/BOOT/grub.cfg
        search.fs_uuid <findmnt -no UUID /boot> root
        set prefix=($root)'/grub'
        configfile $prefix/grub.cfg
   e. /usr/lib/shim/shimx64.efi.signed                  → EFI/BOOT/BOOTX64.EFI   (last)
   f. rm -f EFI/BOOT/fbx64.efi EFI/BOOT/BOOTX64.CSV; rm -rf EFI/flint
   g. write EFI/BOOT/flint-bootloader.txt (same .new/rename)
6. BIOS (§5.3).
7. Re-assert debconf: grub2/update_nvram=false, grub2/force_efi_extra_removable=false.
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
  is starting from a spare stick and updating (reconciled: "Repair start-up files" is not in v1, decisions N6). The risk window is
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
| After every dpkg run | `/etc/apt/apt.conf.d/80flint-updates`: `DPkg::Post-Invoke { "/usr/lib/flint/install-bootloader --self --quiet \|\| true"; };` Exits in well under a second if nothing changed |
| After an offline update | `update-finish` (§3.6) |
| At every start, before the sign-in screen | `flint-update-repair.service` (§6) runs `install-bootloader --self --check`: it compares the versions file and the presence of each file, and repairs if anything is wrong |
| At build | `build.sh` runs `install-bootloader --disk $LOOP --boot $MNT/boot --esp $MNT/boot/efi --force` inside the chroot (§11) |
| Back up Flint | `backup.md` §8.6, with `--disk` |

### 5.3 BIOS core (L3)

Step 6 of `install-bootloader`:

```sh
v=$(dpkg-query -W -f '${Version}' grub-pc-bin)
if [ "$(cat /boot/grub/flint-bios.version 2>/dev/null)" != "$v" ] || [ "$FORCE" ]; then
  grub-install --target=i386-pc --boot-directory=/boot --no-floppy "$T"
  printf '%s\n' "$v" > /boot/grub/flint-bios.version.new && sync /boot/grub/flint-bios.version.new
  mv -f /boot/grub/flint-bios.version.new /boot/grub/flint-bios.version && sync -f /boot/grub/
fi
```

- **Target.** `$T` is `/dev/disk/by-diskseq/<N>` from `own-disk`, never `/dev/sdX`
  or a debconf device list.
- **What it writes.** `grub-install` writes `boot.img` into the protective MBR's
  first 440 bytes, `core.img` into partition 1, and modules into
  `/boot/grub/i386-pc`. The version record is written last, so an interrupted
  run is redone at the next start.
- **Risk window.** A pull during these roughly 2 seconds can leave old core and
  new modules, which breaks only BIOS starts. UEFI starts still work and repair
  the BIOS core.
- **Pin.** `config/apt/flint.pref` gains:

  ```text
  Package: grub-pc
  Pin: release *
  Pin-Priority: -1
  ```

  This stops `grub-pc`'s postinst (`grub-pc/install_devices`) from ever choosing
  a disk.

### 5.4 Mount options (L4)

`build.sh` fstab lines 182–183 become:

```text
UUID=<boot>  /boot      ext4  noatime,nofail                                                         0 2
UUID=<esp>   /boot/efi  vfat  umask=0077,noatime,flush,noauto,nofail,x-systemd.automount,x-systemd.idle-timeout=60  0 2
```

- The ESP is mounted only while something touches it, and is unmounted (clean
  FAT dirty bit) 60 seconds after.
- A damaged ESP or `/boot` no longer stops the start at a locked emergency
  shell.
- Because of `nofail`, every writer checks `mountpoint -q /boot` before writing
  (§4.3).
- **Needs a test (UP-12):** check that `grub-install --target=i386-pc` and
  `install-bootloader` trigger the automount correctly, and that
  `findmnt --fstab` matching still works.

The first-boot handover (usb-creator design, line 515) regenerates fstab with
`PARTUUID` tags. It must keep these options.

---

## 6. Automatic repair after an interruption (H6, M3)

### 6.1 What marks an interruption

`/etc/apt/apt.conf.d/80flint-updates` also has:

```text
DPkg::Pre-Invoke  { "mkdir -p /var/lib/flint/updates && touch /var/lib/flint/updates/dpkg-running && sync"; };
DPkg::Post-Invoke { "rm -f /var/lib/flint/updates/dpkg-running"; };
```

apt runs these around its dpkg calls (`apt-pkg/deb/dpkgpm.cc`, `RunScripts`).
PackageKit's apt backend uses the same libapt-pkg package manager, so the hooks
run for Discover too. **Needs a test (UP-17).** `Post-Invoke` is not run when
dpkg fails, so the marker stays, which is the intended behaviour.

`flint-update-repair.service` runs if **any** of these holds:

- the marker exists;
- `dpkg --audit` prints anything;
- `/var/lib/dpkg/updates/` holds a file whose name is all digits. This is the
  test apt 3.0.4 uses before refusing with "dpkg was interrupted, you must
  manually run 'dpkg --configure -a'" (`apt-pkg/deb/debsystem.cc`, `Lock`);
- PackageKit's results file says `Success=false` with the "did not complete"
  text;
- `install-bootloader --self --check` fails.

### 6.2 The unit

`/usr/lib/systemd/system/flint-update-repair.service`:

```ini
[Unit]
Description=Flint: finish an interrupted update
DefaultDependencies=no
Requires=sysinit.target local-fs.target
After=sysinit.target local-fs.target systemd-tmpfiles-setup.service
Before=display-manager.service systemd-user-sessions.service packagekit-offline-update.service packagekit.service
ConditionPathExists=!/etc/initrd-release

[Service]
Type=oneshot
ExecStart=/usr/lib/flint/update-repair --boot
TimeoutStartSec=infinity
StandardOutput=journal

[Install]
WantedBy=multi-user.target system-update.target
```

### 6.3 What `update-repair` does

All steps are non-interactive (`DEBIAN_FRONTEND=noninteractive`,
`--force-confdef --force-confold`, as PackageKit's own non-interactive
transactions do):

```text
0. If no condition from 6.1 holds: install-bootloader --self --check; exit 0.
1. plymouth change-mode --system-upgrade; plymouth display-message --text="$P2"
2. dpkg --configure -a
3. dpkg packages whose wanted state is remove/purge but are half-done (dpkg-query
   -W -f '${db:Status-Abbrev} ${Package}\n' | awk '$1 ~ /^[rp]/')  → dpkg --purge/--remove
4. apt-get -y --no-download -f install
5. Packages in state half-installed, unpacked, half-configured, triggers-awaited,
   triggers-pending (status letters H U F W t) or reinst-required (R):
   apt-get -y --no-download install --reinstall <list>   (from /var/cache/apt/archives)
6. dpkg --configure -a; dpkg --audit must now be empty
7. install-bootloader --self --force ; update-grub
8. rm -f /var/lib/PackageKit/offline-update-competed /var/lib/flint/updates/dpkg-running
9. If PackageKit's prepared-update still lists versions that aren't installed
   (pkcon offline-get-prepared), touch /var/lib/flint/updates/rearm (§3.5).
10. Notice U-1.
```

- **Why steps 2–5.** PackageKit's own "Repair System" (the button in Plasma's
  "Failed Offline Update" notice) only runs apt's problem resolver (`fixBroken`
  in the apt backend). It never runs `dpkg --configure -a`, so it can't fix the
  usual case. Flint deletes the results file in step 8, so that notice doesn't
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

Preflight (§3.5 step 8) runs:

```sh
n=update-$(date -u +%Y%m%d-%H%M%S)
mkdir -p /.snapshots/updates
btrfs subvolume snapshot -r / /.snapshots/updates/$n
printf 'kernel=%s\ncreated=%s\n' "$(uname -r)" "$(date -u +%FT%TZ)" > /.snapshots/updates/$n.info.new
sync /.snapshots/updates/$n.info.new && mv /.snapshots/updates/$n.info.new /.snapshots/updates/$n.info
update-grub        # adds the Undo entry (§7.3)
```

- `@snapshots` is already mounted at `/.snapshots` (`build.sh:277`). A snapshot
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
- from the start menu, as `boot-once flint-undo` followed by `systemctl
  reboot`, so it uses the same initramfs path.

```sh
#!/bin/sh
# flint-undo-swap <top-level mount> <snapshot name>
set -eu
T=$1; s=$2
case $s in update-[0-9]*-[0-9]*) ;; *) exit 0 ;; esac
[ -d "$T/@snapshots/updates/$s" ] && [ -e "$T/@snapshots/updates/$s.info" ] || exit 0
[ -e "$T/@snapshots/updates/$s.used" ] && exit 0
btrfs subvolume delete "$T/@.undo" 2>/dev/null || true
btrfs subvolume snapshot "$T/@snapshots/updates/$s" "$T/@.undo"      # writable copy
for f in passwd group shadow gshadow subuid subgid; do cp -a "$T/@/etc/$f" "$T/@.undo/etc/$f"; done
rm -rf "$T/@.undo/etc/NetworkManager/system-connections"
cp -a "$T/@/etc/NetworkManager/system-connections" "$T/@.undo/etc/NetworkManager/"
rm -rf "$T/@.undo/var/lib/flint"; cp -a "$T/@/var/lib/flint" "$T/@.undo/var/lib/"
printf '%s\n' "$s" > "$T/@.undo/var/lib/flint/updates/undone"
btrfs filesystem sync "$T"
exch "$T/@.undo" "$T/@"                       # util-linux exch: RENAME_EXCHANGE, one step
btrfs filesystem sync "$T"
mv "$T/@.undo" "$T/@snapshots/updates/undone-$(date -u +%Y%m%d-%H%M%S)"
: > "$T/@snapshots/updates/$s.used"
btrfs filesystem sync "$T"
```

- **What is carried over.** Accounts and passwords, Wi-Fi networks and all of
  Flint's own state (handover, backup, health) are copied from the current
  system into the restored one. `@home` is a separate subvolume and is never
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

**dracut module** `/usr/lib/dracut/modules.d/91flint-undo/`:

- `module-setup.sh`:
  - `check()` returns 255, so the module is included only on request;
  - `depends()` echoes `systemd crypt btrfs`;
  - `install()` installs `btrfs`, `exch`, `cp`, `mv`, `date` and the script,
    plus the unit below, with `$systemctl -q --root "$initdir" add-wants
    initrd.target flint-undo.service`.
- `flint-undo.service`:

  ```ini
  [Unit]
  DefaultDependencies=no
  ConditionKernelCommandLine=flint.undo
  After=cryptsetup.target
  Before=sysroot.mount
  [Service]
  Type=oneshot
  ExecStartPre=/bin/plymouth display-message --text=Undoing the last update…
  ExecStart=/bin/sh -c 'd=/dev/mapper/luks-$(sed -n "s/.*rd\.luks\.uuid=\(luks-\)\{0,1\}\([^ ]*\).*/\2/p" /proc/cmdline); mkdir -p /run/flint-top && mount -o subvolid=5 "$d" /run/flint-top && /usr/lib/flint/flint-undo-swap /run/flint-top "$(sed -n "s/.*flint\.undo=\([^ ]*\).*/\1/p" /proc/cmdline)"; umount /run/flint-top'
  ```

- `/etc/dracut.conf.d/20-flint-undo.conf`: `add_dracutmodules+=" flint-undo "`.

**Needs a test (UP-9):** check the unit's ordering in the trixie initramfs: the
LUKS device is open, and `sysroot.mount` waits for the swap.

### 7.3 Start-up menu entries

`/etc/grub.d/41_flint` (in `flint-updates`) adds two top-level entries after
Debian's `10_linux` entries. It reuses `10_linux`'s way of building the entry:
`prepare_grub_to_access_device` for `/boot`, `root=` from `GRUB_DEVICE_UUID`,
`rootflags=subvol=@`, and `GRUB_CMDLINE_LINUX` plus
`GRUB_CMDLINE_LINUX_DEFAULT`.

- **`menuentry 'Flint with the previous version of Linux (<ver>)' --id flint-previous`.**
  `<ver>` is the kernel in `/var/lib/flint/kernel-ok`, if it differs from the
  newest. The entry adds `flint.fallback=1`.
- **`menuentry 'Undo the last update (back to <YYYY-MM-DD>)' --id flint-undo`.**
  It uses the newest snapshot in `/.snapshots/updates/` that has `.info`, no
  `.used`, is at most 30 days old, and whose `kernel=` still has a `vmlinuz` and
  an `initrd.img` in `/boot`. The entry boots that kernel and adds
  `flint.undo=<name>`. The date is shown numerically because GRUB's font may lack
  other scripts.

`/etc/grub.d/01_flint_tries` keeps a start counter in `grubenv`. `/boot` is
ext4, so GRUB's `save_env` works. GRUB script has no arithmetic, so the counter
uses fixed values:

```sh
cat <<'EOF'
if [ -s $prefix/grubenv ]; then load_env flint_tries; fi
if   [ "${flint_tries}" = "2" ]; then set flint_tries=3
elif [ "${flint_tries}" = "1" ]; then set flint_tries=2
elif [ "${flint_tries}" = "3" ]; then set flint_tries=3
else set flint_tries=1; fi
save_env flint_tries
if [ "${flint_tries}" = "3" ]; then set default=$FALLBACK; set timeout=10; fi
EOF
```

**Reconciled (decisions D5):** `01_flint_tries` (in `flint-boot`) writes
`FALLBACK=flint-previous` when `41_flint` will emit that entry (the same test:
`/var/lib/flint/kernel-ok` names an installed kernel other than the newest),
and `FALLBACK=flint-safe-graphics` otherwise.

**All Flint entries** (one list; every one-time start uses `boot-once <id>`, §7.7):

| ID | Emitted by | When | Adds to the normal command line |
|---|---|---|---|
| `flint-setup` | `05_flint` | handover phases `factory` … `proof-ok` | `rd.luks.key=U=/etc/flint/factory.key flint.setup=factory` |
| `flint-proof` | `05_flint` | phase `proof-pending` | `tries=4` instead of `tries=0` (3 typed attempts; W0.2), `flint.proof=handover` |
| `flint-check` | `05_flint` | a password change is pending | `tries=4` instead of `tries=0`, `flint.proof=change flint.hint=changed`, `flint.kbd=<new>` if the layout changes |
| `flint-previous` | `41_flint` | `kernel-ok` differs from the newest kernel | `flint.fallback=1` |
| `flint-undo` | `41_flint` | a usable update snapshot exists | `flint.undo=<name>` |
| `flint-safe-graphics` | `41_flint` | always (shown as "Flint with basic graphics") | `nomodeset` (or `module_blacklist=nouveau` on a PC remembered as hybrid), `flint.safegfx=1`; `gfxpayload=keep` |

If no `flint-previous` entry exists (the newest kernel is also the last good
one), GRUB treats the unknown default as entry 0 and starts normally.
`/etc/default/grub.d/40-flint-updates.cfg` sets `GRUB_DEFAULT=saved`. With no
`saved_entry` set, that is the first entry (the newest kernel), as today. The
script is generated only when `/var/lib/flint/handover/state` has `phase=done`,
so setup restarts aren't counted.

### 7.4 Marking a good start: `flint-boot-ok`

`flint-boot-ok.timer` is wanted by `graphical.target`, with `OnActiveSec=2min`.
It starts `flint-boot-ok.service` (oneshot), which runs:

```sh
systemctl is-active -q display-manager.service || exit 0
grub-editenv /boot/grub/grubenv unset flint_tries
uname -r > /var/lib/flint/kernel-ok.new && mv /var/lib/flint/kernel-ok.new /var/lib/flint/kernel-ok
if grep -qw flint.fallback=1 /proc/cmdline; then
  grub-editenv /boot/grub/grubenv set saved_entry=flint-previous   # stay on it
  post notice U-15
fi
```

`/etc/kernel/postinst.d/zz-flint-default` runs `grub-editenv … unset
saved_entry` whenever a kernel newer than every installed one arrives, so each
new kernel gets a fresh try.

What the user sees in each case:

- **The newest kernel fails on this PC** (black screen, no USB): two starts
  don't finish, the third start picks the previous kernel by itself after a
  visible 10-second menu, and Flint keeps using it until the next kernel update
  (U-15).
- **Two starts abandoned at the password prompt** count the same way. The user
  then simply runs one kernel version older until the next update. That is the
  accepted cost of a rule that needs no expert.
- **A failure after the sign-in screen has been up for 2 minutes** isn't
  detected. Undo remains for that case.

### 7.5 Start menu: "Undo the last update"

There is a `.desktop` entry in the System category, shown only while an Undo
snapshot is available (`flint-health` toggles `NoDisplay` in
`~/.local/share/applications`). It runs `pkexec /usr/lib/flint/undo-request`
(polkit action `org.flint.undo`, `auth_admin_keep`, so the user's own password
is asked). The script:

1. shows a `kdialog` confirmation (U-9a);
2. runs `boot-once flint-undo` (§7.7);
3. runs `systemctl reboot`.

### 7.6 After an Undo: `flint-after-undo.service`

It runs at the next start, before the display manager, with
`ConditionPathExists=/var/lib/flint/updates/undone`, and:

1. moves a leftover `@.undo` to `@snapshots/updates/undone-*` and writes
   `.used`, if the swap was interrupted;
2. recreates the nested `/var/cache/apt/archives` subvolume if it is missing;
3. removes every `/boot/{vmlinuz,initrd.img,System.map,config}-X` whose kernel
   package dpkg no longer lists (`dpkg-query -S /boot/vmlinuz-X` fails). Those
   files came from the undone update;
4. builds any missing initramfs (via the atomic wrapper) and runs `update-grub`;
5. runs `install-bootloader --self --check`. The ESP stays at its newer version
   because the helper never downgrades, and a newer shim and GRUB boot an older
   system fine;
6. sets the notice U-9 and removes the `undone` marker.

---

### 7.7 `boot-once`: the only way to arm a one-time start (W0.2)

`grub-reboot` accepts any string. If the id is missing from `grub.cfg` (for
example `update-grub` ran before the state that makes `05_flint` emit it),
GRUB silently starts the default. W0.2 hit exactly this: six "proof" starts
were really factory-key starts. `/usr/lib/flint/boot-once <id>` (package
`flint-boot`):

1. takes the `flint-boot` lock;
2. if `grep -q -- "--id $id" /boot/grub/grub.cfg` fails, runs the
   `update-grub` wrapper once and checks again;
3. if the id is still missing, exits 3 with "start-up entry <id> is missing"
   and does **not** arm anything; the caller shows an error instead of
   restarting;
4. otherwise runs `grub-reboot "$id"` and checks `grub-editenv list` shows
   `next_entry=$id`.

Callers: the handover (`flint-proof`), Change password (`flint-check`), Undo
(`flint-undo`). Nobody calls `grub-reboot` directly; a smoke check greps the
Flint packages for it (UP-26).

## 8. Snapshot retention, space and battery

### 8.1 Retention

`flint-updates-daily.timer` (system, `OnCalendar=daily`, `Persistent=true`,
`RandomizedDelaySec=30min`) runs `flint-updates-daily`. It touches only names
under `/.snapshots/updates/`. It never touches `flint-space-reserve` or
`flint-backup/` (clock-power-health §4.2, `backup.md` §4).

It deletes:

- incomplete snapshots (no `.info`);
- `update-*` snapshots older than 30 days, keeping only the newest two;
- `undone-*` older than 7 days;
- everything except the newest `update-*` when free space is below 3 GiB;
- everything when free space is below 1.5 GiB.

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
update of 5–15 minutes on USB 3 with plenty of margin, and the check happens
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

- **Build gate** (`build.sh`, new step after sources are installed). For every
  `Signed-By` keyring and the Flathub key it runs `gpg --show-keys
  --with-colons`. A release build fails if a signing-capable key expires within
  120 days; dev builds only warn (reconciled; as built in `ecae43e`).
  - Today this **fails** for Proton VPN (82 days) and warns for Element and
    Flathub.
  - The fix is to fetch each vendor's refreshed key and record it in
    `config/apt/keys/README`.
- **Daily check** (`flint-updates-daily`):
  - `gpg --show-keys` on each source's keyrings: if all of a source's keys
    expire within 30 days, it posts U-11 (with a not-yet-expired wording).
  - For each source, the age of its `/var/lib/apt/lists/*InRelease`: if
    Debian's lists are fresh (under 3 days) and a vendor's are over 30 days old,
    it posts U-12. This is what security-sol I1 asks for: "Discover visibly
    reports stale sources". It doesn't depend on Discover, which doesn't show
    per-source failures. **Needs a test (UP-11):** what Discover and PackageKit
    show when a source fails verification.
  - `flatpak remote-ls --system flathub --cached` age: the same rule.

### 9.3 `flint-vendor-keys` (decision 5)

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
  `flint-theme` and `flint-system` (from clock-power-health), which today only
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
  everywhere again.
- **The spare path** *(replaces the USB Creator proposal, decisions N6)*:
  start from the spare, then Back up Flint's "Repair a Flint stick that won't
  start" writes current start-up code to the main stick (§16.4).
- **Wording.** The user guide and the "Security Policy Violation" page carry the
  wording in §10.3.
- **L6.** Booting Flint's shim on a PC with an *older* `SbatLevel` raises that
  PC's level. This is inherent to shim and can't be avoided while keeping Secure
  Boot support. Document it in SPEC "Host disks: hands off" as the one known
  host change, and measure it in UP-15.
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

`flint.plymouth` (in `flint-theme`) needs two changes:

- a `[system-upgrade]` section, used for repair and Undo, with `Title` and
  `SubTitle` as below and `SuppressMessages=false`;
- `SuppressMessages=false` in `[boot-up]`, so the postpone lines can be shown
  with `plymouth display-message`.

**Needs a test (UP-13):** confirm visually that the lines appear and that no
systemd status text leaks through.

| # | When | Title / text |
|---|---|---|
| P-1 | Offline update installing (existing `[updates]` section) | **Installing updates** — Please don't unplug Flint or turn off the computer. *(progress bar)* |
| P-2 | Repair running (`[system-upgrade]`) | **Finishing an update** — Please don't unplug Flint or turn off the computer. |
| P-3 | Postponed: battery | Updates will wait: the battery is low. Plug in the charger and restart to install them. |
| P-4 | Postponed: space | Updates will wait: your Flint stick is too full. Flint will tell you how much space to free. |
| P-5 | Postponed: other stick | Updates will wait: Flint couldn't be sure which stick it is running from. Unplug other USB sticks and restart. |
| P-6 | Undo (`[system-upgrade]`, title replaced) | **Undoing the last update** — Please don't unplug Flint or turn off the computer. |
| P-7 | Done, power-off | Updates installed. Switching off… |
| P-8 | Done, back to Flint | Updates installed. Starting Flint… |
| P-9 | Postponed: `/boot` | Updates will wait because of a fault in Flint's start-up area. Flint will explain after you sign in. |

### 10.2 Desktop notices

Notices are delivered through `flint-health`, the per-user notifier in
clock-power-health §4. Root writes `/var/lib/flint/updates/notices/<id>.json`
(mode 0644, no secrets: `{"id","urgent","created","args"}`). `flint-health`
shows each notice under its rules: at most one non-urgent notice per session,
and ⚠ notices every login until resolved. It records what it has shown in
`~/.local/state/flint/health.json`. Root deletes a notice when its cause is gone.
"Stick almost full" is already H-3 and H-4 in that design and isn't repeated
here.

| # | When | Text | Buttons |
|---|---|---|---|
| U-1 | Repair finished | **Flint finished installing an update that was interrupted.** Everything is up to date. | OK |
| U-2 ⚠ | Repair failed offline; online retry pending | **Flint couldn't finish an interrupted update yet.** It will try again when you're connected to the internet. Your files are safe. | OK |
| U-3 ⚠ | Online retry failed, or preflight found dpkg still broken | With an Undo copy: **Flint couldn't finish an update.** Some programs may not work properly. You can undo the last update: Flint will restart and go back to how it was on {date}. Your files are kept. Without one: **Flint couldn't finish an update.** Some programs may not work properly. Back up your files to another drive, then get help or a new Flint stick. | Undo the last update · Later / Open Files |
| U-4 | Postponed: battery | **Updates weren't installed because the battery was low.** Plug in the charger, then restart Flint to install them. | OK |
| U-5 | Postponed: space | **Updates weren't installed because your Flint stick is too full.** Free up {n} GB, then restart Flint to install them. | Open Files |
| U-6 ⚠ | Postponed: `/boot` | **Updates weren't installed because Flint's start-up area is full.** This is a fault in Flint, not something you did. Flint keeps working, but it can't install updates until Flint itself is fixed. | OK |
| U-7 | Postponed: own-disk check | **Updates weren't installed because Flint couldn't be sure which stick it was running from.** Unplug other USB sticks and drives, then restart Flint to install them. | OK |
| U-8 | Installed without a snapshot | **Updates were installed, but there wasn't room to keep an undo copy this time.** | OK |
| U-9 | After Undo | **Flint is back to how it was on {date}.** Your files, passwords and Wi-Fi networks were kept. Apps installed since then are gone. Discover will offer the newer updates again. If they caused the problem, wait a few days before installing them. | OK |
| U-9a | Undo confirmation (kdialog, before Undo) | **Undo the last update?** Flint will restart and go back to how its programs and settings were on {date}. Your files, passwords and Wi-Fi networks are kept. Apps installed since then will be removed. | Undo and restart · Cancel |
| U-10 | Prepared updates waiting ≥ 7 days | **Updates have been waiting for {n} days.** To install them, choose Restart and then "Install Updates and Restart". It takes a few minutes. | OK · Remind me tomorrow |
| U-11 ⚠ | A source's key has expired, or expires within 30 days | **{App} can't get updates any more because its security key has expired.** {App} still works, but without security fixes. Install Flint's updates in Discover. If this message comes back, you need a newer Flint stick. (Before expiry: "…will stop getting updates on {date}…") | OK |
| U-12 | A source has been stale for 30 days | **{App} hasn't received updates for {n} days.** Flint is checking. If this message stays for another two weeks, you may need a newer Flint stick. | OK |
| U-13 ⚠ | 90 days before Debian LTS ends | **This version of Flint stops getting security updates on {date}.** Get a newer Flint stick before then. | OK |
| U-14 | Running kernel older than newest for 7 days | **Restart Flint to finish a security update.** | Restart now · Later |
| U-15 | Fallback kernel used | **Flint started with the previous version of its system core**, because the newest one didn't start properly on this computer. Everything works as before. Flint will try the newest one again after the next update. | OK |

### 10.3 Help text (user guide and the "Security Policy Violation" page)

> **"Security Policy Violation" when starting Flint.** This PC has blocked an
> older part of Flint's start-up code, or its list of trusted makers is out of
> date. Your files are fine. Start Flint on another computer, connect to the
> internet and install updates; afterwards Flint starts on this PC again. Or
> start from your spare Flint stick. If the PC is yours and runs Windows, let
> Windows Update finish: it brings the PC's newer trust list.
>
> Turning Secure Boot off for one start also works, **but on a PC with
> BitLocker, Windows then asks for its BitLocker recovery key** the next time
> it starts, until Secure Boot is back on. Have that key ready (it's in the
> owner's Microsoft account) and turn Secure Boot on again afterwards.

> **Flint doesn't start after an update.** Restart and watch the menu that
> appears for a few seconds. Choose "Undo the last update". Flint goes back to
> how it was before the update. Your files are kept.

---

## 11. Required changes

### 11.1 Partition layout and `build.sh`

| Where | Change |
|---|---|
| `build.sh:43` | (reconciled, decisions D6) image = root of system + 256 MiB, plus the 2 GiB `/boot` |
| `build.sh:243` | `--new=3:0:+2GiB` |
| `build.sh:182–183` (fstab) | The lines in §5.4 |
| After the subvolumes are created (`build.sh:277`) and the rootfs is copied (`:292`) | `rm -rf $MNT/var/cache/apt/archives && btrfs subvolume create $MNT/var/cache/apt/archives && mkdir $MNT/var/cache/apt/archives/partial` |
| `build.sh:300` and `:304` | Replace both `grub-install` calls with `chroot $MNT /usr/lib/flint/install-bootloader --disk /dev/disk/by-diskseq/$(cat /sys/class/block/$(basename $LOOP)/diskseq) --boot /boot --esp /boot/efi --force` (the loop device is bind-mounted as today) |
| `build.sh:308` | `update-grub` stays (now the atomic wrapper) |
| `build.sh:320` | Replace the silent `rm` of `fbx64.efi` with checks: `[ ! -e …/EFI/BOOT/fbx64.efi ] \|\| die`, `[ ! -e …/EFI/flint ] \|\| die`, `[ ! -e $MNT/boot/grub/x86_64-efi/core.efi ] \|\| die`, and `flint-bootloader.txt` and `flint-bios.version` present |
| New step after sources | Key-expiry gate (§9.2) |
| New | `FLINT_TEST=1`: adds `/usr/lib/flint/test-point`, `/etc/flint/test-battery` support and serial-console logging. A release build refuses it, like `FLINT_DEV` (first-boot-handover decision 7) |
| New | `DEBIAN_SNAPSHOT=<timestamp>`: builds from `snapshot.debian.org` for the old-stick tests |

### 11.2 Config and hooks

- `config/debconf.preseed`: `grub2/force_efi_extra_removable` becomes **false**.
  Keep `grub2/update_nvram false`.
- `config/apt/flint.pref`: add the `grub-pc` pin (§5.3).
- `config/apt/keys/README` and the vendor `.sources` files: second `Signed-By`
  keyring (§9.3), and refreshed Proton VPN, Element and Flathub keys before
  release.
- `hooks/60-apps.sh:53`: the polkit rule is changed or removed after UP-17.
- `hooks/90-initramfs.sh:10`: unchanged. It now goes through the wrapper, which
  skips the mount check in a chroot.
- `packages/flint-theme`: Plymouth sections (§10.1). `update-boot-splash` and
  `update-boot-menu` need no change, because they call the wrapped commands.

### 11.3 New packages `flint-boot` and `flint-updates`

**Reconciled (decisions D1):** the lines for the wrappers and diversions,
`own-disk`, `install-bootloader`, `check-grub-cfg`, `flint-boot-ok`,
`40-flint-updates.cfg` (renamed `40-flint-boot.cfg`), `01_flint_tries`,
`41_flint`, the new `05_flint` and `zz-flint-default` belong to **`flint-boot`**.
The rest stays in `flint-updates`, which depends on `flint-boot`.

```text
DEBIAN/preinst   dpkg-divert --add for /usr/bin/dracut and /usr/sbin/update-grub
DEBIAN/postrm    dpkg-divert --remove (on remove/purge)
DEBIAN/postinst  systemctl enable units; rebuild initramfs for all kernels (adds 91flint-undo); update-grub
usr/bin/dracut                         wrapper (§4.3)
usr/sbin/update-grub                   wrapper (§4.3)
usr/lib/flint/own-disk                 (§3.4)
usr/lib/flint/install-bootloader       (§5.1)
usr/lib/flint/check-grub-cfg           (§4.3)
usr/lib/flint/update-preflight         (§3.5)
usr/lib/flint/update-finish            (§3.6)
usr/lib/flint/update-repair            (§6.3)
usr/lib/flint/flint-undo-swap          (§7.2)
usr/lib/flint/undo-request             (§7.5)
usr/lib/flint/flint-updates-daily      (§8.1, §9.2, U-10, U-14)
usr/lib/systemd/system/flint-update-repair.service
usr/lib/systemd/system/flint-update-repair-online.service
usr/lib/systemd/system/flint-update-rearm.service
usr/lib/systemd/system/flint-after-undo.service
usr/lib/systemd/system/flint-boot-ok.{service,timer}
usr/lib/systemd/system/flint-updates-daily.{service,timer}
etc/systemd/system/packagekit-offline-update.service.d/flint.conf
etc/apt/apt.conf.d/80flint-updates     (Pre/Post-Invoke, §5.2, §6.1)
(etc/xdg/discoverrc is flint-apps'; §3.2)
etc/default/grub.d/40-flint-updates.cfg  GRUB_DEFAULT=saved
etc/grub.d/01_flint_tries, etc/grub.d/41_flint
etc/kernel/postinst.d/zz-flint-default
etc/dracut.conf.d/20-flint-undo.conf
usr/lib/dracut/modules.d/91flint-undo/{module-setup.sh,flint-undo.service}
usr/share/polkit-1/actions/org.flint.undo.policy
usr/share/applications/org.flint.undo.desktop
Depends: btrfs-progs, coreutils (>= 9.5), util-linux-extra, packagekit-tools,
 libnotify-bin, gpg, sbsigntool, distro-info-data, dracut, grub2-common,
 grub-efi-amd64-signed, shim-signed, grub-pc-bin, kdialog, polkitd
```

`flint-health` (clock-power-health) gains the notices reader (§10.2) and the
`NoDisplay` toggle for the Undo launcher. Add `flint-updates` to the package
list, and `flint-archive-keyring` too if decision 5 is taken.

### 11.4 Changes to the other designs

These are proposals only; this task writes no other file.

- **`backup.md` §8.6.** Use `install-bootloader --disk … --force` instead of the
  inline `grub-install --removable` lines. A backup stick then gets the same
  ESP layout (no `EFI/flint`, versions file) as a main stick.
- **`first-boot-handover.md` and the USB Creator design (line 392).** The
  "EFI stub" step after changing IDs becomes `install-bootloader --self --force`.
  The fstab it regenerates keeps the §5.4 options.
- **The USB Creator design** adds "Repair start-up files" (§9.4).
- **clock-power-health.** `flint-unplugd` already powers the PC off on a pull.
  Nothing more is needed: a pull is treated as a power loss throughout §12.

---

## 12. Failure walk-throughs: a pull at each stage of a kernel update

A pull means the stick is removed, and `flint-unplugd` powers off at once, or
the power or battery fails. Either way the PC stops with no further writes. The
update in this walk-through contains `linux-image-NEW`, a new `systemd`,
`grub-efi-amd64-signed` and `shim-signed`. "Next start" means the stick is put
back and the PC switched on.

| # | Stage | What is on the stick | Next start | What the user sees |
|---|---|---|---|---|
| S0 | Discover downloading | Partial files in `/var/cache/apt/archives/partial` | Normal | Nothing; Discover downloads again (apt resumes partial files) |
| S1 | Restarted, at the password prompt | `/system-update` and the action file exist | The offline update runs | "Installing updates" after the password |
| S2 | Preflight: action saved, checks running | `/var/lib/flint/updates/after` written; PackageKit action file maybe deleted | Preflight runs again and reads the saved action | Same as S1 |
| S3 | Kernel tidy (apt purges an old kernel) | dpkg run cut off: the old kernel half-removed; marker present. The running and newest kernels are untouched, and the `grub.cfg` default entry is still valid (the check refuses a menu with missing files) | `flint-update-repair` runs first (P-2): purges the half-removed kernel, then the offline update runs | "Finishing an update", then "Installing updates" |
| S4 | Snapshot being taken | Snapshot either exists or doesn't (one btrfs transaction); `.info` missing | Preflight takes a new snapshot; the daily tidy deletes the incomplete one | Same as S1 |
| S5 | `pk-offline-update` started: trigger and action deleted, dummy "did not complete" result written, nothing installed yet | `prepared-update` still present | Normal start (no trigger). Repair sees the dummy result: dpkg is clean, so it only re-arms the update and deletes the result (§6.3 steps 8–9) | Sign-in screen as usual. The updates are offered at the next Restart |
| S6 | dpkg unpacking `linux-image-NEW` | `/boot/vmlinuz-NEW` maybe present; `NEW` half-installed; `grub.cfg` unchanged (its default is still the old kernel) | The old kernel starts. Repair: `dpkg --configure -a`, reinstall `NEW` from the cache, kernel postinst → dracut (atomic) → update-grub (atomic) → install-bootloader | "Finishing an update", sign-in screen, U-1 |
| S7 | Another package's postinst runs `update-grub` while `NEW` is unpacked but not configured | — | `check-grub-cfg` refused that menu, so the old `grub.cfg` is still in place | As S6 |
| S8 | dracut building `initrd.img-NEW.flint-new` | Partial `.flint-new`; no `initrd.img-NEW`; old `grub.cfg` | As S6; the wrapper deletes the stale `.flint-new` first | As S6 |
| S9 | dracut trigger rebuilding the *current* kernel's initramfs (new systemd) | Old `initrd.img-OLD` intact; partial `.flint-new` | The old kernel starts with its old, complete initramfs. Repair reruns the trigger | As S6 |
| S10 | `mv` of an initramfs or `grub.cfg` | Either old or new (`rename(2)` on ext4) | Either is consistent with the menu | As S6 |
| S11 | `install-bootloader`: ESP `.new` files being written | Old `BOOTX64.EFI` and `grubx64.efi` intact; stray `.new` files | Repair: `install-bootloader --check` sees the old versions file and copies again | As S6 |
| S12 | ESP renames between `grubx64.efi` (new) and `BOOTX64.EFI` (old) | New GRUB behind the old shim | Boots (old shim verifies Debian-signed GRUB; **UP-14**). The check finishes the shim | As S6 |
| S13 | BIOS `grub-install` (2 s window) | Possibly old core with new modules | A UEFI start works and repairs the BIOS core. A BIOS-only PC may fail to start until then | On a BIOS-only PC: the stick doesn't start there until it has been started once on a UEFI PC (rare: GRUB updates a few times a year) |
| S14 | `update-finish`: `apt-get clean` or soft-reboot | Update complete | Normal | Sign-in screen; the next cold start uses `NEW` |
| S15 | First start of `NEW` fails on this PC (driver regression) | — | Starts 1 and 2 don't finish. Start 3 picks "previous version" automatically (10 s menu) | U-15. If programs misbehave as well, the user can use "Undo the last update" |
| S16 | Pull during Undo (any step) | Before `exch`: old `@` intact. After: restored `@` | Boots whichever `@` is in place. `flint-after-undo` finishes the bookkeeping | The Undo either happened (U-9) or not. Choosing Undo again works, because `.used` isn't written until the end |
| S17 | Pull during online app install (Discover) | As S6, for that app | Repair at the next start | U-1 |
| S18 | Pull during Flatpak update | OSTree objects written; the deployment switch is one rename | Old or new app (**UP-16**) | Nothing |
| S19 | Pull during repair itself | dpkg still incomplete; marker still present | Repair runs again (it can be run any number of times) | P-2 again |

The one path with no automatic fix is S13 on a BIOS-only PC. That stick needs
one start on any UEFI PC, or a start from a spare stick (reconciled: decisions N6). Every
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
| UP-1 | Happy path | T0 image → Discover Update → Install Updates and Restart, in each of `uefi-sb`, `uefi`, `bios` | Healthy; one password prompt; P-1 shown; sign-in screen after soft-reboot; `uname -r` = old, newest kernel present; after power-off and start, `uname -r` = new |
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
| UP-12 | Device paths | `ls -l /dev/disk/by-diskseq/`; `own-disk` with one and two sticks; `findmnt --fstab --evaluate -no SOURCE /boot/efi` with two identical sticks; `install-bootloader --self --force` with the ESP automount idle | Links exist with `-partN`; `own-disk` prints the running stick or fails (never the other stick); automount triggers and unmounts after 60 s |
| UP-13 | Soft-reboot and screens | After UP-1, check `journalctl -b` (boot ID kept or not), `systemctl --failed`, Wi-Fi, sound, sign-in; take screenshots of P-1 to P-9 | No failed units; no password prompt; all texts legible and no stray systemd text |
| UP-14 | ESP order and FAT | (a) cut at `bootloader-esp-shim` (new GRUB, old shim) under Secure Boot; (b) 200 cuts at random times inside step 5e; (c) Secure Boot off with `set debug=modules` in the stub | (a) boots; (b) every start finds `BOOTX64.EFI` (old or new) and boots; (c) record which modules are loaded from disk |
| UP-15 | SBAT | OVMF with an `SbatLevel` newer than the image's shim (set with `virt-fw-vars`); and one with an older level | Newer: "Security Policy Violation"; start the same stick with Secure Boot off, update, Secure Boot on → boots. Older: record `SbatLevel` before and after one Flint start (L6) |
| UP-16 | Flatpak cut | Update a Flatpak runtime in Discover; cut at a random point during the deploy | App starts afterwards; `flatpak repair --system --dry-run` is clean |
| UP-17 | Permissions and hooks | Remove `50-flint-updates.rules`; run UP-1 as the desktop user; `strace -f -e trace=execve` PackageKit during an online app install | Record whether any password is asked and for which action; `dpkg-running` marker created and removed by PackageKit transactions |
| UP-18 | Electron updaters | Signal and Element with `--rtc` +60 days and a newer version in their source | No update banner, no download outside apt |
| UP-19 | NVRAM | `sha256sum` of the OVMF vars file before and after UP-1 and UP-2 | Unchanged; no `fbx64.efi` anywhere |
| UP-20 | Kernel fallback | Test-only kernel hook makes `NEW`'s initramfs stop before `sysroot.mount`; start three times | Starts 1–2 fail, start 3 uses `flint-previous` after a 10 s menu; U-15; later starts stay on it; installing a newer kernel clears `saved_entry` |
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
| `/dev/disk/by-diskseq/*-partN` links; `findmnt --fstab --evaluate` with identical sticks | UP-12 |
| ESP automount with `grub-install` and `install-bootloader` | UP-12 |
| Which modules signed GRUB loads from `/boot/grub/x86_64-efi` | UP-14 (c) |
| An old shim with a new GRUB under Secure Boot | UP-14 (a) |
| Exact `/etc/kernel/postinst.d` contents and order on the built image (`dracut`, `zz-flint-default`, `zz-update-grub`) | `ls /etc/kernel/postinst.d` in UP-1 |
| Signal and Element show no update banner | UP-18 |
| The initramfs Undo unit runs after unlock and before `sysroot.mount` | UP-9 |
| `DPkg::Pre-Invoke`/`Post-Invoke` run for PackageKit transactions | UP-17 |
| The logout greeter offers the install buttons after `pkcon offline-trigger` | UP-8 |
| Plymouth shows `display-message` text with the changed sections | UP-13 |
| Flatpak is safe against a cut | UP-16 |
| shim raises an older `SbatLevel` (L6) | UP-15 |
| The §8.2 space constants | UP-7 |

### 14.4 Remaining risks

- **S13.** The BIOS core can be cut mid-write: a 2-second window, a few times a
  year, affecting BIOS-only PCs until one UEFI start.
- **FAT rename.** The ESP rename window (UP-14). The fallback is starting from a spare
  stick (reconciled: decisions N6).
- **Kernel fallback.** Two starts abandoned at the password prompt make Flint
  use the previous kernel until the next kernel update. This is harmless but
  surprising.
- **Flint's archive key** (decision 5) becomes a root of trust for every stick.
  Keep it offline.
- **Undo** returns apt and Flatpak apps and system settings to the snapshot
  date. U-9a says so before the swap.

---

## 15. Replacement text for SPEC.md

### 15.1 "Disk layout": replace the table and its bullets

```markdown
## Disk layout

GPT, in this order:

| # | Size | Type | Holds |
|---|---|---|---|
| 1 | 1 MiB | BIOS boot | GRUB's core for BIOS PCs |
| 2 | 512 MiB | EFI system (FAT32) | `EFI/BOOT/`: shim (`BOOTX64.EFI`), GRUB (`grubx64.efi`), MokManager, a three-line `grub.cfg` stub, `flint-bootloader.txt` |
| 3 | 2 GiB | ext4, `/boot` | Linux versions and their initramfs (at most four at once), the GRUB menu, theme and `grubenv` |
| 4 | rest | LUKS2 → btrfs | Subvolumes `@` (/), `@home`, `@snapshots` (`/.snapshots`) |

- `/boot`: `noatime,nofail`. `/boot/efi`: `umask=0077,noatime,flush,noauto,nofail,x-systemd.automount,x-systemd.idle-timeout=60`, so it is mounted only while something uses it.
- `/var/cache/apt/archives` is a nested subvolume, so update snapshots never keep downloaded packages.
- Update snapshots: `/.snapshots/updates/` (see Updates).
- Only `install-bootloader` writes partitions 1 and 2, and only on the disk the running root is on. `own-disk` finds that disk from the running root, checks the partition types, the LUKS UUID on the kernel command line and the `/boot` and ESP mounts, and writes through `/dev/disk/by-diskseq/<N>`.
- Image size: about 8.7 GB before first-boot growth (system plus 256 MiB, and the 2 GiB `/boot`).
```

### 15.2 "Booting": replace the UEFI and BIOS bullets and add two

```markdown
- **UEFI:** the firmware starts `EFI/BOOT/BOOTX64.EFI` (shim, Microsoft-signed) → Debian-signed GRUB → `grub.cfg` on `/boot`. Works with Secure Boot on or off. Flint never writes NVRAM and ships no `fbx64.efi`, so host PCs get no boot entries. After an update that brings a newer shim or GRUB, `install-bootloader` writes each file beside the old one and renames it into place, GRUB first and shim last, and never downgrades. Debian's own scripts never touch the ESP: there is no `EFI/flint/` and no `core.efi`.
- **BIOS:** GRUB's core in partition 1, refreshed by `install-bootloader` whenever `grub-pc-bin` changes (`grub-install --target=i386-pc`, only on the running stick). `grub-pc` is pinned out (priority −1).
- **Start-up menu** (shown for 3 s): Flint; "Flint with the previous version of Linux"; "Undo the last update (back to <date>)" while an undo copy exists; Debian's "Advanced options". After two starts that didn't finish, the third start chooses the previous version by itself (10 s menu) and stays on it until the next Linux update.
- **Safe boot-file writes:** `dracut` and `update-grub` are wrapped (`dpkg-divert`) to build beside the old file and rename it into place. A menu with an entry whose initramfs isn't finished is never installed.
```

### 15.3 "Updates": replace the whole section

```markdown
## Updates

Full design: `docs/design/updates-and-recovery.md`.

- **How.** Discover (PackageKit for apt, plus Flatpak). The user clicks Update and Discover downloads. The updates install at the next "Install Updates and Restart" (or "…and Shut Down"), on the "Installing updates — Please don't unplug Flint" screen. Set by `/etc/xdg/discoverrc`: `[Software] UseOfflineUpdates[$i]=true`. Nothing downloads or installs without a click (`UseUnattendedUpdates=false`). Flatpak updates and app installs still happen straight away.
- **After installing**, Flint returns to the sign-in screen with `systemctl soft-reboot`, so the disk password isn't asked twice. A new Linux version starts at the next cold start. Flint asks for a restart if that hasn't happened within 7 days.
- **Before installing** (`update-preflight`), Flint:
  - confirms that it is on its own stick;
  - waits if the battery is under 30 % without a charger, or if the stick is too full, and says how many GB to free;
  - removes old Linux versions, keeping the running one, the last that started properly and the newest;
  - takes the undo snapshot.
- **Interrupted updates** (stick pulled, power lost) are finished automatically at the next start, before the sign-in screen. `flint-update-repair` runs `dpkg --configure -a`, reinstalls half-installed packages from the download cache, redoes the boot files, and tries again online if needed. No terminal, no questions.
- **Undo the last update.** Before each update round, Flint keeps a read-only snapshot of `@` in `/.snapshots/updates/`: at most two, at most 30 days old, deleted first when space runs short. When there's too little space for one, Flint says so. "Undo the last update", in the start menu or the start-up menu, restores the snapshot in the initramfs with one atomic subvolume swap. Files (`@home`), accounts, passwords, Wi-Fi networks and Flint's own state are kept, and `/boot` is tidied afterwards.
- **Keys and old sticks.** The build fails if a repository key expires within 120 days. A daily check tells the user in plain words when an app's key has expired, a source has gone stale, or Debian support is ending. Flint's own signed package source carries renewed vendor keys (`flint-vendor-keys`).
- **Secure Boot revocations.** A stick refused with "Security Policy Violation" is fixed by one update started on another PC (or with Secure Boot off), or by starting from a spare stick.
```

### 15.4 Smaller edits

- **"Decisions at a glance", Updates row:**
  `| Updates | Discover; install at restart, back to the desktop without a second password; automatic repair after a pull; "Undo the last update" (2 snapshots, 30 days) |`
- **"Non-goals":** replace "Rollback/A-B system updates" with:
  "A/B system images and a rollback history. Flint keeps only 'Undo the last
  update' (see Updates)."
- **"Flint's own packages":** add:
  "`flint-updates`: update safety (preflight, repair, Undo, the atomic `dracut`
  and `update-grub` wrappers, `install-bootloader`, `own-disk`, daily checks)."
  With decision 5, also add: "`flint-archive-keyring`, `flint-vendor-keys`:
  Flint's package source key and renewed app-maker keys."
- **"Host disks: hands off":** add:
  "One known exception: starting Flint's shim on a PC whose Secure Boot
  revocation level (`SbatLevel`) is older than shim's raises it. This is inherent
  to shim. It can stop an outdated Linux on that PC from starting under Secure
  Boot."


---

## 16. Changes after W0.2 and the gap analysis (2026-12-11)

Sources: `tools/exp/boot-unlock/RESULTS.md` (W0.2) and
`docs/research/portable-os-gap-analysis.md`; decisions E9–E13 and D8–D9 in
`docs/decisions.md`.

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
- **Build check** (task W2.1, check in `tools/test/checks/3[5-9]-*`): the
  removable `EFI/BOOT/BOOTX64.EFI` must carry two signatures, one chaining to
  "Microsoft Corporation UEFI CA 2011" and one to "Microsoft UEFI CA 2023"
  (`sbverify --list`), and its `.sbat` section is recorded in
  `/etc/flint/build-info`.
- **VM proof** (new experiment W0.7, then UP-23 as a permanent test): the
  image starts under OVMF with (a) Microsoft 2011 + 2023 in db, (b) only 2011,
  (c) only 2023, (d) Secure Boot off, and is refused with a dbx/`SbatLevel`
  that revokes its shim. OVMF variable files are made with `virt-fw-vars`.
- **When Debian ships a 2023-only shim**, Flint takes it (security fixes and
  SBAT revocations come that way). `install-bootloader` then posts U-3 once:
  "Flint's start-up code was updated. Very old PCs that haven't had Windows or
  firmware updates may refuse it; see Help." Flint never writes the PC's db.
- **Firmware variables:** read-only efivarfs starts only after shim has run;
  shim's own `SbatLevel` write stays the one documented exception (H3).

### 16.2 Installed versus active

A soft restart after updates (decisions E2) runs the new user space on the old
kernel. So:
- The App Store's update history and `flint-health` say "A new start-up
  version is installed. It will be used the next time you start the PC"
  until `kernel-ok` (§4.2) names the newest kernel.
- The newest pre-update snapshot and the previous kernel are never deleted
  until the new kernel has had one good **full** start (`kernel-ok` equals the
  newest kernel). Retention (§8.1) skips them; under space pressure it asks for
  a full restart first (U-16, new: "Restart your PC to finish the update").
- Shim, GRUB and initramfs changes count the same way.

### 16.3 Start-up file check (decisions D8)

The initramfs is outside Secure Boot's signature (decisions A3), and a signed
unified kernel image is not achievable for a stick that must start on any PC
without enrolling keys (decisions D8). v1 therefore detects, rather than
prevents:
- `install-bootloader` and the `dracut`/`update-grub` wrappers record SHA-256
  sums of every file they write on the ESP and `/boot` in
  `/var/lib/flint/boot-files.sha256` (inside the encryption).
- `flint-boot-verify.service` (after the desktop starts, idle priority)
  compares them. A mismatch posts U-17: "Flint's start-up files changed
  outside Flint. If you didn't expect this, stop using this stick on unknown
  computers, start from your spare and use Back up Flint → Repair."
- Honest limit, said in Help: a skilled attacker who changes the initramfs can
  also fake this check, because the check runs after that initramfs. It
  catches damage and careless tampering. A trustworthy check runs from the
  spare (§16.4).
- Owner: `flint-boot` part 2 (task W3.1). Test UP-24.

### 16.4 Rescue from the spare (decisions N6, changed)

A spare made by Back up Flint has its own start-up chain, so it is the
independent rescue medium the gap analysis asks for. From the spare, Back up
Flint offers **"Check or repair another Flint stick"**:
1. **Check:** unlock the other stick (pairing key or password), compare its
   ESP and `/boot` against its own `boot-files.sha256`, and report. This check
   is trustworthy because it runs on the spare's chain.
2. **Repair start-up files:** mount the other stick's root read-write, and run
   its own `update-grub`, `dracut` and `install-bootloader --self --force`
   inside a chroot (its kernel and packages, not the spare's).
3. **Copy my files to this spare first** if the stick shows read errors.
Owner: task W4.4 (after W4.1). Tests BK-25 to BK-27 (broken ESP, missing
initramfs, damaged `grub.cfg`; and a scrub-error stick).

### 16.5 Which apps have stopped getting updates (decisions E10)

`flint-updates-daily` extends §9.2:
- For each apt source, besides the age of the downloaded lists, it reads the
  `Date:` field of the source's `InRelease`. A source whose newest `Date:` is
  over 120 days old while downloads work is treated as **abandoned by its
  maker** (U-12b: "<App> hasn't received updates from its maker for 4 months").
- The Proton local repository counts its last accepted release the same way.
- Flatpak apps on an end-of-life runtime (`flatpak list --columns=application,options`
  plus `flatpak remote-info` end-of-life fields) post the same notice.
- **Settings → About this System → "Software updates"** lists each source with
  "Last update check" and "Newest version from its maker", so the owner can see
  any app falling behind without a terminal.
Owner: task W3.2. Test UP-25.

### 16.6 New tests

| ID | Test | Pass |
|---|---|---|
| UP-23 | Secure Boot trust variants (§16.1): OVMF db with 2011+2023, 2011 only, 2023 only; Secure Boot off; a dbx/`SbatLevel` revoking the shim | Starts in the first four; refused in the last with the firmware's message; host variables unchanged apart from shim's `SbatLevel` |
| UP-24 | Start-up file check (§16.3): change one byte in an initramfs and in `grubx64.efi` on a test image | U-17 appears after the next start; nothing appears after a normal kernel update |
| UP-25 | Stale sources (§16.5): serve a vendor repo whose `InRelease` `Date:` is 150 days old; put a Flatpak on an EOL runtime | U-12b names the app; About → Software updates lists it |
| UP-26 | `boot-once` (§7.7): arm an id missing from `grub.cfg`; arm an id `05_flint` never emits; grep Flint packages for direct `grub-reboot` calls | Regenerates and boots the first; refuses the second without restarting; no direct calls |
| UP-27 | Dormant stick catch-up: start an image built 6 months earlier, with an expired vendor key and an older shim, under OVMF with a newer `SbatLevel` with Secure Boot off; update; then Secure Boot on | Catches up in one Update; starts under Secure Boot afterwards; the stale-key notice appears and clears |
| UP-28 | Undo after an app moved its data forward: update Brave Origin and Element to a newer major version, use them, then Undo | Undo restores the system only; each app either opens its newer data or says plainly that it must reset its settings; no files in Home change. Help's Undo page says this (task W3.2) |
