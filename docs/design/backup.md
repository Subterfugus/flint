# Design: Back up Flint (milestone 5)

> **Status (2026-12-12): built, and run in virtual PCs.** Package `flint-backup`
> (tasks W4.1 and W4.4) implements this document: `flint-backupd`, the app and
> rescue from the spare. Power cuts through a backup (check 47), a real backup
> (48) and starting from the spare, repairing with it and updating it again (49)
> passed. The code and security reviews then changed the switch (§8.7), the
> password rules (§8.10) and Repair; those checks passed again after that. The
> experiment W0.6 never ran; check 47 does its job. Real flash drives: W5.2.
> §8.10 lists where the code settles points this text left open.
> Scope: the "Back up Flint" app, its privileged helper, the on-stick
> bookkeeping, restore, reminders and tests. It answers audit findings
> `4-unbuilt-design.md` H4, M2 (spare part), L3, L4 and `security-sol.md` D3, D5,
> and uses `1-encryption-boot.md` L1 (per-stick identifiers).
> Read against `SPEC.md` and `build.sh` at `t3/m2-integration`.
>
> **Reconciled 2026-12-11.** Where this document and `docs/decisions.md`
> differ, `decisions.md` wins; the edits below are already applied in the text.
> This document **owns** Back up Flint, spares, pairing, restore and the
> **LUKS header copy** (§14.1, moved here from `clock-power-health.md` §5,
> which keeps the reasoning). It **uses**: `install-bootloader` and `own-disk`
> (`updates-and-recovery.md` §5, package `flint-boot`), `$FLINT_PBKDF_ARGS`
> and `keyslots.json` (`password-and-unlock.md` §6, §8.3), the handover's
> state file (`first-boot-handover.md` §4), scrub and notices
> (`clock-power-health.md` §4, `flint-health`). Changes made in
> reconciliation:
>
> 1. Handover done = `/var/lib/flint/handover/state` has `phase=done`.
> 2. Password changes are detected from `keyslots.json` `generation`; there
>    is no `password-serial`. The "compromised password, recreate spares"
>    action is not in v1 (decisions F9).
> 3. Phase P writes the spare's **own** `/var/lib/flint/keyslots.json`
>    (`device` = the spare's LUKS UUID; password slot 0 or 1, recovery 30,
>    pairing 31), replacing the copy that came over in `@` (decisions F9).
> 4. Start-up code on the spare is written with `install-bootloader --disk
>    <by-diskseq path> --force` (§8.6 edited; decisions F10).
> 5. Main-stick scrub and every notice (stale, failed, errors) go through
>    `flint-system`'s scrub and the single `flint-health` notifier;
>    `flint-backup-notify` is folded into it (decisions G5). Back up Flint
>    still writes `backup-status.json`, which `flint-health` reads.
> 6. Partition 4 is named "Flint" everywhere (also in `build.sh`).
> 7. The recovery key, if made, is enrolled on every spare in slot 30
>    (decisions C8, F2).
> 8. After the first backup to a stick the result screen suggests one test
>    start from it (decisions F8).
> 9. Test IDs `Tn` are now `BK-n`.

---

## 1. Decisions for the owner

Each has a recommendation. None blocks the design; the recommended answer is
what the rest of this document assumes.

1. **Keys.** Each backup stick gets its own random encryption key and opens with
   the same password as your main stick. *Recommended: yes* (this costs nothing
   and comes free with the chosen design).
2. **When to ask for the password.** Ask only the first time a stick is used and
   after you change your password; ordinary updates of a known backup stick need
   just one click. *Recommended: yes* (the alternative is to ask on every
   backup). **Changed 2026-12-12** (security review, finding 5): the password is
   also asked before a spare that was used on its own is replaced, and before a
   spare is forgotten.
3. **Reminders.** Remind after 14 days without a backup, then once a week until
   you back up. *Recommended: 14 days, then weekly.*
4. **Plugging in your backup stick.** Plugging in a known backup stick shows
   "Update your backup now?" with one button, and nothing starts on its own.
   **Changed 2026-12-13** (audit G7): the notice and the app first say that what
   you deleted here since then goes there too, and offer "Open its files".
   *Recommended: ask, don't start automatically.*
5. **How many backup sticks.** The app supports any number of backup sticks, and
   the guide suggests two used in turn, so there is always one older copy if you
   delete something by mistake and then back up. *Recommended: any number,
   suggest two.*
6. **Same computer identity.** The backup stick is the same "computer" as the
   main stick (same Wi-Fi identity and settings), so that switching to it after a
   loss changes nothing for you. *Recommended: keep the same identity.*
7. **Check every copy.** Every backup reads the whole copy back to check it,
   which adds 2–10 minutes but catches bad and fake sticks. *Recommended: check
   every time.*

---

## 2. The design in plain words

- You plug in a second stick and click **Back up**. The first time, Flint checks
  that the stick is genuine, asks you to confirm that it may be erased, gives it
  the Flint layout with your password and its own new identifiers, and copies
  your Flint onto it. Later backups copy only what changed.
- The copy is made from a frozen snapshot, so you can keep working. If anything
  interrupts the backup (the stick is pulled out, the battery dies, you click
  Cancel), the backup stick still starts exactly as it did after the last
  backup that finished.
- The backup stick starts on its own, on any PC, like the main stick. **Restoring
  means starting Flint from the backup stick.** To get a new spare after a loss,
  you start from the backup stick and back it up to a new stick.
- Flint only writes to a stick without asking when it is **this stick's own
  backup stick and nobody has used it since the last backup**. Every other case
  (a blank stick, a stick with photos, another Flint stick, a backup stick that
  was started on its own) needs your password and a clear "Erase this stick?" or
  "Replace its contents?" confirmation that names the stick and says what is on it. Disks
  inside the PC and the stick Flint is running from are never offered at all.
- Flint tells you when the last backup is getting old, when a backup failed, and
  when either stick shows signs of wear.

---

## 3. Options compared, and the choice

A typical stick holds about 10 GB of data (≈5 GB system, ≈5 GB home), about
7 GB on disk after zstd. A week of use changes about 0.5–2 GB. Times below are
estimates (they need test BK-15). "Write speed" is what the target stick sustains
after its cache fills. Flint's target is an ordinary USB flash drive (decision
O5): about 60 MB/s for a good USB 3 stick, 12–15 MB/s for a cheap one (with
pauses), 5 MB/s on a USB 2 port (W0.3's sourced figures). The times in the
table were worked out at 80, 25 and 10 MB/s; at the flash-drive figures each
is about 1.3×, 2× and 2× longer (a first backup of 7 GB: about 2, 9 and
23 minutes).

| | (a) btrfs send/receive, made safe | (b) block clone, then re-key and new IDs | (c) rsync into a fresh Flint layout | (d) home only, re-create system from image |
|---|---|---|---|---|
| Consistent copy of a running system | Yes: read-only snapshots | No: a mounted btrfs can't be block-copied consistently without freezing it for the whole copy | Yes if run from snapshots | Yes (from a snapshot) |
| First backup, 7 GB | 1.5 / 5 / 12 min | whole stick: 32 GB ≈ 7 / 21 / 53 min, **plus** a full re-encryption of the same size | 2–3 / 6–8 / 14–18 min (many small files) | 0.7 / 2.5 / 6 min |
| Weekly backup, 1 GB changed | 15 s / 40 s / 2 min | same as first (no incremental) | +2–5 min to compare ~300,000 files on both sides | 10 s / 30 s / 1.5 min |
| Flash wear per weekly run | ≈ changed extents | whole stick, twice | changed **files** rewritten whole | changed home files |
| Interrupted run | Previous copy untouched (new copy is staged, then switched in one step) | Old backup destroyed mid-copy unless two full copies are kept | Same staging is possible, but rsync over a live snapshot of the old copy is slower | Previous copy can be kept |
| Volume key | New per stick (fresh `luksFormat`) | **Shared** until re-encrypted (D5) | New per stick | New per stick |
| Restore after loss | Start from the spare | Start from the spare | Start from the spare | Needs another PC, the image, the USB Creator, the setup wizard, then a home restore; apps installed from the App Store, Wi-Fi and printers are lost |
| What can go wrong | Parent-snapshot bookkeeping; pinned space on the main stick; a read error on the main stick stops the whole send | Duplicate fsid until changed; time; wear | Missed attributes (file capabilities, ACLs, hard links, nocow), mtime-based change detection | Restore is beyond a non-technical user |
| Build/test effort | Medium | Medium–high (re-encrypt, `btrfstune`) | Medium | Low for backup, high for restore |

**Choice: (a), btrfs send/receive with a staged, one-step switch.** It is the
only option that is consistent, incremental at extent level (fastest, least
wear), gives each stick its own volume key, and keeps "restore = start from the
spare" (the audit's recommendation in H4). Its two real costs are handled
below: snapshot bookkeeping is driven by UUIDs that btrfs itself records (§7.3),
not by a fragile list, and the space the main stick keeps for the next
incremental is released automatically when space runs low (§10).

Why the others lost:

- **(b) Block clone** copies the whole stick every time, can't be consistent
  while Flint runs, shares the volume key, and overwrites the old backup in
  place. It fails three of the hard requirements.
- **(c) rsync** is a reasonable fallback engine and shares 90 % of the machinery
  (format, staging, switch, bootloader). It loses on time (a full tree walk on
  two USB sticks every run), on wear (whole-file rewrites of large databases
  such as Signal's or Brave's), and on fidelity (file capabilities, ACLs,
  `chattr` attributes need care). Keep it in reserve as a "rescue my files"
  path for a failing main stick (§17, later work).
- **(d) Home only** makes backup trivial and restore impossible for the target
  user. "The spare boots on its own" is the feature.

---

## 4. Terms and layout

- **Main stick**: the stick Flint is running from. Always the source. Flint
  never copies *to* the stick it is running from.
- **Backup stick** (spare): a stick made by Back up Flint. It has the normal
  Flint layout and boots on its own.
- **Pairing key**: 64 random bytes made by the main stick for one backup stick,
  stored only on the main stick, and enrolled in that backup stick's LUKS slot
  31. It lets later backups open the backup stick without a password.
- **Generation N**: the Nth backup from this main stick to this backup stick.

Partition layout on a backup stick: identical to `SPEC.md` "Disk layout", with
the sizes read from one shared file, `/usr/share/flint/layout.conf`, which
`build.sh` also uses (so a later change, such as `/boot` growing to 2 GiB per
H6, applies to both).

btrfs top level of a **backup stick** after generation N:

```
@                     writable system, booted          (a snapshot of .flint-backup/root-N)
@home                 writable home, booted            (a snapshot of .flint-backup/home-N)
@snapshots            empty; the stick's own snapshots if it ever becomes a main stick
.flint-backup/        0700
  root-N              read-only, received; parent for the next incremental
  home-N              read-only, received
```

The booted `@` and `@home` are **writable snapshots of** the received
subvolumes, never the received subvolumes themselves. Received subvolumes must
stay read-only and unchanged to serve as parents (`btrfs-receive(8)`: receive
fails if a "previously received subvolume has been changed after it was
received"; `btrfs-subvolume(8)` SUBVOLUME FLAGS). A new writable snapshot has
its `received_uuid` cleared (kernel commit "Btrfs: clear received_uuid field
for new writable snapshots"), so it can never be mistaken for a parent. Test
BK-14 is to confirm this on trixie's kernel (check 47 covers it, except for the
1,000 random cuts).

On the **main stick**, all backup bookkeeping lives in `@snapshots`, which is
never itself backed up, so keys and parents never travel to other sticks and
a rollback of `@` never touches them:

```
/.snapshots/flint-backup/                       0700 root
  pairs/<spare-luks-uuid>.key                   0400, the pairing key
  pairs/<spare-luks-uuid>.json                  pair record (§7.1)
  snap/<spare-luks-uuid>/root-N, home-N         read-only parents for the next run
  run.json                                      the run journal (§8)
```

---

## 5. Choosing the target: the rule

### 5.1 Which disks are ever offered

A disk is offered as a target only if **every** check passes. The helper
(root) does the checks itself from sysfs and the udev database; it never
accepts a device path from the app.

1. **Whole disk**, `DEVTYPE=disk`, not a partition, not `dm-*`, `loop*`, `zram*`,
   `sr*`.
2. **User-removable class** by the one shared classifier from audit H1 (also used
   by the udev hide rule, the polkit deny rule and `flint-unplugd`): parent bus
   `usb`, or an MMC card whose `type` is `SD`. Everything else (SATA, NVMe,
   virtio, SCSI, eMMC with `type == MMC`, Thunderbolt NVMe) is a host disk and is
   **never listed**, not even greyed out.
3. **Not the running stick.** The system disk is found at run time:
   `findmnt -no MAJ:MIN /` → `/sys/dev/block/<maj:min>/slaves/*` (the LUKS
   partition) → its parent whole disk. The disks holding `/boot` and `/boot/efi`
   are found the same way and must be that same disk (if they aren't, the helper
   refuses to run at all: something is wrong with this boot). A candidate whose
   `major:minor` **or** `diskseq` matches any of them is dropped. Never by label
   (audit L4: labels are the same on every Flint stick).
4. **Not in use**: no partition mounted (`/proc/self/mountinfo`), none used as
   swap, `holders/` empty for the disk and every partition (no dm, LUKS mapping
   or md), and an `O_EXCL` open of the whole disk succeeds (the kernel returns
   `EBUSY` while any part is mounted or claimed). A USB drive that is open in
   Files can be chosen ("It's open in Files: Flint closes it there first."):
   Flint unmounts it through udisks, which refuses while a program still uses a
   file on it ("A program still uses a file on that stick. …"). (Until
   2026-12-12 it was greyed out and you were told to click its eject button.
   Many sticks switch off when ejected and then are not in the list at all.)
   Nothing is erased by that: the erase confirmation comes after it. A stick
   whose locked part is open stays greyed out.
5. **Writable** (`/sys/block/X/ro` is 0) and **big enough**: at least
   what a first copy holds × 1.1 + 5 GiB, but never more than about the size of
   the main stick itself, as long as the copy fits (× 1.03 + partitions 1–3 +
   1.5 GiB): a second stick of the same kind always does. Smaller sticks
   are listed greyed out: "Too small. Your Flint needs at least 24 GB; this stick
   holds 16 GB."

   Rule 5's "writable" is only for writing. A write-protected stick (a lock
   switch, or a worn stick the kernel made read-only) is listed greyed out for
   backups, but **Check**, **Open its files** and **Copy its files** work on it:
   they ask `by_seq(..., write=False)` and open it read-only, and `Disk.check`
   lets a read-only stick through only when nothing will be written. Every
   repair is refused, and the app greys its buttons out with the reason
   (review finding 10). Rules 1–4 still apply to reading.

### 5.2 Holding on to the chosen disk

Device names like `/dev/sdb` are reused when sticks are swapped. The helper
refers to the chosen disk only by **`/dev/disk/by-diskseq/<N>`** (and
`<N>-partK` for partitions). `diskseq` is a per-boot counter the kernel gives
each newly attached disk and never reuses, so if the stick is unplugged and
anything else is plugged in, the old path simply stops existing. (Debian 13's
`60-persistent-storage.rules` creates these links; its comment describes this
race-free use, verified in the trixie udev rules. The kernel exposes the same
number through `BLKGETDISKSEQ`.)

At selection, the helper records an **identity**: `diskseq`, USB serial
(`ID_SERIAL`), `ID_PATH`, size in bytes, and the classification of §6. Every
destructive step is preceded by `assert_target`, which re-reads all of these from
the `by-diskseq` path, re-checks rules 2–5 above, and also opens the device and
compares `BLKGETDISKSEQ`. Any difference stops the run before the write.

`assert_target` runs immediately before: the capacity probe, `wipefs`/`sgdisk`,
each `mkfs`, `luksFormat`, `grub-install --target=i386-pc` (the one command that
writes boot code to a whole disk, audit H6), and before the run commits.

Partitioning and formatting run under `udevadm lock --device=<by-diskseq path>`
so udev does not probe half-written partitions (`udevadm(8)` "udevadm lock",
systemd 257).

### 5.3 Why this cannot pick wrongly

- **A host disk**: never enumerated (rule 2), and the polkit deny rule of H1
  separately blocks udisks from touching it.
- **The running stick**: excluded by `major:minor` and `diskseq` of the actual
  root, `/boot` and ESP devices (rule 3), and it is always mounted, so it fails
  rule 4 as well. Two independent checks.
- **A USB drive with your photos**: it can be chosen only through the erase
  confirmation, which names it and lists what is on it (§9.3); the default
  button is Cancel. While a program uses a file on it, it can't (rule 4).
- **A stick swapped after choosing**: the `by-diskseq` path vanishes; the
  identity check fails; nothing is written.
- **A confused or malicious app**: the app can only pass back an opaque target
  id and a confirmation token that the helper issued for that exact identity and
  classification (§12). It cannot name a device.

---

## 6. Classifying a chosen stick

After the user picks a stick, the helper classifies it, reading only: the GPT
and filesystem signatures (`lsblk -b -o NAME,SIZE,FSTYPE,LABEL,PARTTYPE`, the
udev database, no mounting), the LUKS2 header UUID of partition 4 if present
(`cryptsetup luksUUID`, readable without a key), and, when it can unlock it,
the stick's own `origin.json`.

| Class | How it's recognised | What happens |
|---|---|---|
| **A. My backup stick, unchanged** | A pair record and key exist for its LUKS UUID; the key opens slot 31; `@` and `@home` generations equal the ones recorded at the end of the last run (§7.4) | Update. No question asked (one click on **Back up**). |
| **B. My backup stick, used on its own since** | As A, but a generation is higher, or the record is missing | "Your backup stick has been used on its own" (§9.4). Choices: Cancel, Open its files, Replace it. Replacing asks for the password first. |
| **C. My unfinished backup stick** | Pair key opens it but no generation was ever committed | Format again without the erase question (nothing on it has value; you already agreed to erase it). The password is asked, because the new copy needs it. |
| **D. Any other stick** | Everything else: empty, other files, another Flint stick, the stick this one was copied from, a backup stick of another main stick | "Erase this stick?" with a description of what's on it (§9.3). |

For class D Flint sticks, the password typed at the start of the run is tried
(read-only, `cryptsetup open --readonly`, then a read-only mount of `@`) to read
its `origin.json`, so the dialog can say whose copy it is and how old (§11).
If the password doesn't open it, the dialog says "It has a Flint system on it
that your password does not open. It may belong to someone else."

---

## 7. State kept on each stick

### 7.1 Main stick: pair record

`/.snapshots/flint-backup/pairs/<spare-luks-uuid>.json`, root-only:

```json
{
  "spare": "6c1d…",               // the backup stick's LUKS UUID
  "name": "SanDisk Ultra 64 GB",  // shown in the app
  "serial": "4C5300…",            // USB serial, for display and a sanity check
  "created": "2026-12-10T15:02:11Z",
  "state": "formatting | ready",
  "last_ok": {"gen": 7, "at": "…", "bytes": 1203000000},
  "last_error": {"at": "…", "code": "target-removed"} ,
  "spare_root_gen": 18233,         // btrfs "Generation" of the spare's @ at end of run
  "spare_home_gen": 18231,         //   … and of @home
  "password_serial": 3,            // see §13
  "last_scrub": {"at": "…", "errors": 0}
}
```

The **parent** for the next incremental is never taken from this file. It is
found from btrfs itself (§7.3), so a lost or stale record only costs a full
copy, never a wrong one.

### 7.2 Backup stick: `origin.json`

Written into the new `@` before the switch, at
`/var/lib/flint/backup/origin.json`:

```json
{ "self": "<this backup stick's LUKS UUID>",
  "copy_of": "<main stick's LUKS UUID>",
  "gen": 7,
  "made": "2026-12-10T15:09:40Z" }
```

`made` is when the copy began (just before its snapshots), not when the run
ended: the copy has what was saved up to then.

A Flint system reads it at login. If `self` equals its own root LUKS UUID, it is
running from a backup stick, and it shows the notice in §9.6. When this stick
later makes a backup of its own, it renames the file to `origin.previous.json`,
and from then on it is a main stick (§11.2).

Each stick also appends one line per boot to `/var/lib/flint/boots.log`
(boot time, and on clean shutdown the stop time; last 50 lines kept), written
by a tiny oneshot unit. It only feeds the wording of §9.4 ("used on 13 Dec,
18:20–19:05").

### 7.3 Finding the parent

A source snapshot `snap/<U>/root-k` can be the parent only if the backup stick
has `.flint-backup/root-k` that is read-only with `Received UUID` equal to the
source snapshot's `UUID` (both from `btrfs subvolume show`), and the same holds
for `home-k`. The newest such `k` is the parent. If none qualifies, the run
does a full send into the same staged flow; this is automatic and only slower.
This matches how receive itself finds a parent: by `received_uuid` on the
receiving side (`btrfs-send(8)`: incremental mode uses "previously sent
snapshots that are available on both the sending and receiving side").

### 7.4 "Used since" detection

`btrfs subvolume show` prints a subvolume's `Generation`, which rises whenever
anything in that subvolume changes. At the very end of a run, after the last
write into the new `@`, the helper records the backup stick's `@` and `@home`
generations in the pair record. At the next run, if either is higher, the stick
was used on its own: class B. Starting Flint from a stick always writes to both
(logs, the boot log, Plasma's files in home). Test BK-6 checks that mounting the
top level read-write for a run, without touching `@`, does not raise `@`'s
generation, and that the value is stable when read twice.

---

## 8. The run, step by step

### 8.1 Setup

Variables, all derived by the helper (never passed in by the app):

```sh
SELF=$(cryptsetup luksUUID <root's backing partition>)    # this stick
SEQ=<diskseq of the chosen stick>
T=/dev/disk/by-diskseq/$SEQ                                # whole disk
P2=$T-part2  P3=$T-part3  P4=$T-part4
MAP=flint-backup-$SEQ                                      # hidden from Files by a udev rule (UDISKS_IGNORE=1 for DM_NAME=flint-backup-*)
TOP=/run/flint/backup/top  BOOTM=/run/flint/backup/boot  ESPM=/run/flint/backup/esp
FB=/.snapshots/flint-backup
PW=/proc/self/fd/3        # the password, exact bytes, no newline, handed to cryptsetup through a pipe
```

Preconditions (otherwise the run doesn't start, and the app says why):

- The first-boot handover is finished (`/var/lib/flint/handover/state` has `phase=done`).
- No other backup is running (`flock /run/flint/locks/backup`).
- `dpkg --audit` reports nothing (otherwise: "Finish installing your updates
  first", and `flint-repair` from H6 handles it).
- For classes B, C and D, and when the password changed (§13): the password
  is verified against this stick's own LUKS: `cryptsetup open --test-passphrase
  --key-file $PW <root partition>` (`cryptsetup-open(8)` `--test-passphrase`:
  "Do not activate the device, just verify passphrase").
- Sleep and idle are inhibited for the run (`systemd-inhibit --what=sleep:idle
  --mode=block`). A shutdown is not blocked: SIGTERM cancels the run cleanly
  (§8.8). The service first notes the run as failed, so the next sign-in says
  "Your last backup didn't finish" (B-1), then has 40 seconds to tidy up.
  Because the screen doesn't lock itself either, the progress page says to
  press Windows+L before walking away.
- The run takes second place on the stick: I/O class "idle", and what waits to
  be written to the spare may use 40 % of the room for that at most
  (`/sys/fs/btrfs/<id>/bdi/max_ratio`), so programs that save something don't
  queue behind it.

### 8.2 Phase F: format (classes C and D only)

```sh
U=$(uuidgen)                                   # the new stick's LUKS UUID, chosen first
head -c 64 /dev/urandom > $FB/pairs/$U.key; chmod 0400 $FB/pairs/$U.key
write $FB/pairs/$U.json {state:"formatting", …}; sync -f $FB    # so class C is recognisable

assert_target; flint-capacity-probe $T         # destructive, §8.9
assert_target
udevadm lock --device=$T -- sh -c '
  wipefs --all --force "$T"
  sgdisk --zap-all "$T"
  sgdisk --clear --align-end \
    --new=1:1MiB:+1MiB --typecode=1:EF02 --change-name=1:"BIOS boot" \
    --new=2:0:+512MiB  --typecode=2:EF00 --change-name=2:"EFI system" \
    --new=3:0:+1GiB    --typecode=3:8300 --change-name=3:"Flint boot" \
    --new=4:0:0        --typecode=4:8309 --change-name=4:"Flint" "$T"
  sgdisk --randomize-guids "$T"'               # sizes come from layout.conf
udevadm settle; test -b $P4
assert_target
udevadm lock --device=$T -- sh -c '
  wipefs --all "$P2" "$P3" "$P4"
  mkfs.vfat -F 32 -n FLINT-EFI -i "$(od -An -N4 -tx4 /dev/urandom | tr -d " ")" "$P2"
  mkfs.ext4 -q -F -L flint-boot "$P3"
  cryptsetup luksFormat --batch-mode --type luks2 --uuid "$U" --label flint-root \
    --sector-size 4096 --pbkdf pbkdf2 --pbkdf-force-iterations 1000 \
    --key-slot 31 --key-file "$FB/pairs/$U.key" "$P4"'
cryptsetup luksAddKey --key-file $FB/pairs/$U.key --key-slot 31 --new-key-slot 0 \
    --new-keyfile $PW $FLINT_PBKDF_ARGS $P4     # $PW = fd 3, the password pipe; pinned argon2id from the password design
cryptsetup open --test-passphrase --key-slot 0 --key-file $PW $P4
cryptsetup open --allow-discards --key-file $FB/pairs/$U.key --key-slot 31 $P4 $MAP
mkfs.btrfs -q -f -L flint /dev/mapper/$MAP
mount -o subvolid=5,noatime,compress=zstd:1,nodev,nosuid,noexec /dev/mapper/$MAP $TOP
btrfs subvolume create $TOP/@snapshots
mkdir -m 0700 $TOP/.flint-backup
set pair state "ready-empty"
```

Notes, checked against the Debian 13 man pages:

- `sgdisk --randomize-guids`: "Randomize the disk's GUID and all partitions'
  unique GUIDs" (`sgdisk(8)`), so the GPT identifiers are new.
- `mkfs.fat` makes the volume ID from the clock by default ("The default is a
  number which depends on the filesystem creation time", `mkfs.fat(8)`), so it
  is set to a random value explicitly. `mkfs.ext4` and `mkfs.btrfs` pick random
  UUIDs by default. `luksFormat` makes a **new random volume key** and uses the
  UUID given with `--uuid` (`cryptsetup-luksFormat(8)`). No header or key is
  ever copied from the main stick (D5).
- The pairing key is 512 random bits, so the cheap pbkdf2 setting is safe for
  slot 31, exactly like the factory slot's reasoning in `build.sh`. The password
  slot uses the pinned argon2id parameters from the password design (H3).
- `--key-file` and `--new-keyfile` are read as exact bytes: "reading will not
  stop at newline characters" (`cryptsetup-luksAddKey(8)`). The app sends the
  password without a trailing newline, the same bytes Plymouth hashes.
- The old contents of a reused stick remain as plaintext in any area not yet
  overwritten (M6). They were already plaintext on that stick, so nothing new is
  exposed; the guide says "use a new or empty stick if what was on it was
  private".

### 8.3 Phase S: snapshot (source) and stage `/boot`

For class A/B: open the existing stick with its pairing key, `assert_target`,
mount `$TOP`, delete leftovers of an earlier unfinished run (§8.8).

```sh
take /var/lib/dpkg/lock-frontend (fcntl, as apt does; wait up to 10 min:
                                  "Waiting for updates to finish…")
dpkg --audit must be empty
N=$(( highest gen ever used for $U + 1 ))
mkdir -p $FB/snap/$U
btrfs subvolume snapshot -r /     $FB/snap/$U/root-$N
btrfs subvolume snapshot -r /home $FB/snap/$U/home-$N
mount $P3 $BOOTM ; mount -o umask=0077 $P2 $ESPM
rsync -aHx --delete --link-dest=$BOOTM/ \
      --exclude=/lost+found --exclude=/efi/ --exclude=/grub/grubenv --exclude=/flint/ \
      /boot/ $BOOTM/.flint-staging-$N/
sync -f $BOOTM
release the dpkg lock
```

- Holding the dpkg lock means no package can be half-installed between the two
  snapshots and the `/boot` copy, so `@`, `@home` and the staged kernels and
  initramfs belong together (D5, H4 point 3). The lock is held for seconds:
  two snapshots plus copying changed kernel files.
- The two snapshots are taken a few milliseconds apart; together they are
  crash-consistent (like pulling the plug at that moment). Apps' own databases
  (SQLite) handle that.
- `--link-dest` makes unchanged `/boot` files hard links, so staging costs space
  only for new kernels. (Reconciled: there is no header copy on `/boot`; the copy lives in the
  spare's encrypted space, §14.1.)
- Nested subvolumes inside `@` (for example systemd's `/var/lib/machines`) are
  not part of a snapshot and are not sent (`btrfs-subvolume(8)`: "The empty
  subvolume will not be sent"). Any such subvolume that holds data Flint cares
  about must be listed in the spec; today there are none.
- The same goes for `@home`, where Flint doesn't decide what is made: a program
  (or the owner) can keep a folder in Home as a subvolume of its own. Such a
  folder is in the copy only as an empty folder. Just before the snapshots,
  `nested_subvolumes()` lists them (`btrfs subvolume list -o /home`; one inside
  another goes with the outer one); the run logs them and returns them as
  `left_out`, and the window then says "what was saved…, except the folders
  below" with the list, never "everything" (review finding 15). Copying them
  as well (one more send per subvolume, placed into `@home` at the switch) was
  left out: it would add subvolumes to the switch of §8.7, which must stay
  one menu, two subvolumes.

### 8.4 Phase R: send and receive

```sh
K=$(find_parent $U)                          # §7.3; empty means full
for sv in root home; do
  btrfs send --proto 2 --compressed-data ${K:+-p $FB/snap/$U/$sv-$K} $FB/snap/$U/$sv-$N \
    | btrfs receive $TOP/.flint-backup/
  check: btrfs subvolume show $TOP/.flint-backup/$sv-$N has Flags readonly
         and "Received UUID" == "UUID" of $FB/snap/$U/$sv-$N
done
btrfs filesystem sync $TOP
```

- `--compressed-data` sends zstd extents as they are, and the receiving kernel
  writes them without recompressing ("If the receiver supports the
  BTRFS_IOC_ENCODED_WRITE ioctl (added in Linux 6.0), it can also write it
  directly"; it implies `--proto 2`, `btrfs-send(8)` 6.14). Both sides run
  trixie's 6.12 kernel.
- Receive needs the top level mounted, not a subvolume (`btrfs-receive(8)`
  failure case 3). `$TOP` is mounted with `subvolid=5`.
- The helper pumps the pipe itself to count bytes for the progress bar. The
  total is estimated beforehand from a metadata-only stream:
  `btrfs send --no-data -p … | btrfs receive --dump` and summing the `len=` of
  its `update_extent` lines (needs test BK-16; if it doesn't work, the full size is
  `btrfs filesystem du -s` of the snapshot and the incremental bar just shows
  bytes copied, with no ETA).
- `receive` marks the subvolume read-only only after it finishes. A partly
  received subvolume is left writable with no Received UUID (BUGS section of
  `btrfs-receive(8)`), so a leftover is easy to recognise and delete.
- A read error on the main stick (a bad flash block under a file) aborts `send`
  (seen: "send ioctl failed with -5"). Then Flint reads every file of the
  snapshot, makes a writable copy of it without the files that can't be read, and
  sends that (audit G4, 2026-12-13). The result names them, and says of which ones
  the spare keeps an older version (in an earlier state of Home, §8.10). Over
  1,000 such files, or a folder that can't be listed, the run fails with the "main
  stick is failing" message (§9.5) and the backup stick keeps its previous copy.

### 8.5 Phase V: verify

```sh
btrfs scrub start -B -r -d $TOP              # reads every block back and checks checksums
  exit 0 required; exit 3 = "scrub found uncorrectable errors" (btrfs-scrub(8))
btrfs device stats --check $TOP              # every counter must be 0 (needs test BK-17 for --check)
```

Scrub reads the whole backup stick, not only the new data, so it also catches
fake-capacity sticks that wrap only at high addresses and old data that has
decayed. Reads don't wear flash. A read-only scrub on a read-write filesystem
"will cause some writes" of block group items (`btrfs-scrub(8)`); that is
harmless.

### 8.6 Phase P: prepare the new copy (nothing bootable changes yet)

```sh
btrfs subvolume snapshot $TOP/.flint-backup/root-$N $TOP/@.new
btrfs subvolume snapshot $TOP/.flint-backup/home-$N $TOP/@home.new
swap_ids $TOP/@.new/etc/fstab \
         $TOP/@.new/etc/default/grub.d/20-flint-root.cfg \
         [$TOP/@.new/etc/crypttab if it exists] \
         $BOOTM/.flint-staging-$N/grub/grub.cfg
mark that menu as copy N (flint.gen=N), and write grub.cfg.flint-switch next to
    it: the same, loading the kernels from /.flint-staging-$N/ (§8.7)
write $TOP/@.new/var/lib/flint/backup/origin.json
touch $TOP/@.new/var/lib/flint/backup/boot-pending
first run:  /usr/lib/flint/install-bootloader --disk $T --boot $BOOTM --esp $ESPM --force
later runs: /usr/lib/flint/install-bootloader --disk $T --boot $BOOTM --esp $ESPM --check
            (puts right only what is old or damaged; rewriting it every time would
             be one more moment for a cut to hit)
```

**`swap_ids`** maps each identifier of the main stick to the backup stick's:

| Identifier | Main stick, read live | Backup stick |
|---|---|---|
| LUKS UUID | `cryptsetup luksUUID` of the root partition | `$U` |
| btrfs fsid | `findmnt -no UUID /` | `blkid -s UUID -o value /dev/mapper/$MAP` |
| `/boot` ext4 UUID | `findmnt -no UUID /boot` | `blkid … $P3` |
| ESP serial | `findmnt -no UUID /boot/efi` (`ABCD-1234`) | `blkid … $P2` |
| Partition GUIDs 2–4 | `blkid -s PARTUUID` | `blkid -s PARTUUID` (in case fstab moves to `PARTUUID=`, audit L1) |

It replaces exact strings, then checks: none of the main stick's identifiers
remains in any of the files, and each file that held one now holds the new one.
Otherwise the run stops before the switch. It is a plain text edit, so no
chroot into the copy is ever needed. The values come from the running system,
never from the build, so this also works when the first-boot handover gave
each stick its own identifiers (L1).

`grub.cfg` is fixed the same way, not regenerated: `update-grub` would need a
chroot. The copy's own `update-grub` regenerates it properly the first time the
backup stick installs a kernel update, from the corrected `fstab` and
`20-flint-root.cfg`. GRUB's `rootflags=subvol=@` stays right because the names
are the same on both sticks.

The **initramfs is copied as is.** It is generic (`hostonly=no`,
`hostonly_cmdline=no`), finds the root from `rd.luks.uuid=` on the kernel
command line, and has no crypttab. Test BK-13 confirms that no initramfs contains
`etc/fstab`, `etc/crypttab` or any identifier of the main stick. If it does,
the design must add an initramfs rebuild for the backup stick (several minutes
per kernel); that is the main risk to check first.

**`/usr/lib/flint/install-bootloader`** is one shared helper used by `build.sh`,
the M3 BIOS-refresh hook and Back up Flint, so the code that writes boot code is
written and tested once:

**Reconciled (decisions D1, F10):** the helper is `flint-boot`'s, specified in
`updates-and-recovery.md` §5.1. Back up Flint calls it and writes no boot
code itself:

```sh
/usr/lib/flint/install-bootloader --disk /dev/disk/by-diskseq/<N> --force \
    --boot-dir $BOOTM --esp-dir $ESPM
```

It asserts the target, installs the BIOS core and the removable-path
shim/GRUB with `--no-nvram`, refuses `fbx64.efi`, keeps no `EFI/flint`, and
records the versions (`updates-and-recovery.md` §5.1). The text below
describes what it does.

`grub-install` writes the ESP's `EFI/BOOT/grub.cfg` stub with a
`search.fs_uuid` for the `/boot` it is given, so the stub points at the backup
stick's `/boot` without any text edit. `--no-nvram` means "don't update the
`boot-device`/`Boot*` NVRAM variables" (`grub-install(8)`), so the host's
firmware is never touched. It runs from the main system, using the GRUB
packages that match the snapshot just taken.

### 8.7 Phase C: switch (the commit)

**Rule (changed 2026-12-12, review finding 2):** at every moment a spare that
is started on its own, with the main stick gone for good, starts **one whole
backup**: kernel, initramfs, system and files of the previous copy, or all of
copy N. There is one durable pointer, the spare's start-up menu
(`$BOOTM/grub/grub.cfg`); nothing else says which copy is the spare's.

```sh
# prepared in phase P, next to the copy's files in $BOOTM/.flint-staging-$N:
#   grub/grub.cfg              the final menu: kernels in /boot, flint.gen=N on every kernel line
#   grub/grub.cfg.flint-switch the same, but loading every kernel and initramfs
#                              from /.flint-staging-$N/ (where they already are)
1. new empty grubenv; sync -f $BOOTM; fsfreeze -f/-u $BOOTM   # GRUB can see the folder
2. ln grub.cfg.flint-switch → $BOOTM/grub/grub.cfg (rename)   # ← COMMIT POINT
   sync -f; fsfreeze -f/-u $BOOTM
3. first run:  mv $TOP/@home.new $TOP/@home ; mv $TOP/@.new $TOP/@
   later runs: exch $TOP/@home.new $TOP/@home ; exch $TOP/@.new $TOP/@   (each synced)
4. link every staged file into $BOOTM (in one step each); sync; fsfreeze
5. ln the final menu → $BOOTM/grub/grub.cfg; sync; fsfreeze
6. rm what is in $BOOTM but not staged (the previous copy's kernels);
   mv staging → staging-done; sync; rm -rf
7. btrfs subvolume delete $TOP/@.new $TOP/@home.new                 # the previous copy
```

- **Why one pointer is enough.** Before step 2 nothing the spare starts from has
  changed: the old menu, the old kernels (staging only adds a folder) and the
  old `@`/`@home`. From step 2 on, GRUB loads copy N's kernel and initramfs
  (from its folder until step 5, from `/boot` itself after), and the kernel
  line says `flint.gen=N`. The initramfs of every Flint has the step
  `flint-spare-switch` (dracut module `91flint-spare`, package flint-backup):
  when the kernel line names a copy, it makes `@` and `@home` that copy, from
  `@.new`/`@home.new`, before anything is mounted, by subvolume IDs (`@`'s
  Parent UUID is `.flint-backup/root-N`'s UUID). So steps 3 to 7 can be cut
  anywhere: the spare still starts copy N as a whole, and its own first start
  (`flint-backup-finish-boot.service`: moves copy N's files into `/boot`,
  removes the previous copy's kernels, makes its own menu with `update-grub`,
  and only then removes the folder) finishes the job. The next run from the
  main stick finishes it the same way, from the real state.
- **GRUB reads ext4 without its journal.** After a plain `sync` the menu's
  rename may be in the journal only, and GRUB would still see the old menu, or
  a folder that isn't there yet. `fsfreeze` empties the journal into place, so
  GRUB sees exactly what Linux sees at each step that matters. (If power is
  lost between the rename and the freeze, GRUB starts the old copy as a whole,
  and that copy's first start puts its own menu back.)
- **No mixed states, and no extra space.** The folder and `@.new`/`@home.new`
  were needed before too; the switch adds two `fsfreeze` calls and one small
  file. Same-name files (an initramfs rebuilt for the same kernel) no longer
  matter: the switch menu loads copy N's own.
- `exch` (util-linux 2.41, package `util-linux-extra` in trixie, so it must be
  added to the image) "atomically exchanges oldpath and newpath" with
  `renameat2(RENAME_EXCHANGE)` (`exch(1)`). btrfs supports `RENAME_EXCHANGE`,
  and exchanging two subvolumes is explicitly allowed ("two subvolumes can be
  exchanged from any parents", from the 2021 stable fix "btrfs: prevent rename2
  from exchanging a subvol with a directory from different parents"). After the
  exchange, `@.new` holds the **previous** copy, which step 7 deletes. Test BK-14.
- Check 47 starts the spare **alone** after every cut, before any retry:
  GRUB's view of the menu and kernel (`debugfs -c`, without the journal), the
  real `flint-spare-switch`, then `@` and `@home`; kernel, initramfs, system
  and files must be one of the two backups. The retry is tested separately.

### 8.8 Phase X: clean up, record, eject

```sh
(the previous copy, its kernels and the folder are gone with §8.7 steps 6 and 7)
btrfs subvolume delete $TOP/.flint-backup/{root,home}-<k> for every k != N
update the password slot if needed (§13)
read Generation of $TOP/@ and $TOP/@home → pair record; last_ok; last_scrub
btrfs subvolume delete $FB/snap/$U/{root,home}-<k> for every k != N   # main stick
umount $ESPM $BOOTM $TOP ; cryptsetup close $MAP
udisksctl power-off -b $T                                              # safe to unplug, and it can't be booted by mistake next time
update /var/lib/flint/backup-status.json
```

Main-stick parents are deleted **only after** the backup stick has committed
generation N. If the run dies between the two, §7.3 still finds the right
parent next time (N on both sides), and older leftovers are deleted then.

### 8.9 The capacity probe

`capacity_probe()` in `flint_backup.py` (root; it destroys what is on the stick,
so it runs only on a stick that is being erased) finds **where the stick wraps
around**. It writes a marked block at every whole GB and at the very end, and a
16 MB area near the start in which no two 512-byte blocks are alike (each derived
from a random seed for this run). It then reads one block every 16 MB over the
whole stick with `O_DIRECT`. A fake stick that wraps writes beyond its real size
onto lower addresses must return one of the area's blocks somewhere, and that
block's number gives the real size; a stick that loses such writes instead
returns something that matches nothing. Either way the result is "This stick
isn't as big as it says", with its real size. It takes seconds to a minute. Debian's `f3probe` (package `f3` 9.0 in trixie) does the same with
more rigour, including resetting the USB device to defeat its cache; it can
replace this if test BK-12 shows the simple probe misses a case.

### 8.10 Points the code settles

- **The commit point is the spare's menu** (§8.7): when it names copy N
  (`flint.gen=N`) and anything of N is not yet in place, an interrupted run is
  completed; otherwise the new parts are thrown away. Which of `@home` and `@`
  were already exchanged is read from their subvolume IDs, not from a note.
  (The `.flint-backup/commit` note of earlier builds is read once and removed.)
- **Start-up code** is written in full only for a spare's first copy; later
  runs check it and repair what is old or damaged (`install-bootloader
  --check`, §8.6). On its first start each new copy makes its own start-up menu
  (`flint-backup-finish-boot.service`); until then the copied menu, with the
  spare's IDs put in, starts it.
- **When the password is asked:** for a first copy, an unfinished first copy,
  after a password change, and before a spare that was used on its own (class B) is
  replaced. (Until 2026-12-12 class B asked only a question, which any program in
  the session could have answered; security review, finding 5.) Forgetting a spare
  and repairing another stick ask for it in the system's own window (§12).
- **Not copied:** "Undo the last update" and its undo copies, updates waiting
  or under way, and every record that belongs to one stick or one start (the
  start log, the start-up file list, health and scrub results, the password
  change journal, the random seed, the backup status).
- **A spare that is too full or damaged** gets the offer "erase and start
  again". From the moment it is erased its record says "erasing", so nothing
  (notices included) counts it as a backup until the new copy is ready (audit G1).
- **Earlier states of Home** (audit G7, 2026-12-13). The spare keeps Home as it
  was at up to 3 backups before the newest one (`.flint-backup/home-N`, their days
  in `.flint-backup/made.json`), so a deleted file isn't gone with the next
  update. Only finished backups count. Before switching, Flint records the
  dates through the current backup. After switching it adds the new date.
  A fully received copy from an interrupted run can still be used to send
  just the changes. It takes no place in the history. If less than 1/7 is
  free after a backup, Flint drops the oldest of the three. When the next
  backup needs room, §10 describes what can go. "Open its files…" mounts
  the earlier states next to the newest
  copy, each in a folder named after its day. On a spare that is itself in use,
  the daily run lets go of them below 3 GiB free.
- **Which disks are offered:** USB sticks and SD cards in a card slot only;
  never FireWire disks and never the PC's own disks.
- **A spare that takes over.** When Flint runs from a spare and makes a spare
  of its own, it becomes a main stick and drops what it kept for its old one.
- **Rescue (W4.4).** Wiped start-up partitions on the other stick are made
  anew. Repairing a damaged lock (LUKS header) keeps the damaged one on the
  stick, so the repair can be undone. "Copy my files to this spare" skips
  unreadable files and lists them.
- **Switching the spare off** after a backup happens only if it is still the
  same disk and sits on a different USB device than Flint's own stick (so a
  two-slot card reader is safe). `flint-unplugd` acts only when the disk under
  `/` disappears, so pulling a spare never shuts Flint down.

---

## 9. What the user sees

All texts are drafts in plain words; the app's translation files hold them.

### 9.1 Main window

> **Back up Flint**
> Last backup: **3 days ago** (Tuesday 7 December, 18:04) on "SanDisk Ultra 64 GB".
>
> Plug in a USB stick to back up to.
>
> - **SanDisk Ultra 64 GB**: your backup stick. Last backup 3 days ago.
> - **Kingston 32 GB**: has files on it ("PHOTOS").
> - **Lexar 128 GB**: can become your spare. It's open in Files: Flint closes it
>   there first.
> - ~~Generic 16 GB~~: too small. Your Flint needs at least 24 GB.
>
> [ **Back up** ]

Other headers: "You haven't made a backup yet. If this stick is lost or stops
working, everything on it is gone." / "Your last backup didn't finish (Thursday).
Your previous backup from Tuesday is still fine. Plug in the stick and try
again."

### 9.2 Password (first time with a stick, after a password change, or before replacing a used spare)

> **Type your Flint password**
> Your backup stick will open with this same password.
> [ password ] [ Continue ]

Wrong password: "That's not your Flint password. Try again."

### 9.3 Erase confirmation (class D)

> **Erase this stick?**
>
> Everything on **Kingston DataTraveler, 32 GB** will be erased and replaced by a
> copy of your Flint.
>
> It now contains: **"PHOTOS"** (exFAT, 32 GB).
>
> ☐ I understand that everything on this stick will be erased.
>
> [ **Cancel** ] [ Erase and back up ]

The second button stays disabled until the box is ticked; Cancel is the
default and Escape/Enter choose it. The "It now contains" line changes with
what is on the stick:

- Empty or unreadable: "It doesn't seem to contain any files."
- Another Flint, not openable: "It has a Flint system on it that your password
  does not open. It may belong to someone else. If it does, stop here."
- Another copy of your Flint, older: "It has an older copy of your Flint, made
  on Monday 6 December."
- **The stick this one was copied from** (running from a backup stick):
  "This is the stick this backup was copied from on Friday 10 December. Anything
  done on it since then will be lost."
- A copy newer than the one running (§11.3): shown in red: "**It has a newer copy
  of your Flint (Friday 10 December) than the one you are using now (Monday
  6 December).** To keep your newest files, restart your PC from that stick
  instead."

### 9.4 Backup stick used on its own (class B)

> **Your backup stick has been used on its own**
>
> Flint was started from "SanDisk Ultra 64 GB" on Monday 13 December
> (18:20–19:05). Anything done on it since your last backup (Friday 10 December)
> is only on that stick.
>
> If you back up now, it will be replaced by what's on this stick.
>
> ☐ I don't need anything done on the backup stick since 10 December.
>
> [ **Cancel** ] [ Open its files ] [ Replace it ]

"Open its files" mounts that stick's home read-only and opens it in Files, so
you can copy anything you need across first. This is also what you see after
starting the backup stick once to test it; then you simply choose
"Replace it". The password page (§9.2) comes before this one.

### 9.5 Progress and results

| Stage | Text |
|---|---|
| Probe | "Checking the stick… Making sure it's genuine and really has the space it says." |
| Format | "Preparing the stick…" |
| Waiting | "Waiting for an installation to finish…", or while Flint installs the makers' apps: "Waiting until your apps are installed… On a slow stick that can take a while." No time limit; Cancel works. |
| Making room | "Waiting until deleted copies have made room… That can take some minutes." (btrfs frees deleted copies in the background; "too full" is only said after that.) |
| Copy | "Copying your Flint… 2.1 GB of about 8.4 GB. About 4 minutes left. You can keep working." |
| Verify | "Checking the copy…" |
| Boot | "Making the backup stick start on its own…" |
| Commit | "Finishing…" (Cancel is disabled for these 1–2 seconds) |

Shown throughout: "Keep both sticks plugged in. If something interrupts the
backup, your previous backup stays as it was.", "You can keep working (programs
may open more slowly), and close this window: you'll get a notice when it's done.
Don't shut down or restart until then.", "Flint won't go to sleep or lock the
screen on its own until then. Press Windows+L before you walk away.", and a
**Cancel** button.

| Result | Text |
|---|---|
| Done | "**Backup finished.** Your spare stick now has everything that was saved up to 15:42 today, when this backup began. What you saved after that goes on the next backup. It's safe to unplug it. Keep it somewhere safe, away from this stick." The time is when the copy **began** (taken just before the snapshots; "23:50 yesterday" for a run past midnight), never when it ended: work saved while it copies isn't on the spare. The same time is recorded as `last_ok.at`, `origin.json` `made` and `last_success` (review finding 14). |
| Stick pulled / cancelled / power lost | "This backup didn't finish. Your previous backup from Tuesday is still on the stick and still works. Plug it in and try again." (first ever backup: "The stick doesn't have a working backup yet. Plug it in and try again.") |
| Fake stick | "This stick isn't as big as it says (it really holds about 8 GB). It would lose your files. Please use a different stick." |
| Errors on the backup stick | "The backup stick made errors while we checked the copy. It may be worn out or faulty. Please use a different stick." |
| Some files on the main stick can't be read | The backup finishes without them, and the result names them: those that are nowhere any more, and those the spare has an older version of (§8.4) |
| Too many files can't be read, or whole folders | "Parts of the Flint stick you are using can't be read any more: it is failing. Copy your most important files to another drive now. If you have a spare stick with an older backup, start your PC from that one, plug this stick in there, and choose "Check or repair another Flint stick"." |
| Backup stick too full | "Your backup stick is too full to make a new backup while keeping the old one. Use a bigger stick." |
| Busy | "Flint is still preparing its start-up files. Try again in a few minutes." |

**Copy its files** (from the rescue page) counts and copies only what isn't in
this Home yet, unchanged, at the same place: started from a spare, nearly
everything on the main stick is. The result says how many files were here
already. If even the rest doesn't fit, the page says how much it is and offers
**Open its files**, to take the most important ones to another drive.

### 9.6 Notifications (from the user's session)

The notices are shown by `flint-health`, and their exact texts are in
`clock-power-health.md` §4.3 (H-6, H-7, B-1 to B-6). Back up Flint only writes
the state behind them: `backup-status.json` (last success, last failure, each
spare's name, whether it is untried, has the old password or had errors) and,
on a spare, `origin.json`. Which notice covers which case:

| Case | Notice |
|---|---|
| No backup yet after 3 days of use | H-6 |
| Last backup 14 or more days ago | H-7 |
| Last run failed | B-1 |
| A spare was never started from | B-2 |
| Running from a spare | B-3 |
| Password changed since a spare's last backup | B-4 |
| A known spare is plugged in, its backup over 12 hours old | B-5 |
| A spare gave wrong data back when checked | B-6 |
| Main stick health (§14) | H-1, H-2 |

The sketches below show the intent; where they differ from §4.3, §4.3 is right.

- 14 days without a backup (then weekly): "Your last backup was 15 days ago.
  Plug in your backup stick to update it." [Back up now]
- A known backup stick is plugged in: "Your backup stick is plugged in. Update
  your backup now?" [Back up] (decision 4)
- Last run failed: "Your last backup didn't finish." [Open Back up Flint]
- Password changed and a backup stick still has the old one: "Your backup stick
  still opens with your old password. Plug it in and back up to update it."
- Main stick health (§14): "Your Flint stick is showing signs of wear. Back it up
  now and replace it soon."
- A backup stick had errors at the last check: "Your backup stick 'SanDisk Ultra'
  had errors. Replace it."
- Running from a backup stick, once per login: "You're using your backup stick
  (a copy from Friday 10 December). If your main stick is lost, keep using this
  one and make a new backup when you can."

---

## 10. Retention and space

- **Backup stick**: holds exactly one copy. During a run it also holds the new
  one, sharing all unchanged data, so the peak is used + changed data. After the
  switch, the previous copy is deleted (§8.8).
- **Main stick**: holds one pair of read-only parents per backup stick. They
  keep data you deleted since the last backup to that stick. This is the
  space cost of incremental backups.
- **Automatic release**: before each run, and daily from the notifier service,
  if the main stick has less than 3 GiB free (until 2026-12-13 also: less than
  10 %, which on a big stick made nearly every backup a full one; audit G2), the
  helper deletes backup parents, never those of the spare it is about to update, starting with the backup stick that was updated longest ago, until it
  is above the threshold. The only cost is that the next backup to that stick is
  a full copy; on a spare without room for a second full copy that means erasing
  it first. Therefore parents are **not** dropped just because a spare wasn't
  seen for a while (a rule of 90 days did that until 2026-12-12), and the helper
  waits until the freed space counts before it goes on to the next spare.
- **A stick that becomes a main stick** deletes its own `.flint-backup/`
  received parents the first time it makes a backup of its own (they only
  served incrementals from the old main stick).
- **Pre-update snapshots** (M7) and `@snapshots` are never backed up.
- **Space on the spare.** When an estimate is available, Flint looks for
  that much space plus 1 GiB before copying. It waits for pending deletions,
  removes unused leftovers of interrupted runs, then drops earlier states of
  Home, oldest first. The live backup and both parents of the new copy stay.
  If the spare fills up during a transfer, Flint discards the partial copy
  and retries that transfer after freeing one item at a time. Once per
  transfer, reclaiming at least 256 MiB from pending deletions also earns a
  retry. When nothing more can go, Flint reports that the spare is too full.

---

## 11. Which stick is newer, and restoring

### 11.1 Direction is never a choice

The running stick is always the source. "Back up" copies **from the stick
you started from** to the other one. The app header always says which stick
you are on: "This stick: your main Flint" or "This stick: your backup copy
from Friday 10 December".

### 11.2 Restore after a loss

1. Start the PC from the backup stick. Type the password you had at the last
   backup (normally your current one, see §13).
2. Use it as your Flint. The login notice explains this.
3. When you have a new stick: open Back up Flint, plug it in, back up. The new
   stick is class D (erase confirmation). Your backup stick is now your main
   stick: its `origin.json` is retired and its old parents are deleted.

### 11.3 Both sticks were used

Only the cases that need no judgement run without asking (class A). Otherwise
the helper shows the facts it can read: when each copy was made (`origin.json`)
and when the other stick was last started (`boots.log`). Two rules decide the
wording, never the safety:

- Running from a backup stick, target is its main stick (`copy_of` matches):
  the "stick this backup was copied from" text.
- Both are copies of the same main stick and the target's copy is newer:
  the red "newer copy" text.

The way to keep files from both is "Open its files", then copy what you need,
then back up. Flint does not merge two copies.

### 11.4 Both plugged in at boot

The PC's firmware boots whichever stick it likes. Each stick's GRUB finds its
own `/boot` by its unique UUID, and each initramfs unlocks only its own
`rd.luks.uuid`, so the boot is never a mix of the two (this is why new
identifiers matter; audit L1). To keep this from happening, a backup powers off
the backup stick when it finishes (§8.8), and the login notice shows when you
started from a backup stick.

---

## 12. Privileged and unprivileged parts

| Part | Runs as | Does |
|---|---|---|
| `flint-backup` app (`/usr/bin/flint-backup`) | the user | Shows sticks, dialogs, progress. Holds no device paths. |
| `flint-backupd` (Python 3 + GLib/Gio D-Bus, system bus name `org.flint.Backup1`, D-Bus activated, exits after 5 idle minutes; engine in `flint_backup.py`, rescue in `flint_rescue.py`) | root | Everything that touches disks. One job at a time. |
| `flint-health` (package `flint-system`) | the user | Reads `/var/lib/flint/backup-status.json` (0644, holds no secrets) and shows the notices (§9.6). There is no separate notifier. |
| `flint-backup-finish-boot.service` | root, oneshot | First start of a new copy on a spare: makes the spare's own start-up menu (§8.7). |
| `flint-backup-boot.service` (and `flint-backup-boot stop` at shutdown) | root, oneshot | Appends each start to `boots.log` (§7.4). |
| `flint-boot-ok.service.d/50-flint-backup.conf` | root | On a spare, notes its first good start in `spare-proven` (F8). |
| `flint-backup-daily.timer` (90 s after start, then daily) | root | Notices a backup cut off by a power cut, frees the space kept for the next backup when the stick gets full, refreshes `backup-status.json`. |
| `logind.conf.d/50-flint-backup.conf` | – | `InhibitDelayMaxSec=20`: before the PC sleeps, a running backup gets up to 20 s to pause and flush a slow stick. If it can't, the backup fails on waking and is tried again. |

As built, the window asks `GetState()` about once a second instead of listening
for signals, and the methods are `Inspect`, `Start`, `CheckStick`, `RepairStick`,
`RepairLock`, `RepairLockOlder`, `CopyFiles`, `OpenFiles`, `CloseFiles`, `Cancel`, `Dismiss` and
`Forget` (the comment at the top of `flint-backupd` is the reference). The
password travels as a byte array in the D-Bus call (`ay`), not as a file
descriptor; the helper hands it to `cryptsetup` through a pipe. The sketch
below gives the intent.

D-Bus methods (all arguments are structured; no shell is ever used):

- `ListSticks() → a(ssttsa{sv})`: opaque id (`diskseq:<N>:<serial>`), display
  name, size, class, reason if greyed out, last backup.
- `Inspect(id, password_fd or -1) → (class, facts, confirm_token)`. The token is
  an HMAC (a secret held in the helper's memory) over the identity of §5.2 and the
  class. It is valid for 10 minutes.
- `Start(id, confirm_token, password_fd or -1) → run_id`. The helper re-derives
  the identity, re-classifies, and refuses unless the token matches the same
  identity and class. The token alone proves no question: any program can call
  `Inspect`. So where something could be lost, `Inspect` gives it only together with
  the right password: for a stick that would be erased, and for a spare that was used
  on its own (plan `replace`).
- `Cancel()`, `OpenOtherStick(id, password_fd) → path` (read-only mount of that
  stick's `@home` under `/run/flint/other-stick/`), `Forget(spare_uuid)`.
- Signals `Progress(stage, done, total, eta)`, `Finished(code)`.

Polkit: `org.flint.backup.run`, `allow_active=yes`,
`allow_inactive=no`, `allow_any=no`, except for two things that ask for the person's
password in polkit's own window: repairing another stick (`RepairStick`, `RepairLock`,
`RepairLockOlder`: `org.flint.backup.repair`) and `Forget`, which deletes this stick's
key for a spare (`org.flint.backup.forget`). Destructive work is additionally gated by
the helper verifying the **disk password** against the running stick's own LUKS
(§8.1), which is a stronger check than a polkit prompt and needs only one
prompt. Updating an existing, unchanged backup stick (class A) needs no
password: it can only write to a stick that this stick itself made and that
nobody has used since.

**What that doesn't protect.** A harmful program in the session can start such an
update while the spare is plugged in. If it has damaged the person's files before, the
damaged ones replace the good copy, and the copy before that is deleted at the end of
the run. Flint accepts this, because a password for every backup would mean fewer
backups. What helps: unplug the spare when the backup is done. (Security review,
finding 5.)

The password never appears in argv, environment, logs or files. The helper
reads it from the fd into a `bytearray`, passes it to `cryptsetup` as
`/proc/self/fd/3`, and overwrites it afterwards.

---

## 13. Passwords and keys

- **Independent volume keys** (decision 1): each backup stick is
  `luksFormat`ted fresh. No header, keyslot or volume key is copied (D5).
- **Same password**, set at the first backup and **brought up to date** on every
  later backup after a password change:

  ```sh
  cryptsetup luksAddKey --key-file $KEY --key-slot 31 --new-key-slot <0 or 1 if free, else any free slot> \
      --new-keyfile $PW $FLINT_PBKDF_ARGS $P4
  cryptsetup open --test-passphrase --key-slot <new> --key-file $PW $P4
  # only after the switch to the new copy (§8.7), in phase X:
  cryptsetup luksKillSlot --batch-mode --key-file $KEY $P4 <every other slot except 31 and the recovery slot>
  ```

  The rule a run enforces at its end: slot 31 = pairing key, exactly one password
  slot that matches the current password, and the recovery slot if there is one.
  **No slot that holds a key is ever killed before the switch** (review finding
  7, 2026-12-12): a new key always goes into a free slot, so a run cut off or
  cancelled before the switch leaves every key the spare had working, a
  recovery key made on the spare itself (which the Password app puts in the
  lowest free slot, often 1) included. An interruption leaves extra slots, and
  the next run removes them.
  `luksKillSlot` takes the remaining key through `--key-file`
  (`cryptsetup-luksKillSlot(8)`).
- **Knowing when the password changed**: the password design keeps a counter
  `generation` counter in `keyslots.json` (reconciled; there is no
  `password-serial`), which rises on every change. The pair record stores
  the value at the last update. If they differ, the run asks for the
  password (decision 2) and updates the slot.
- **Until the next backup, the backup stick opens with the old password.** The
  password-change page says so, and §9.6 reminds the user.
- **"Someone may know my password"** is **not in v1** (decisions F9). The idea: the
  password design's compromised-password action marks every pair `recreate`, and
  the next backup to each stick erases and re-formats it (new volume key, new
  pairing key). An old copy of its header then opens nothing useful. Today, change
  the password, then erase each spare and make it anew.
- **Pairing keys never leave the main stick** (they live in `@snapshots`, §4).

### What this design needs from the other two designs

From **first-boot handover** (`first-boot-handover.md`):

1. `/var/lib/flint/handover/state` with `phase=done` (reconciled); backup refuses
   before it.
2. Each stick's own identifiers randomised during handover (audit L1), or at
   least nothing that assumes they are fixed: backup reads them live.
   *(Reconciled: the handover changes the GPT GUIDs and mounts `/boot` and the
   ESP by PARTUUID, decisions B10; `swap_ids` must therefore also rewrite
   `PARTUUID=` entries in `fstab`.)*
3. No initramfs, `fstab` or `crypttab` that names the stick's identifiers
   anywhere except `fstab`, `/etc/default/grub.d/20-flint-root.cfg` and the
   generated `grub.cfg`. If the handover adds a file, it must be added to
   `swap_ids`.
4. The image ships `util-linux-extra` (for `exch`) and `grub-pc-bin` (already
   needed by `build.sh`).

From **password and unlock** (`password-and-unlock.md`):

1. One shared definition of the pinned PBKDF arguments for password slots
   (`$FLINT_PBKDF_ARGS`) used by handover, Change password and backup.
2. `keyslots.json` `generation`, raised on every change (reconciled).
3. Keyslot conventions: password slots in 0–1, the pairing key in **31**, the
   recovery key (if any) in a fixed slot such as **30**, so each design knows
   which slots it owns.
4. The recovery key, if adopted: either keep its secret root-only on the main
   stick so backups enrol the **same** recovery key on each backup stick
   (recommended: the printed key then works on every stick), or state that backup
   sticks are password-only.
5. ~~A "compromised password" flag~~ (not in v1, decisions F9).
6. The boot keyboard layout lives in the copied `@` and initramfs, so a backup
   stick types the password the same way as the main stick. Nothing extra is
   needed if the password design keeps it there.

From **M3 (Behaves)**: the shared disk classifier (H1), the polkit deny rule,
`flint-repair`, the scrub/device-stats health status (§14), and
`install-bootloader` (H6, BIOS refresh). If M3 doesn't build the health check
or `install-bootloader`, M5 builds them, as specified here.

---

## 14. Health and staleness

- **Main stick**: a monthly `btrfs scrub start -B -r /` at idle I/O priority and a
  daily `btrfs device stats --check /` (H2) write `/var/lib/flint/health.json`.
  Any error raises the "showing signs of wear" notification and puts a red line
  in the Back up Flint window: "Your Flint stick has errors. Back up now."
- **Backup sticks**: every run's scrub and device stats are stored in the pair
  record. Any error raises "Replace it".
- **Stale**: `backup-status.json` holds the last success per stick; the notifier
  applies decision 3.
- **Failed**: the last error per stick, cleared by the next success.
- **Slow**: if a stick sustains less than 5 MB/s, the result screen adds
  "This stick is slow (4 MB/s). A USB 3 stick would make backups much quicker."

**Reconciled (decisions G5):** the main stick's monthly scrub and daily device
stats are `flint-system`'s (`clock-power-health.md` §4); every notice above is
shown by `flint-health`, which reads `backup-status.json`.

### 14.1 The LUKS header copy (owner; decisions C9)

A worn or damaged LUKS header makes a stick unreadable even with the right
password. LUKS2 keeps two binary headers and two JSON copies, but both sit in
the first 16 MiB. Flint keeps a further copy **only inside encrypted space**,
never in plaintext on `/boot` (a plaintext copy would keep old password slots
attackable after a password change; `clock-power-health.md` §5 has the full
reasoning).

- **Both directions, every run, after Phase V.** The main stick's header goes
  to the spare's `/var/lib/flint/sticks/<main LUKS UUID>.luksheader`; the
  spare's header goes to the main stick's
  `/var/lib/flint/sticks/<spare LUKS UUID>.luksheader`. Each comes with a
  `.geometry` file: partition start, size, sector size and LUKS UUID, and
  what that stick's own records said then (its `keyslots.json`, generation and
  start-up keyboard).
  `cryptsetup luksHeaderBackup` writes to a temporary name, then it is
  renamed.
- **Stale after a password change.** `password-and-unlock.md`'s
  `keyslots-changed.d` hook sets `header_stale=true` in each pair record; the
  next backup refreshes the copies and clears it.
- **Repair.** When Back up Flint (running from either stick) finds the other
  stick's LUKS header unreadable, and the geometry matches, it offers "Repair
  the lock of your other Flint stick". It runs `luksHeaderRestore` from the
  copy after a typed password opens the copy (`cryptsetup open --test-passphrase
  --header <copy>`). Like every repair of another stick it first asks for the
  password of the person at the PC, works only on a stick that provably belongs with
  this one, and runs nothing from that stick (`updates-and-recovery.md` §16.4). A
  write-protected stick can't be repaired, only checked and its files copied.
- **A password changed after the copy (review finding 3, 2026-12-12).** Then
  the old password opens the copy but not the stick, which looks like damage.
  Before offering anything, Flint opens the stick read-only with the copy and
  compares: the keyslots of the copy and of the stick's own header (if it can
  be read), and the stick's `keyslots.json` (generation, password slot) with
  the record kept with the copy. Same keys: the lock is damaged, and putting
  the copy back changes no password. Different: it says, in plain words, that
  the password was changed after the spare was made, and offers "Copy its
  files to this stick" (read-only, through the copy), "Type its newer
  password", and "Go back to the password from <date>" (`RepairLockOlder`).
  `repair_lock` refuses to go back unless that was chosen. After any repair,
  the stick's `keyslots.json`, recovery key file and password-change journal
  are made to describe the lock that was put back (new generation if the
  password went back), so its start-up and the Password app recognise it; the
  account password follows at its next start (unlock-sync). A recovery key
  made after the copy no longer works, and the result says so. Check 47
  (`older_lock`) covers a healthy and a damaged lock after a password change.
- **Test BK-24** (added in reconciliation): corrupt both LUKS2 header copies
  of a virtual main stick, start from the spare, repair, and start from the
  main stick again.

---

## 15. Interruption table

"Spare boots?" means: started on its own, the backup stick reaches a desktop
with the copy shown. "Next run" is what the helper does first. P = power loss
or crash of the main stick's PC; U = the backup stick unplugged; C = Cancel or
SIGTERM.

| Phase / point | What's on the backup stick | Spare boots? | Next run |
|---|---|---|---|
| Before format (probe), class D | Previous contents partly overwritten by probe blocks | — (wasn't a Flint) | Class D again: erase confirmation |
| During format, before `luksFormat` finishes | Partial GPT/filesystems | — | Class D again (it's unrecognisable) |
| After `luksFormat`, before first commit | Empty or partial Flint, pairing key opens it | No (no copy yet) | Class C: format again silently |
| S: snapshotting | Unchanged | Yes, copy N−1 | Delete source snapshots `> N−1` that have no match on the spare |
| S: staging `/boot` | Old `/boot` + partial staging dir | Yes, N−1 | Delete `.flint-staging-*` |
| R: receiving | Partial writable `root-N`/`home-N`, no Received UUID | Yes, N−1 | Delete them, then §7.3 |
| V: verifying | Complete `root-N`/`home-N` | Yes, N−1 | Delete them and start over (re-verify is as costly as resend for small deltas; keeps the logic simple) |
| P: `@.new`, `@home.new`, fix-ups | `@.new` whose Parent UUID is `root-N` | Yes, N−1 | Delete `@.new`/`@home.new` (rule: a `.new` whose parent is newer than the live one is unfinished) |
| P: `install-bootloader` interrupted (rare: only when GRUB/shim changed) | Old kernels, half-written core or EFI file | UEFI or BIOS may fail until next run; the other path still works in most cases | Re-run `install-bootloader` |
| C1: before the switch menu is in place | Old menu, old kernels, old `@`/`@home`; N prepared next to them | Yes, N−1 as a whole | Roll back: delete `@.new`/`@home.new` and the folder |
| C2–C3: switch menu in place, `@home`/`@` not (all) exchanged | Menu names N and loads N's kernels from its folder | Yes, N as a whole (the initramfs exchanges what is left first) | Roll forward from the real state |
| C4–C6: N's files moving into `/boot`, final menu, old kernels going | Menu names N; its files in the folder or in `/boot` | Yes, N as a whole (its first start finishes `/boot` and makes its own menu) | Roll forward |
| X: cleanup | N switched, leftovers | Yes, N | Delete leftovers |
| Main stick pulled at any point | As the row for that phase | As that row | As that row; the main stick's `run.json` is advisory, the spare's real state decides |

The helper decides from the real state on the stick (the copy its menu names,
subvolume UUIDs, Parent UUIDs, Received UUIDs), not from `run.json`, which is
kept only to show "Your last backup didn't finish" and for logs. Every step is
idempotent.

---

## 16. Test plan (QEMU, two virtual sticks)

Add to `tools/run-vm.sh` a `--spare <file>` option that attaches a second
32 GiB qcow2 as `-device usb-storage,drive=spare,removable=on`, and a
`--host-disks` option that attaches an NVMe, a SATA and a virtio disk each
holding an NTFS "WINDOWS" filesystem. Pulls use QMP `device_del`; power loss
uses QMP `system_reset`/`quit`. A test-only environment variable
`FLINT_BACKUP_FAULT=<phase>:<step>` (compiled out of release builds by a
`build.sh` assertion) makes the helper `SIGKILL` itself at that point. Every
test checks at the end that the host disks' first and last MiB are unchanged
(hash before and after, from the host side).

| # | Test | Pass |
|---|---|---|
| BK-1 | First backup of a dev-built, handed-over image to a blank spare; then boot the spare **alone** in `uefi-sb`, `uefi`, `bios` | Password unlocks; desktop; `sha256sum` list of `/home` and `/etc` equals the main stick's at snapshot time |
| BK-2 | Identity: compare main and spare | All of LUKS UUID, fsid, `/boot` UUID, ESP serial, disk GUID, partition GUIDs differ; `luksDump` on the spare shows slot 0 argon2id with pinned params and slot 31 pbkdf2; volume keys differ (`luksDump --dump-volume-key`, test only) |
| BK-3 | Incremental: change files, install an app, install a second kernel and remove the first, back up, boot the spare | Newest kernel boots with modules; changed files present; run used `-p` (helper log) |
| BK-4 | Interruption matrix: each row of §15 × {fault-kill, `device_del` spare, `system_reset`}, 3 repeats | Spare boots to generation N−1 or N **exactly** (file list hash equals one of them); next run succeeds |
| BK-5 | The switch (§8.7): a cut before and after each of its steps, with a kernel change, the spare then started alone | One whole backup starts, N−1 before step 2 and N from then on; `flint-backup-finish-boot` finishes the rest (check 47) |
| BK-6 | "Used since": boot the spare alone, log out, shut down; back up from main | Class B dialog; Cancel leaves spare generations unchanged; also: mounting top level for a run without changes leaves `@`'s Generation unchanged; Generation read twice is stable |
| BK-7 | Direction: boot from the spare with the main stick attached; back up | Main stick shows class D with "the stick this backup was copied from" |
| BK-8 | Two spares of one main, made Monday and Friday; boot Monday's; target Friday's | Red "newer copy" text |
| BK-9 | Both sticks attached at boot, try both boot orders (`bootindex`) | `findmnt /`, `/boot`, `/boot/efi` all on the booted stick's disk |
| BK-10 | Target selection: host disks attached, a third USB stick mounted in Dolphin, the running stick | Host disks not listed; mounted stick greyed; running stick absent; `Start` with a forged id or token refused |
| BK-11 | Swap after choosing: choose spare, `device_del` it, attach a different blank stick at once, press Start | Refused, nothing written to the new stick (hash) |
| BK-12 | Fake capacity: on the host, a dm-linear table that maps a "64 GB" device onto a 16 GB file twice; pass it as the spare | Probe refuses with the real size about 16 GB; compare with `f3probe --destructive` |
| BK-13 | Initramfs identifiers: `lsinitrd` every `/boot/initrd.img-*` on main and spare; `grep` for the main stick's identifiers and for `etc/fstab`, `etc/crypttab` | None found. If found, the design must add an initramfs rebuild |
| BK-14 | btrfs semantics on trixie's kernel: writable snapshot of a received subvolume has Received UUID `-`; `exch` swaps two subvolumes atomically (run 1,000 times with a `system_reset` at a random moment; afterwards exactly one of each name exists) | As stated |
| BK-15 | Timings: full and incremental at 7 GB / 1 GB on QEMU with W0.3's `flash-good`, `flash-cheap` and `flash-cheap-usb2` profiles (`tools/exp/handover/env.sh`) | Record; update §3 |
| BK-16 | Size estimate: `send --no-data | receive --dump`, sum of `update_extent len=` | Within 20 % of bytes actually sent |
| BK-17 | `btrfs device stats --check` exit code on a healthy and on a corrupted device | Non-zero only with errors |
| BK-18 | Read error on main: `blkdebug` on the main image injecting EIO at a block inside a home file | The backup finishes without that file and names it (step `unreadable_files` of check 47-backup-powercuts) |
| BK-19 | Errors on spare: corrupt a few MiB of the spare's ciphertext on the host between runs | Scrub fails; "errors on backup stick" message |
| BK-20 | Space: fill main to 92 %; back up; fill spare | Parents dropped automatically; "too full" refusal before writing |
| BK-21 | Password drift: change password on main, back up | Asked for password; spare opens with the new one only; an interruption between add and kill leaves both, the next run removes the old |
| BK-22 | Restore: delete the main image; boot spare; back up to a third blank stick; boot the third | Works; the spare's `origin.json` retired and `.flint-backup/` emptied |
| BK-23 | Shutdown during copy (`systemctl poweroff` from the desktop) | Run cancels within 10 s; spare at N−1 |

Real hardware (milestone 6): BK-1, BK-4 (10 physical pulls), BK-12 with a known fake
stick if one can be bought, BK-15 on three real sticks.

---

## 17. Not in v1

- Merging two used copies; browsing older generations; more than one generation
  per backup stick (two sticks in rotation cover the common case, decision 5).
- "Restore from backup stick" in the setup wizard of a fresh stick.
- Backups to a hard drive or folder instead of a bootable stick.

---

## 18. Replacement text for SPEC.md "Back up Flint"

```markdown
## Back up Flint

"Plug in a second stick → Back up." The result is a spare Flint that starts on
its own on any PC. The full design is in `docs/design/backup.md`.

- **What it does.** It takes read-only snapshots of `@` and `@home` (while
  holding the dpkg lock, so no update is half-installed), copies them to the
  other stick with `btrfs send | btrfs receive` (only what changed after the
  first time), reads the whole copy back with `btrfs scrub`, and then switches
  the backup stick to the new copy with one change of its start-up menu. If
  anything interrupts it, the backup stick starts with one whole copy, the previous
  or the new one. The result says up to what time your files are in it.
- **Which way.** Always from the stick Flint is running from, to the other one.
  Flint never writes to the stick it runs from, or to the PC's own disks.
- **Choosing the stick.** Only USB sticks and SD cards are offered, never the
  running stick, never a drive that is open in Files. The stick is followed by
  its `diskseq`, so a stick swapped after choosing is never written to. It writes
  without asking only to this stick's own backup stick when nobody has used it
  since the last backup. Anything else needs "Erase this stick?" (naming the
  stick and what's on it) or, for a backup stick that was used on its own,
  "Replace it?", and your password.
- **First time on a stick.** A quick check that the stick is really as big as it
  claims, then the Flint layout with new identifiers everywhere (GPT, LUKS,
  btrfs, `/boot`, ESP) and its own new encryption key. It opens with your
  password, and with a random pairing key kept on the main stick so later
  backups don't need a password.
- **Boot fix-ups.** The copy's `fstab`, `20-flint-root.cfg` and `grub.cfg` have
  the main stick's identifiers replaced by the backup stick's; kernels and the
  (generic) initramfs are copied as they are; GRUB and shim are installed with
  the same helper `build.sh` uses (`--removable --no-nvram`).
- **Passwords.** The backup stick gets your password when it's made, and your
  new password at the first backup after you change it. Until then it opens
  with the old one.
- **Restore.** Start from the backup stick. To make a new spare, back it up to a
  new stick; it then becomes your main stick.
- **Space.** The main stick keeps one snapshot pair per backup stick for the
  next incremental copy; they are dropped automatically when space runs low (the
  next copy is then a full one). Each backup stick keeps one copy.
- **Telling you.** A reminder after 14 days without a backup, then weekly; a
  notice when a backup failed, when either stick shows errors, when a backup
  stick still has your old password, and when you started from a backup stick.
- **Privileges.** The app runs as you; a small D-Bus service (`flint-backupd`)
  does the disk work as root. Destructive steps need your Flint password, which
  is checked against this stick's own encryption.
```

---

## 19. Sources checked

Debian 13 man pages, read in the WSL `Debian` distro (13.8):
`btrfs-send(8)` and `btrfs-receive(8)` (btrfs-progs 6.14-1),
`btrfs-subvolume(8)` (SUBVOLUME FLAGS, delete `--commit-after`),
`btrfs-scrub(8)` (exit status, read-only scrub writes), `btrfstune(8)`,
`btrfs-filesystem(8)` (`du`), `mkfs.btrfs(8)` (`-U`),
`cryptsetup(8)` (NOTES ON PASSPHRASE PROCESSING), `cryptsetup-luksFormat(8)`,
`cryptsetup-luksAddKey(8)` (`--new-keyfile`, `--new-key-slot`),
`cryptsetup-open(8)` (`--test-passphrase`), `cryptsetup-luksKillSlot(8)`
(cryptsetup 2:2.7.5-2), `sgdisk(8)` (gdisk 1.0.10-2: `-G`, `-o`, `-Z`),
`mkfs.fat(8)` (volume ID from the clock), `grub-install(8)` (grub 2.12-9+deb13u4:
`--removable`, `--no-nvram`, `--uefi-secure-boot`), `udevadm(8)` (`lock`,
systemd 257.13), `exch(1)` (util-linux-extra 2.41.5),
`/usr/lib/udev/rules.d/60-persistent-storage.rules` (by-diskseq links);
`apt-cache policy f3` (9.0-1 in trixie).

Web:
- [btrfs: add support for RENAME_EXCHANGE and RENAME_WHITEOUT](https://patchwork.kernel.org/patch/8152711/)
- [btrfs: prevent rename2 from exchanging a subvol with a directory from different parents](https://lkml.iu.edu/hypermail/linux/kernel/2108.3/01295.html)
- [Proxmox on using RENAME_EXCHANGE for btrfs rollback](https://lists.proxmox.com/pipermail/pve-devel/2021-June/048545.html)
- [Btrfs: clear received_uuid field for new writable snapshots](https://android-kvm.googlesource.com/linux/+/70023da276ed7a46201e7b0d3168b005ad82fecb)
- [btrfs: Remove received information from snapshot on ro->rw switch](https://lore.kernel.org/all/20210908183312.GU3379@twin.jikos.cz/T/)
- [Receive finds parents only by received_uuid on the destination](https://lore.kernel.org/all/0fcbd697-11c5-0b32-7e08-80cf8d355271@gmail.com/T/)
- [block: add a sequence number to disks (diskseq)](https://lore.kernel.org/all/YOvgsTPba+uQLyDI@infradead.org/T/)
- [Race-free block device opening (BLKGETDISKSEQ after open)](https://lkml.iu.edu/hypermail/linux/kernel/2204.3/04309.html)

Needs a test (not confirmed by reading): BK-13 (no identifiers in the
initramfs), BK-14 (`exch` on subvolumes and `received_uuid` clearing on trixie's
kernel), BK-6 (generation stability), BK-16 (size estimate), BK-17
(`device stats --check`), BK-12 (simple probe vs `f3probe`), and that
`grub-install` accepts a `/dev/disk/by-diskseq/…` path as the install device
(otherwise the helper passes the resolved `/dev/sdX` right after
`assert_target`; covered by BK-1).

---

## Changed after W0.2 and the gap analysis (2026-12-11)

Decisions F8 (changed), F12, N6 (changed). Tasks: W4.1 (main app), W4.4
(rescue from the spare).

1. **"Started from" status (F8).** A spare records its own first successful
   start: when `flint-boot-ok` (`updates-and-recovery.md` §7.4) runs on a
   stick whose `origin.json` says it is a spare, it writes `proven=<date>` to
   `/var/lib/flint/spare-proven` on that spare. The next backup run reads it.
   The main window shows each spare as **"Started OK on <date>"** or **"Not yet
   tried: start your PC from it once"**. `flint-health` reminds once a month
   while any spare is untried. Never forced.
2. **Keep it apart.** The first-backup screen and Help say: "Keep your spare
   somewhere else than your main stick, not in the same bag."
3. **Lost spare.** Help: "A lost spare is protected by the password it had at
   its last backup. If someone might know that password, make a new spare and
   erase the lost one if you find it." (A changed password does not change an
   old spare's key; decisions C10.)
4. **Rescue from the spare** (`updates-and-recovery.md` §16.4; task W4.4).
   Started from a spare, the app offers **"Check or repair another Flint
   stick"**: check the other stick's start-up files against its own record;
   repair its start-up files, with the running stick's own programs, and only if
   the two sticks belong together (`updates-and-recovery.md` §16.4). A start-up
   partition is made anew (`mkfs`) only when it is certainly beyond repair: a
   read or `blkid -p` that fails or is unclear (status 8), or an `e2fsck` that
   can't do its work (status 8 and up), is tried again and then stops with
   nothing changed. Before `/boot` is made anew, its kernels that can still be
   read and match the record are kept aside, and the repair stops unless at
   least one kernel the system has modules for can be put back (kept, or the
   same file on the running stick) (review finding 8). And
   **"Copy my files to this spare"**, a file-level copy of the other stick's
   `/home` that skips unreadable files, for a main stick that can no longer
   complete a `send` (moved here from §17 "Not in v1"). Only the stick's `@home`
   is mounted for that (`subvol=@home`, `nosymfollow`), and only if it is a real
   subvolume: a link planted there would have led the copy, which reads as root,
   into the running system (security review, finding 2; check 47-hostile-stick).
5. **New tests:**
   - BK-25: break the main stick's ESP (delete `EFI/BOOT`), start from the
     spare, Repair → the main stick starts again.
   - BK-26: delete the newest `initrd.img-*` and corrupt `grub.cfg` on the
     main stick → Check reports both; Repair fixes both.
   - BK-27: make 50 MiB of the main stick's `/home` unreadable (dm `error`
     target) → "Copy my files" copies the rest and lists the files it skipped.
   - BK-28: start from a spare once → the main stick's next backup shows
     "Started OK on <date>".
