# First-boot encryption handover (milestone 4)

> **Status (2026-12-12): built, and run in virtual PCs.** `flint-firstboot`
> implements this document: the engine (task W2.3), the setup screens (W2.4) and the
> small factory image (W2.6). `flint-welcome` is the tour afterwards (W2.5). The
> whole of setup, with power cuts in every part, passes in all three start modes
> (check 14), and so do a cut before every single step (12), reused and fake sticks
> (13) and two sticks from one image (15). Real flash drives, and so the real times,
> come in W5.2.
>
> Where this document and `docs/decisions.md` differ, `decisions.md` wins.
> This document **owns** the handover state machine, the setup engine
> `flint-setupd`, the setup screens and their order (decisions B1–B11), the
> grow step, the counterfeit check and the background cleaner. It **uses**,
> without redefining: the start-up menu entries, one-time starts and
> `install-bootloader` (`updates-and-recovery.md` §5, §7, package `flint-boot`);
> keyslot roles, `keyslots.json`, the encryption lock, the start-up keyboard, the
> shared key-stretching file and the proof contract (`password-and-unlock.md` §4,
> §6, §8.3, §12); the header copy (`backup.md` §14); notices (`flint-health`,
> `clock-power-health.md` §4.3).
>
> Words used below: the **factory key** is the public key every image ships with, so
> a fresh stick can start by itself; a **keyslot** is a place in the encryption
> header (LUKS2) where one password or key unlocks the stick's real key; the
> **proof start** is the one restart where the new password is typed at the real
> start-up prompt; the **engine** is the program that does the work as the system's
> administrator, and the **screens** only talk to it.

---

## Decisions for the owner (all taken as recommended)

Everything else in this document follows from the audits and doesn't need your
input.

1. **Wi-Fi moves out of the setup wizard and onto the first desktop** (one hint
   in the tour: "click the network icon"). *Recommended: yes.* Setup needs no
   network, and this keeps Wi-Fi passwords from being saved before the stick is
   secured.
2. **The securing step uses the safe mode (`journal`) and checks the stick
   afterwards only if it was interrupted.** The fast mode (`checksum`) loses any
   block a stick tears when the power goes (W0.3); journal mode is about twice
   as slow on a slow stick (about 5 minutes on a good USB 3 stick, 22–28 minutes
   on a cheap one) and keeps the desktop smoother while it runs.
3. **The wizard asks your name, time zone and look while the stick is being
   secured, and keeps the answers in memory until securing has finished.**
   *Recommended: yes.* It hides a few minutes of waiting. If the stick is
   interrupted, those few questions are asked again.
4. **If the stick was used before, Flint wipes the old leftovers in the
   background after setup, and free space grows as it goes.** *Recommended: yes.*
   **Changed 2026-12-12** (code review, finding 16): was "New sticks are detected and
   skip this". A few samples can't prove that a stick is new, so every stick is read
   once in full and only what isn't empty is overwritten. A new stick gets its full
   size that way too, within the first quarter of an hour to an hour of use (§4.8).
5. **Each stick gets its own IDs during setup.** The encryption (LUKS) and
   `/boot` IDs change in phase A, before the password check and before anything
   personal exists; the partition IDs change in the grow step, and `/boot` and
   the ESP are then found by them. Without this, two sticks made from the same
   image and plugged in together at start-up mixed or failed to start in 6 of 6
   tries (W0.3). The btrfs ID stays as built (section 8.6).
6. **No copy of the encryption header on the stick's own `/boot`** (decisions C9):
   a readable copy would keep old password slots attackable after a password change.
   The only copy lives inside a backup stick's encrypted space (`backup.md` §14).
7. **Test images keep the `flint`/`flint` dev user behind a `FLINT_DEV=1` build
   switch, and a normal build refuses to contain it.** *Recommended: yes.*

---

## 1. The design in one page

**Secure first, then personalise.** Until the stick has a new, secret volume key,
nothing about the user is written to it except the language and keyboard
choice. Nothing irreversible happens until the user's password has unlocked the
stick at the real start-up prompt.

1. **First start (factory key).** The stick unlocks itself with the public
   factory key and boots into a minimal *setup mode*, a separate systemd target
   with no networking. The screens ask for **language, country, keyboard and the
   password**. The language and keyboard are saved. The password lives only in
   memory.
2. **Prepare the check.** A root helper adds the user's password as a second
   keyslot (the factory slot stays), puts the chosen keyboard layout into the
   initramfs, and asks GRUB to start **once** without the factory key. Then it
   restarts.
3. **Prove the password.** The user types the password at the real Plymouth
   prompt. If it works, the factory keyslot is deleted. If it fails 3 times, the
   PC restarts. GRUB's one-time choice has been used up, so the stick comes back
   to the wizard via the factory key, and the user can try again or pick another
   password. Nothing has been lost.
4. **Secure the stick.** Online LUKS2 re-encryption to a fresh random volume
   key, with a progress bar and an honest time estimate. Meanwhile the wizard asks
   the personal questions and holds the answers in memory. If the stick is pulled
   or the power fails, the next start asks for the password and carries on.
5. **Grow.** Check the stick isn't counterfeit, then grow the partition and the
   encryption mapping to fill the stick. The filesystem grows after setup, step by
   step, behind a background program that reads the new space and wipes whatever
   isn't empty.
6. **Apply and finish.** Create the account, apply the settings, set the start-up
   entry to normal, and restart into the desktop.

The image ships with the root partition cut down to **the system plus 256 MiB**,
so re-encryption touches about 6 GB instead of the whole 8.7 GB image. Re-encryption is the
slowest part of setup on an ordinary flash drive, because journal mode writes
every block twice (section 6).

---

## 2. The approaches compared

All times are for about 6 GB of system data on ordinary USB flash drives. W0.3
measured them in QEMU, throttled to measured stick speeds (section 6); real
sticks are measured in W5.2.

### (a) Online re-encryption as the first wizard step, before personal input. **Chosen.**

- **Exposure.** Only public OS bytes, the language and keyboard choice, and a
  password keyslot ever exist under the public key. Flash remnants therefore
  hold nothing personal (section 9).
- **Interruptions.** Every step is idempotent or atomic. Re-encryption resumes
  with `cryptsetup reencrypt --resume-only` after the password is typed at the
  next start (section 5).
- **Time.** About 4 min (good USB 3 stick) to about 1 hour (cheap stick in a
  USB 2 port) of re-encryption (table in section 6), plus one extra restart and
  1–4 min of preparation for the password check. Part of the wait is hidden
  behind the personal questions.
- **Effort and risk.** Moderate. All the logic runs in a normally booted system,
  as a systemd service with logs and a real UI, using only stock `cryptsetup`,
  `sgdisk`, `partx` and `btrfs` features.

### (b) Offline re-encryption from the initramfs

- **Exposure.** Same as (a).
- **Interruptions.** Natural: the password is typed in the initramfs and offline
  `cryptsetup reencrypt` resumes there before root is mounted.
- **Time.** Same speed (both are limited by the stick), but nothing can be hidden
  behind other questions.
- **Effort and risk: why it lost.**
  - The whole operation becomes boot-critical shell code in a custom dracut
    module. A bug there is an unbootable stick with no UI to explain it.
  - The UI is Plymouth text plus a bar. There's no battery or charger check
    (UPower doesn't run in the initramfs), no lid or suspend inhibitor, and
    systemd's initrd job timeouts must be overridden for a 30-minute step.
  - It's much harder for an AI-assisted non-expert to debug.
  - Its one real advantage, getting the password at the boot prompt, is matched
    in (a) by systemd's 2.5-minute kernel-keyring password cache, with a wizard
    prompt as the fallback (section 4.3).

### (c) Unencrypted or factory-keyed read-only seed, with a fresh LUKS volume created on first boot and the system copied in

- **Exposure.** Same as (a), no better. In (a) nothing personal is ever written
  under the public key either.
- **Layout: why it lost.** The seed occupies the front of the stick and the new
  volume must go in the free tail. Afterwards the seed's space is a hole. Filling
  it means one of these:
  - a two-device btrfs (two LUKS unlocks at every boot, forever);
  - moving everything twice (btrfs `device remove` onto the tail, then back);
  - writing a full-stick-size image so the seed can sit at the end (a 32 GB raw
    write with the usual tools takes 45+ min).

  btrfs's *seed device* feature (`btrfstune -S 1`, then `device add` / `device
  remove`) does the copy elegantly and gives a new fsid for free, but it doesn't
  solve the hole.
- **Time.** It copies only used data, but file-level copying (rsync, or btrfs
  send/receive) of ~200,000 small files is slower on flash than sequential block
  re-encryption.
- **Effort.** Roughly twice (a): two boot paths (seed root and real root), a
  copier, and a repartitioning dance with more reboots.
- **Plain variant.** An unencrypted seed encrypted in place with `cryptsetup
  reencrypt --encrypt --reduce-device-size 32M` has the same exposure as the
  factory key (man page: "the whole device must be treated as unencrypted"). It
  uses a datashift mode whose resilience can't be changed, and it needs a boot
  path for both plaintext and LUKS roots. Experiment W0.8 showed that it can be made
  safe and would halve the securing time; it is a candidate for a later version, not
  part of this one (section 13).

### (d1) Encrypt at write time in the Flint USB Creator: the best in theory, not for v1

The Creator would ask for the password on Windows or macOS, generate a fresh
volume key, and encrypt the image stream while writing it, so no public key
would ever touch the stick and nothing would need re-encrypting.

It lost on three counts:

- It needs a byte-exact LUKS2 writer (argon2id, AF splitter, JSON header)
  ported to two OSes. That is custom cryptography, high risk.
- It only works for sticks made by the Creator, which is the last milestone.
- The password typed on Windows still needs a proof boot on Flint's keyboard
  path.

Keep it as a possible later optimisation. This design stays compatible, because
the Creator could later hand over a stick whose state already says "secured".

### (d2) Re-encrypt immediately at first boot under a temporary random key kept only in RAM, overlapping the whole wizard

It lost because any interruption before the password slot exists (including a
failed proof boot) loses that key, and the only recovery is writing the stick
again. (a) gets most of the overlap safely through decision 3.

### Summary

| | Personal data ever under the public key | Resumes after a pull | Extra time vs (a) | Effort | Boot-critical custom code |
|---|---|---|---|---|---|
| **(a)** | no | yes (password at next start) | — | medium | one GRUB entry script and one generator |
| (b) | no | yes | ±0, less hidden | medium-high | a dracut module doing the whole job |
| (c) | no | partly (several reboots) | +0 to +50 % | high | two root boot paths |
| (d1) | no | n/a (rewrite the stick) | −100 % | very high | none, but custom crypto in the Creator |
| (d2) | no | no (rewrite the stick) | −10 to −30 % | medium | none |

---

## 3. Ground rules (the invariants every step keeps)

1. **No personal data under the public key.** Until state `reencrypted`, the only
   user-chosen things written to disk are the locale, the keyboard layout and a
   LUKS keyslot. Everything else is held in RAM:
   - The password is in the helper's and wizard's memory only. It is never in
     argv, the environment, logs or a file.
   - journald is `Storage=volatile` and systemd-coredump is `Storage=none`.
     Both setup services have `LimitCORE=0`.
   - The kiosk's `HOME` is on tmpfs.
   - NetworkManager doesn't run in setup mode.
2. **Nothing irreversible before the proof.** The factory keyslot is deleted only
   after the user's password has unlocked this stick at the real Plymouth prompt,
   on a boot that had no key file.
3. **One active keyslot during re-encryption.** The man page requires it for
   `--key-file`. Recovery-key and backup pairing slots are added only after
   `reencrypted` (audit I2).
4. **The state file is a hint, and the disk is the truth.** Every step checks the
   real state first (`luksDump`, partition sizes, `getent`) and is safe to run
   twice. The state file is written (temp file, `fsync`, `rename`, `fsync` of the
   directory) only after the step's effect is durable.
5. **Every boot during setup lands in setup mode,** whatever GRUB entry was
   picked. A systemd generator keys this off the state file, not off the kernel
   command line.
6. **Fresh randomness.** The new volume key comes from `--use-random` on the
   user's own PC at setup time. The image must not ship a credited random seed or
   any per-machine secret (build assertions in section 8.1).
7. **Never touch a disk that isn't this stick.** The disk to grow is derived from
   the active root mapping and checked: USB or MMC transport, and partitions 2 and
   3 on it are the mounted `/boot/efi` and `/boot` (security-sol D3).

---

## 4. The step sequence

### 4.0 Notation and names

| Name | Meaning |
|---|---|
| `U` | LUKS UUID (from `rd.luks.uuid=` in `/proc/cmdline`) |
| `MAP` | `luks-U`, the name systemd-cryptsetup gave the mapping at this start |
| `P4` | the root partition: the one device under the active mapping `MAP` (`/sys/block/dm-N/slaves/`), found by device number. Never `/dev/disk/by-uuid/U`: with two sticks from one image that link can point at the other stick, and step A3 3a changes the UUID (W0.3) |
| `DISK` | `/dev/$(lsblk -ndo PKNAME P4)`, checked as in rule 7 |
| `⟨pw⟩ \|` | the helper writes the passphrase bytes (UTF-8, no trailing newline) into the command's stdin through a pipe. Nothing goes through a shell. |
| `$PBKDF` | the pinned argon2id arguments from the password design, e.g. `--pbkdf argon2id --pbkdf-memory M --pbkdf-parallel P --pbkdf-force-iterations T` |
| `S` | the state file `/var/lib/flint/handover/state` (root, 0600, `key=value` lines) |
| `A` | the marker `/var/lib/flint/handover/active`. While it exists, every boot is setup mode. |

Fields in `S`:

| Field | Holds |
|---|---|
| `phase` | the current phase |
| `factory_slot` | number of the factory keyslot |
| `user_slot` | number of the user's keyslot |
| `vk_digest` | the salt of the digest bound to segment `0`, from before re-encryption (S1) |
| `interruptions` | how many times re-encryption was resumed |
| `locale`, `kbd_layout`, `kbd_variant` | the language and keyboard choices |
| `luks_uuid_new`, `boot_uuid_new` | the stick's own LUKS and `/boot` IDs, chosen in A3 step 3a |
| `guid_disk`, `guid_p1` … `guid_p4` | the new partition IDs, chosen up front |
| `tail_state` | `unread` (the samples found nothing, the rest is still to be read), `dirty` (old contents found), `clean`, `counterfeit` or `fixed` (not a USB stick or SD card: the size stays). Also written to `/var/lib/flint/tail-state`, which other programs may read |
| `clean_to` | how far the background wipe has got, in bytes |

Phases, in order: `factory → locale-set → preparing → proof-pending (⇄
proof-failed) → proof-ok → factory-slot-removed → reencrypting → reencrypted →
grown → configured → finalized → done`. There is also one terminal error phase,
`damaged`.

### 4.1 Build time (state `factory`)

`build.sh` produces:

- LUKS2 with the factory keyslot 0 (pbkdf2/1000, as now).
- A root partition shrunk to the system plus 256 MiB (section 8.1).
- `S` with `phase=factory`, `factory_slot=0`, and the marker `A`.
- The GRUB setup entry as default: `saved_entry=flint-setup` in `grubenv`.
  (`GRUB_DEFAULT=saved` is permanent and belongs to `flint-boot`,
  `/etc/default/grub.d/40-flint-boot.cfg`.)
- The kernel command line in `20-flint-root.cfg` **without** `rd.luks.key=`. Only
  the setup entry adds it (section 8.3).
- A `flint-setup` system user (`useradd --system --no-create-home --shell
  /usr/sbin/nologin flint-setup`, no password, not in `sudo`).
- Setup-time drop-ins, named `60-` so they win over `flint-privacy`'s:
  - `/etc/systemd/journald.conf.d/60-flint-setup.conf` (`Storage=volatile`)
  - `/etc/systemd/coredump.conf.d/60-flint-setup.conf` (`Storage=none`)

### 4.2 Phase A: first start, factory key (`factory → locale-set → preparing → proof-pending`)

**Boot.** GRUB's default entry is "Flint – first-time setup", with
`rd.luks.key=U=/etc/flint/factory.key flint.setup=factory`. The stick unlocks
without a prompt. The generator sees `A` and makes `flint-setup.target` the
default target. That target starts `flint-setupd` (the root helper) and
`flint-setup-ui` (the kiosk) and nothing else from `graphical.target`: no SDDM,
no NetworkManager, no Bluetooth, no CUPS.

**A1. Language. A2. Keyboard.** The wizard calls `SetLocale` and `SetKeyboard`.
The helper validates them against the allow-lists (section 7.2) and writes:

- `/etc/locale.gen` and `locale-gen` for that one locale, and `/etc/default/locale`;
- `/etc/default/keyboard`;
- through the password design's hook (PW-3), the boot keymap configuration.

It records `S: phase=locale-set locale=… kbd_layout=… kbd_variant=…`. The screens
restart themselves (about 2 s) when the keyboard changed, and come back on "Try your
keyboard". Their own texts stay English in this version; the language applies to the
desktop and the apps.

The engine does not keep the country: it is a fact about the person. It shapes the
keyboard list now, and the screens ask for confirmation after the password check.

**The USB port.** When setup mode starts, the helper reads the stick's link
speed from `/sys/bus/usb/devices/<dev>/speed`, where `<dev>` is the USB device
above the root's disk. `480` means a USB 2 port; USB 3 ports report 5000 or
more. It publishes the answer as the property `SlowPort` (§7.2), and as `SlowStick` if the
stick itself only knows USB 2, so another port wouldn't help. The Check
screen (section 6) then says so before the user
presses **Restart now**, when moving the stick costs nothing but a restart.

**A3. Password.** The password design's pages produce a passphrase that has
passed its checks. The wizard calls `PrepareCheck(passphrase)`. The helper then
runs the following steps, each one idempotent.

1. Record `phase=preparing`.
2. Read `cryptsetup luksDump --dump-json-metadata P4`. Expect slot 0 (factory)
   and possibly a stale user slot from an earlier attempt. Remove any slot other
   than `factory_slot`, authorised by the factory key:

   ```
   cryptsetup luksKillSlot --key-file /etc/flint/factory.key P4 <n>
   ```
3. Add the user slot:

   ```
   ⟨pw⟩ | cryptsetup luksAddKey --key-file /etc/flint/factory.key \
          --new-keyfile - --new-key-slot 1 $PBKDF P4
   ```

   The existing key comes from `--key-file`. The new passphrase is read from
   stdin through `--new-keyfile -` (`cryptsetup-luksAddKey(8)`). Then verify the
   new slot:

   ```
   ⟨pw⟩ | cryptsetup open --test-passphrase --key-slot 1 --key-file - P4
   ```

   Record `user_slot=1`.

3a. **Give this stick its own IDs** (decision 5; W0.3 item 7, HO-17). Find
    this stick as the parent disk of the unlocked root's LUKS device, by device
    number (`MAJ:MIN`), never by UUID and never through the mounted `/boot`:
    with two fresh sticks plugged in, the mounted `/boot` came from the other
    stick (W0.3). Its `/boot` and ESP are partitions 3 and 2 of that disk.
    Choose the new LUKS UUID and `/boot` UUID once and record them in `S`
    (`luks_uuid_new`, `boot_uuid_new`), so a repeat uses the same values. Then,
    in an order in which **every cut leaves a stick that starts**:
    1. write the ESP's `EFI/BOOT/grub.cfg` stub to search the new `/boot`
       UUID and fall back to the old one (two `search` commands with a test
       between them, because GRUB's language has no `||`), temp file and rename;
    2. rewrite `/boot/grub/grub.cfg` the same way: every entry searches for both
       `/boot` UUIDs. GRUB can't see the encrypted partition's ID, so the menu
       tries the **old LUKS UUID at one start and the new one at the next**
       (`flint_id_try` in `grubenv`). The final menu, with only the new IDs, is
       written ready beside it (`grub.cfg.flint-ids`);
    3. `tune2fs -U NEW` on the unmounted `/boot`;
    4. `cryptsetup luksUUID --uuid NEW P4`, and at once the ready menu is renamed
       into place;
    5. rewrite `/etc/default/grub.d/20-flint-root.cfg`;
    6. `install-bootloader --self --force` (the BIOS core embeds the `/boot`
       UUID) and `update-grub`, then record `ids_done`.

    The initramfs takes the LUKS UUID from the command line, so it needs no
    change for this. The proof boot then proves the new IDs.

    **A cut between step 4's two writes** costs one slow start: the first start
    after it looks for the old ID in vain and restarts the PC by itself after about
    4 minutes, the second one tries the new ID and works, and setup carries on.
    *(Changed 2026-12-12, `7c150b8`: before, such a cut left a stick that had to be
    written again. The design called it a matter of milliseconds; a test's random
    cut hit it.)*

    This step runs here, before S2, because `luksUUID` writes the
    LUKS2 header that S2 holds, and before anything else writes to `/boot` or
    the ESP, so those writes go to this stick. W0.3 proved the step itself
    (4 of 4 clean starts next to another stick, both firmware orders). Check 12 cuts
    before every one of its writes, check 14 exactly between step 4's two.
4. Rebuild the initramfs for every installed kernel, **atomically**. dracut
   writes its output in place, so build to a temporary name and rename:

   ```
   dracut --force /boot/initrd.img-K.new K
   sync -f /boot
   mv -f /boot/initrd.img-K.new /boot/initrd.img-K
   sync -f /boot
   ```

   Then verify with `lsinitrd /boot/initrd.img-K`: the keymap files the password
   design names are present. The factory key file is still inside, which is
   harmless because it is public (audit I1).
5. Record `phase=proof-pending`, then:

   ```
   /usr/lib/flint/boot-once flint-proof   # checks the id is in grub.cfg (update-grub once if not), then grub-reboot
   systemctl reboot
   ```

   `grub-reboot` picks the **proof** entry `flint-proof` for one boot only
   (emitted by `/etc/grub.d/05_flint` in `flint-boot`, see section 8.3). It is
   the normal entry with two differences: `flint.proof=handover`, and `tries=4`
   in place of the permanent `tries=0` (`tries=4` gives 3 typed attempts,
   because systemd-cryptsetup's cached-password retry uses one; W0.2). It has no key file, so the unlock path
   is exactly the one the user will have for the life of the stick.

On disk after phase A, under the public key: `S`, the locale and keyboard files,
the new IDs, and the user keyslot (which wraps the *public* volume key, see
section 9). On `/boot` and the ESP: the new initramfs, `grub.cfg`, `grubenv`,
the ESP stub and the BIOS core. **Nothing else.**

### 4.3 Phase P: the proof boot (`proof-pending → proof-ok → factory-slot-removed`)

**Boot.** GRUB uses the one-time entry and clears `next_entry` in `grubenv` as it
boots (test HO-4). The kernel command line has no `rd.luks.key=`, and has
`rd.shell=0 rd.emergency=reboot` (section 8.3). Plymouth shows the password box,
with the keymap from phase A.

- **Wrong 3 times** (the proof entry's `tries=4`, i.e. 3 typed attempts; normal entries use `tries=0`): the cryptsetup unit fails,
  its initramfs drop-in `FailureAction=reboot` restarts the PC within seconds
  (test HO-5; without the drop-in dracut would wait `rd.retry`, 180 s, first). GRUB's
  default is still the setup entry, so the stick comes back to the wizard through
  the factory key. The helper sees `phase=proof-pending` and that the key was
  used (`rd.luks.key=` is in `/proc/cmdline`). It records `phase=proof-failed`,
  and the wizard shows the failure screen ("Your password didn't work", section 6).
  - **Try again:** `boot-once flint-proof` and reboot as in step 5.
  - **Choose a different password:** back to A3. Step 2 then removes the old
    user slot.
- **Unlocked:** systemd-cryptsetup caches the typed passphrase in root's kernel
  keyring under the key name `cryptsetup` for 2.5 min (`crypttab(5)`
  `password-cache=` defaults to `yes`; `systemd-ask-password(1)` documents the
  key name and timeout; `pam_systemd_loadkey(8)` relies on the same key).

**P1.** `flint-setupd` starts in setup mode. It runs with `KeyringMode=shared` so
root's user keyring is reachable (`systemd.exec(5)`; the default `private` would
hide it). It sees `phase=proof-pending` and no `rd.luks.key=` in
`/proc/cmdline`. The volume was therefore opened by a typed password, and the
only typeable keyslot is the user's.

**P2. Get the passphrase.** The helper reads `keyctl pipe %user:cryptsetup` (from
`keyutils`). The value may hold several NUL-separated entries if the user
mistyped first. It tests each entry:

```
⟨candidate⟩ | cryptsetup open --test-passphrase --key-slot <user_slot> --key-file - P4
```

The helper reads the cache once, when it starts (P1), and keeps the
passphrase in locked memory until phase G ends; it does not wait for the
wizard to ask. That is why `flint-setupd` is started by `flint-setup.target`
at boot rather than only on demand (§8.4). On the slowest sticks measured, the
session started 55 s after the unlock, and a resumed S2 slows everything
further; the cache lives 150 s (W0.3, extra A).

If the cache has expired or is missing, the wizard asks once: "Type your
password once more to continue" (`SupplyPassphrase`), and the same test is run.
The helper does **not** unlink the keyring entry: `flint-unlock-sync` and a
resumed phase may need it, and it expires by itself 2.5 minutes after the last
typed attempt (W0.2 Q4/Q5; decisions C13).

**P3.** Record `phase=proof-ok`. Then make the normal entry the default by clearing
`saved_entry`. From here on, an interruption brings the
user back to the password prompt, not to the factory key.

**P4. Delete the factory slot.**

```
⟨pw⟩ | cryptsetup luksKillSlot --key-file - P4 <factory_slot>
```

The remaining passphrase is supplied and checked (`cryptsetup-luksKillSlot(8)`:
"Except running in batch-mode (-q) a remaining passphrase must be supplied").
Then verify that `luksDump --dump-json-metadata` lists exactly one keyslot, the
user's. Record `phase=factory-slot-removed`. Then run `update-grub`: the setup
entry disappears, because `05_flint` only emits it before this phase.

### 4.4 Phase S: securing the stick (`factory-slot-removed → reencrypting → reencrypted`)

**S1.** Before starting:

- Read the salt of the digest bound to segment `0` (the entry of `digests`
  whose `segments` contains `"0"`) from `luksDump --dump-json-metadata` and
  record it as `vk_digest`.
- Keep the PC awake (a logind inhibitor lock; shutdown stays allowed, because SIGTERM
  is safe, per I3). The built engine also blocks sleep when the lid is closed, which
  goes against decision G3 ("never the lid"): see `decisions.md`, "For the
  integration task to check".
- If UPower reports the PC is on battery and under 50 %, the wizard asks the user
  to plug in the charger. It doesn't block.

Record `phase=reencrypting`.

**S2. Re-encrypt online.** The mapping `MAP` is active, so this is online
re-encryption (`cryptsetup-reencrypt(8)`: "With <device> parameter cryptsetup
looks up active <device> dm mapping… online reencryption takes place").

```
⟨pw⟩ | cryptsetup reencrypt --key-file - --resilience journal --use-random \
       --progress-json --progress-frequency 1 $PBKDF P4
```

- **`--key-file -`** works because exactly one keyslot is active (man page:
  "--key-file option can be used only if there is only one active keyslot").
- **`$PBKDF` is required.** Re-encryption creates the new keyslot that wraps the
  new key, with cryptsetup's benchmark defaults unless told otherwise (up to
  1 GiB and 4 threads, audit H3). Verify the resulting parameters with
  `luksDump`.
- **`--use-random`** is belt and braces for rule 6.
- **`--resilience journal`** (decision 2). Checksum mode "requires that the
  device sector write is atomic", and a USB flash drive gives no such promise.
  W0.3 simulated a torn 4 KiB write at 16 points of S2: in checksum mode the
  torn block decrypted to random bytes after recovery every time (8 of 8); in
  journal mode it was restored every time. Journal mode writes every block
  twice (once to the journal in the LUKS2 header area, then in place), so it
  takes about twice as long wherever the stick's write speed is the limit,
  which on a flash drive is always (section 6). Its hotzone, the region being
  rewritten at any moment, is limited by the journal to about 15.5 MiB. That
  keeps the desktop usable while S2 runs: W0.3 measured a typical `fsync`
  wait of 0.13 s on a good stick and 1.9 s on a cheap one, where checksum mode
  with its default 617 MiB hotzone froze every save for 16 s to over 3 min.
- **Progress.** The helper parses each `--progress-json` line (`device_bytes`,
  `device_size`, `eta_ms`) and emits the D-Bus `Progress` signal.
  `--progress-json` reaches 100 % before cryptsetup is done: the wipe of the
  old keyslots and the last header writes follow, about 550 MB of writes
  (18 s on a good stick, about 100 s on a cheap one, about 3–4 min on USB 2).
  From 100 % until the command exits the wizard shows "Finishing securing…",
  not "done". A cut in that window is the case S3a handles.

**S3. Resume after any interruption.** The next start reaches the Plymouth
prompt; the default entry is normal after P3. systemd-cryptsetup activates the
device mid-re-encryption and runs any recovery needed (man page: "The recovery is
currently run automatically on next activation"). Setup mode starts again,
because `A` still exists. The helper then:

1. gets the passphrase as in P2;
2. increments `interruptions`;
3. reads `luksDump --dump-json-metadata` and acts on what it finds:

   | Header shows | Meaning | Helper runs |
   |---|---|---|
   | a mandatory requirement starting `online-reencrypt` | re-encryption is in progress | `⟨pw⟩ \| cryptsetup reencrypt --resume-only --key-file - --progress-json --progress-frequency 1 P4` |
   | no such requirement; the digest bound to segment `0` still has salt `vk_digest`; a luks2 keyslot belongs to a digest bound to no segment | S2 was cut after adding its new keyslot, before its re-encryption metadata (its first 2–6 s) | `cryptsetup luksKillSlot -q P4 <n>` for each such keyslot, then S2 again (S2's `--key-file -` refuses to run with two active keyslots) |
   | no such requirement; the digest bound to segment `0` still has salt `vk_digest`; one keyslot | re-encryption never started | S2 again |
   | no such requirement; the digest bound to segment `0` has another salt | re-encryption finished, the state file is behind | record `reencrypted` |

   Compare the digest bound to segment `0`, never "is there a new digest": a
   new, unbound digest exists from the first seconds of S2, while every block
   is still under the factory key. An S3 that looked for any new digest
   reported "reencrypted" on a stick still under the factory key in W0.3.

**S3a. Finish a re-encryption that was cut after its data pass (initramfs).**
After the data pass, cryptsetup 2.7 first wipes the old password keyslot (a
multi-pass wipe, while the JSON still binds that slot to the old key), then
updates the JSON with the old slot gone but the `online-reencrypt-v2`
requirement still set, then wipes the 16 MiB reencrypt keyslot area (about
540 MB of writes), and only then writes the header without the requirement. A
pull or power cut anywhere in that window (18 s on a good stick, about 100 s
on a cheap one, more on USB 2) leaves a header that **no password opens**:
activating a device with the requirement needs the old volume key, and its
keyslot is gone or half wiped. All data is already under the new key. W0.3
found this in 4 of 4 cuts after 100 % in round 1 and in every write-by-write
cut of round 3.

So while setup mode is armed, the initramfs runs `flint-luks-finish` before
`cryptsetup-pre.target` on every start (§8.2). It reads the LUKS2 JSON and
acts only when all of these hold: a requirement starting `online-reencrypt`;
exactly one data segment, identical (offset, size, cipher, sector size) to
the `backup-final` segment; and that segment's digest has a luks2 keyslot.
It then writes what cryptsetup would have written: only that digest's luks2
keyslots, the one data segment bound to that digest, no requirement,
`seqid + 1`, both header copies with fresh checksums, and zeroes in the
dropped keyslot areas. If one copy is torn or older than the other, that one is
written first, synced and read back, and only then the good one, so a cut during
the repair itself always leaves a good header (check 13). It needs no key and refuses every other state (no
requirement; two data segments, which means still re-encrypting; a data
segment that isn't the final layout), so it is safe on every start of a
setup-mode stick. W0.3's `tools/exp/handover/guest/luks-finish.py` (finisher
v2, about 130 lines of standard-library Python) proved it in 7 real-image
starts and every synthetic cut from the first old-slot write to the last
JSON write: the user typed only the password, and the stick finished by
itself. The order should be reported to cryptsetup upstream with W0.3's
reproduction (`t-initrd-finish.sh`); if upstream drops the requirement before
wiping the old slots, the finisher becomes a no-op.

**S4. Verify.** `luksDump` must show:

- one keyslot, with the pinned argon2id parameters. Read its number from
  `luksDump`: after P4 and S2 it is `0` (re-encryption creates the new slot in
  the first free number), not the user's old `1` (W0.3 item 3). Record it in
  `keyslots.json`. Re-encryption resets the slot's priority to `normal`; the
  password design wants `prefer`, so run `cryptsetup config --priority prefer
  --key-slot <n> P4` here;
- no reencrypt keyslot and no requirement flag;
- one `crypt` segment of size `dynamic`.

If `interruptions > 0`, also run `btrfs scrub start -B /`, read-only in practice;
it repairs metadata from btrfs's second copy where it can. Journal mode
restores torn blocks, so the scrub is the check after an interruption, not the
repair for one. If the scrub reports
uncorrectable errors, record `phase=damaged` and show "Flint has to be put on the stick again" ("write Flint to
the stick again"). There is no user data yet, so nothing is lost.

Record `phase=reencrypted`. Release the inhibitor.

### 4.5 Phase G: grow (`reencrypted → grown`)

All of this runs while the passphrase is still in memory.
`cryptsetup resize` needs it (`cryptsetup-resize(8)`: it tries a token, and
"only if it failed, it'd ask for a passphrase").

**G1. Pick and check the disk** (rule 7). `lsblk -ndo TRAN DISK` must be `usb`
or `mmc`. The `MAJ:MIN` of `findmnt -no SOURCE /boot` must equal `DISK`
partition 3, and of `/boot/efi` partition 2. `P4` must be partition 4. A disk that is
neither USB nor an SD card keeps its size (`tail_state=fixed`) and setup goes on.

**G2. Read-only capacity check and first look at the contents** (helper code, `O_DIRECT` reads
of 4 KiB, on the raw disk). Let `E` be the current end of partition 4.

- **Wrap check (stride probe).** Hash every 512-byte sector of three 16 MiB
  reference windows: the start of the disk (PMBR and GPT), the start of P4
  (the LUKS2 header) and P4 + 16 MiB (the first ciphertext). Then read 4 KiB
  every 16 MiB from `E` to the disk end (the same reads as the first look)
  and look each 512-byte sector up in those hashes. A hit means the stick
  wraps around: it's counterfeit. Because the stride equals the window size,
  every wrap period puts at least one sample inside each window, whatever the
  modulus. A read error counts the same. (W0.3: it caught a 12 GiB + 100 MiB
  wrap that a check at 256 MiB boundaries missed, and whose G7 sentinels then
  destroyed the root; 1.6–3.7 s on a 64 GiB fake.)
- **First look.** Read one block every 16 MiB from `E` to the end. If every
  block is all `0x00` or all `0xFF`, record `tail_state=unread`. Otherwise
  `dirty`. A 128 GB stick needs about 7,600 reads, 10–20 s on USB 2; the wrap
  check uses the same reads. These samples are 4 KiB in every 16 MiB: enough to
  judge the capacity, never enough to call the space empty (old files can lie
  between them). So the word only chooses the notice; the space is read in full
  afterwards either way (§4.8).
- **If counterfeit:** record `tail_state=counterfeit`, skip G3 to G6, and keep
  the current size (about 1 GB free, the shipped margin plus the slack inside
  btrfs's allocated chunks). Show the "holds less than it says" screen.

**G3. New IDs** (decision 5). Choose `guid_disk` and `guid_p1` … `guid_p4` once
(random UUIDs) and record them in `S`.

**G4. Rewrite the GPT** (`sgdisk(8)`). Read the start of partition 4 with
`sgdisk -i 4 DISK`. Then:

```
sgdisk --move-second-header DISK
sgdisk --align-end --delete=4 --new=4:<start>:0 --typecode=4:8309 \
       --change-name=4:"Flint" \
       --disk-guid=<guid_disk> --partition-guid=1:<guid_p1> \
       --partition-guid=2:<guid_p2> --partition-guid=3:<guid_p3> \
       --partition-guid=4:<guid_p4> DISK
partx --update --nr 4 DISK
udevadm trigger --action=change --settle DISK
```

- The order matters. The first command moves the backup GPT from the image's end
  to the real end before partition 4 grows over the old copy.
- `--align-end` keeps the size a multiple of 4 KiB, which dm-crypt with
  `--sector-size 4096` needs.
- `partx --update` resizes the in-use partition through BLKPG. A whole-table
  reread would fail with EBUSY. sgdisk's own failed reread of the table is a
  warning only (test HO-8).
- Each save writes both GPT copies, so a torn write leaves one valid copy with
  either the old or the new layout. Both are consistent.
- Every command is safe to repeat with the same arguments.
- Verify: `blockdev --getsize64 P4` matches what `sgdisk -i 4` reports.

**G5.** Rewrite `/etc/fstab` so `/boot` and `/boot/efi` are found by
`PARTUUID=<guid_p3>` and `<guid_p2>`, with `nofail` (written to a temp file and
renamed). `nofail` makes an interruption between G4 and G5 harmless: the system
still boots, and the helper redoes G5.

**G6. Grow the encryption mapping:**

```
⟨pw⟩ | cryptsetup resize --key-file - MAP
```

The segment is `dynamic`, so the mapping simply follows the partition.

**G7. Sentinel test and filesystem.** Skip this step for counterfeit sticks.
Let `B` be the btrfs device size. The region of `/dev/mapper/MAP` beyond `B` is
mapped but unused by btrfs, which never writes past its device size. Write one
random 4 KiB block at every 1 GiB boundary there (`O_DIRECT` plus `fdatasync`),
then read each one back. A mismatch means the stick silently drops writes:
record `counterfeit` and show the same screen. Writes through `/dev/mapper` while btrfs
is mounted are allowed: `CONFIG_BLK_DEV_WRITE_MOUNTED=y` on trixie's 6.12
kernel (W0.3). G7 is what catches a stick whose upper part reads as zeros and
drops writes; G2 has already excluded wrapping, so its writes land beyond the
image (W0.3 item 6).

btrfs stays as it is. The background cleaner (section 4.8) grows it step by step
after setup.

Record `phase=grown`.

### 4.6 Phase C: personal settings, applied under the new key (`grown → configured`)

The screens have collected these during phase S, in memory only (decision 3):

- full name and the name of the files folder (the user name);
- country (confirmed), and with it the time zone, paper size and the way dates and
  numbers look;
- light or dark look;
- privacy summary (read only);
- the accessibility choices made during setup: text size, high contrast, screen
  reader. The new account starts with them, the screen reader included. (The
  on-screen keyboard is setup's own; the desktop has none in this version.)

`Finish` is refused until `phase ≥ grown`. Then the helper does the
following, each step idempotent:

1. **Account.** Create it. If an earlier, interrupted try already made it, that one is
   removed and it is made again from scratch:

   ```
   useradd --create-home --shell /bin/bash --comment "<full name>" \
           --groups sudo,audio,video,plugdev,netdev,users,bluetooth,lpadmin <user>
   ```

   Then set the account password to the same passphrase: `⟨user:pw⟩ | chpasswd`
   (yescrypt, from Debian's `login.defs`).
2. **Time zone:** `timedatectl set-timezone <tz>`. The RTC policy is audit H5's,
   not this design's.
3. **Look:** write `/var/lib/flint/first-login/<user>.conf` with `look=dark` or
   `light`. Flint's first-login script (`/usr/lib/flint/user-setup`) runs
   `flint-look` from it in the user's session. High contrast travels the same way
   (`high_contrast=yes`). Larger text and the screen reader are written into the
   account's own settings, where Settings can change them.
The recovery key isn't offered here but on the first desktop (decisions C8).

Record `phase=configured`.

### 4.7 Phase F: finish (`configured → finalized`, then `done` on the next start)

1. **Straight to the desktop.** Write `/etc/sddm.conf.d/20-flint-autologin.conf` (temp
   file and rename), so the password typed at start-up is the only one asked for.
2. Remove the two setup drop-ins (journald and coredump).
3. **New machine ID.** The one generated on the first start was written under
   the public key: `systemd-id128 new > /etc/machine-id.new`, `chmod 0444`, then
   `mv` it over `/etc/machine-id`. Also delete
   `/var/lib/NetworkManager/secret_key` if it somehow exists; NetworkManager
   didn't run in setup mode. Don't use `uninitialized`: that would trigger
   systemd's first-boot preset handling.
4. **Back to the normal start-up.** Delete `A`, clear `saved_entry` and `next_entry`
   in `grubenv`, then run `update-grub`. The
   default is entry 0, the normal one.
5. Record `phase=finalized`, then `systemctl reboot`.

**First normal start.** Password prompt, then SDDM logs straight into the user's
Plasma desktop. The tour and the Wi-Fi hint run as first-login autostarts.
`flint-handover-finish.service` runs once, conditioned on `phase=finalized`:

1. `userdel flint-setup`, and disable or mask `flint-setupd.service` and
   `flint-setup-ui.service`.
2. Delete `/etc/flint/factory.key` and
   `/etc/dracut.conf.d/90-flint-factory-key.conf`. Rebuild every initramfs
   atomically (as in step 4 of phase A). Check that `lsinitrd` lists no
   `etc/flint/factory.key` in any `/boot/initrd.img-*`. Delete stray
   `/boot/*.bak` and `*.old` (audit 1, I2).
3. If `tail_state` is `unread` or `dirty`, enable `flint-grow.service` (it is
   started in step 5).
4. Record `phase=done`.
5. If step 3 enabled the cleaner, start it. Only now: the cleaner writes to the
   same state file. (`State.set` also locks the file and changes only the given
   fields, so neither can undo what the other wrote. A cleaner that finds
   another phase than `done` ends at once.)

This is housekeeping, not security. Once the slot is gone, the key file is
harmless (audit I1).

### 4.8 Background cleaner (`tail_state=unread` or `dirty`)

`flint-grow.service` runs at the lowest priority on every start until it finishes. To
keep a slow stick usable, it **rests after each write for as long as the write
took** (after each read, half as long), and it waits with writing while the PC runs
on battery, apart from the first 64 MiB of each start. It loops:

1. Read the next 1 GiB beyond the current btrfs size `B`, in 4 MiB pieces, **raw
   from partition 4** (`O_DIRECT`; through the mapper empty space would look like
   random data). A piece of only `0x00` or `0xFF` blocks was never written or is
   erased: it stays untouched, so a new stick isn't worn by a full write. G7's own
   test block at each whole GiB doesn't count.
2. Every other piece, also one that can't be read: write zeros over it through
   `/dev/mapper/MAP` (`O_DIRECT`, `fdatasync`). Through dm-crypt the zeros land on
   the stick as ciphertext, overwriting the old plaintext.
3. Read back 4 random blocks of what was written. They must decrypt to zeros. If
   not, stop: the stick is counterfeit or failing. Notify the user and keep the
   current size.
4. `btrfs filesystem resize <B + 1 GiB> /`, then record `clean_to`.

When it reaches the end: `btrfs filesystem resize max /`, record
`tail_state=clean`, and disable the service.

- **What stays behind:** up to 1 MiB of the stick's old contents after the last
  partition (the gap before the backup partition table), and, on a counterfeit stick,
  everything beyond the image.
- **Interruptions:** each GiB is redone at most once.
- **A new stick** is read once, about 4 MiB are written (the image's own second
  partition table), and it takes about one and a half times as long as reading it:
  a quarter of an hour for 64 GB at 100 MB/s, an hour at 30 MB/s. Until then
  there is less free space than the stick has.
- **What the user sees:** one notification at the start and one at the end, or "This
  stick holds less than it says" if what was written doesn't come back.
- **Free space** is never below the build margin (256 MiB, plus the slack
  inside btrfs's allocated chunks: about 1 GB in all) plus what has been
  cleaned. KDE's own low-space notifier is off (`clock-power-health.md` §4),
  and `flint-health` holds back its low-space notices while the cleaner runs
  (`/var/lib/flint/tail-state` says `unread` or `dirty`); test HO-10 checks that none
  appears.

This overwrites the logical blocks only. Copies the flash controller has
remapped can't be reached by any software (section 9).

---

## 5. State machine: every interruption and what the next start does

"Next start" means the GRUB entry that runs by default. During phases `factory`
to `proof-ok` that is the setup entry (factory key, no prompt). From `proof-ok`
on it is the normal entry (password prompt). In both cases setup mode runs while
`A` exists.

| Interrupted during | On disk at that moment | Next start | Helper does |
|---|---|---|---|
| First start, before any answer | as built | setup entry | wizard from the start |
| A1/A2 (writing locale or keyboard) | maybe partial locale files | setup entry | `phase=factory` or `locale-set`: rewrite both, idempotent |
| A3 steps 1–4 (`preparing`) | maybe a user slot; maybe new IDs, partly written (step 3a); maybe a new initramfs (old one intact thanks to rename) | setup entry; `/boot` is found by its old or new UUID. If step 3a was cut right between the encrypted partition's new ID and the new menu, this start waits in vain and restarts the PC by itself after about 4 minutes; the one after it tries the other ID and works | the password was only in RAM: the wizard asks again. Step 2 removes stale user slots with the factory key, then redoes steps 3–5; step 3a compares each ID with the recorded new one and finishes the writes it finds missing |
| After `proof-pending` was recorded, before `boot-once` ran | the check isn't armed | setup entry (key used) | sees `proof-pending` and that the key was used, records `proof-failed`: "Flint didn't get to check your password. Restart to try again, or choose a different one." |
| Proof boot, at the prompt (pulled, powered off, 3 wrong tries) | `next_entry` already used up by GRUB | setup entry | same as the row above |
| Proof boot, unlocked, before `proof-ok` recorded | same | setup entry | same. The user types the password once more on the next attempt. Harmless |
| P3 (after `proof-ok`, before the default was changed) | factory slot still there | setup entry (key used) | `proof-ok` already holds: redo P3, then continue P4 with the passphrase from the wizard (the keyring doesn't have it because no password was typed) |
| P4 (killing the factory slot) | the LUKS2 header write is atomic (two copies with seqid) | normal entry, password prompt | if `luksDump` shows the factory slot gone, record `factory-slot-removed`; otherwise redo P4. If someone picks the old setup entry, the wrong key file falls back to the password prompt (audit 1, systemd 257; test HO-6) |
| S1/S2, before the re-encryption metadata was written | nothing changed, or a new keyslot not yet bound to any segment (S2's first 2–6 s) | normal entry, password | S3: segment `0`'s digest unchanged and no requirement: kill any unbound keyslot, then start S2 |
| S2 mid-way (pull, power loss, battery, shutdown, restart) | header holds the reencrypt segment and hotzone metadata | normal entry, password; systemd-cryptsetup recovers the hotzone on activation (the journal restores a torn block) | `reencrypt --resume-only`, `interruptions++`, then a scrub in S4 |
| S2 after the progress bar reached 100 % (old keyslots being wiped, last header writes) | requirement still set; old password slot gone or half wiped; no password opens it | normal entry: the initramfs finisher (S3a) completes the header, then the password prompt | S3 finds no requirement and a new segment-`0` digest: record `reencrypted`, run S4 |
| S2 finished, before `reencrypted` recorded | done | normal entry, password | segment `0`'s digest salt differs and no requirement: record `reencrypted`, run S4 |
| S4 scrub | read-mostly | normal entry, password | rerun the scrub |
| G2 (reading) | nothing written | normal entry, password | redo G2 |
| G4 (GPT) | one GPT copy has the old or new layout, both valid | normal entry, password | redo G4 with the recorded GUIDs (idempotent). `/boot` uses `nofail` if its PARTUUID isn't there yet |
| G5/G6/G7 | fstab via rename; resize only changes the in-memory mapping; btrfs resize is transactional | normal entry, password | redo them all. They re-check the sizes |
| Phase C apply | account half made, or files written by rename | normal entry, password | the wizard asks the personal questions again (RAM was lost), then re-applies; a half-made account is removed and made again (§4.6) |
| Phase F, before step 4 | autologin file may exist, `A` still exists | normal entry, password, setup mode | redo F from step 1 |
| Phase F, after step 4 (`A` gone) | `phase=configured` or `finalized` | normal entry, normal desktop | `flint-handover-finish` sees `phase` not `done` and finishes F idempotently, then the housekeeping |
| Housekeeping or cleaner | initramfs written by rename; cleaner progress recorded | normal desktop | rerun |

**Ways setup can stop for good, and what the user is told:**

- **`damaged`:** the scrub after an interruption found uncorrectable errors.
  "Write Flint to the stick again." Nothing personal was on it.
- **Counterfeit stick:** setup completes with about 1 GB free and an
  explanation.
- **Password forgotten during setup, after P4:** the stick has no user data.
  "Write Flint to the stick again."

---

## 6. What the user sees

Plain words, and honest times. The times are W0.3's measurements in QEMU,
throttled to the speeds of real USB flash drives, scaled to the shipped root
of about 6 GB. Real sticks are measured in W5.2.

There are 22 screens with one question or message each. The full texts are in
`packages/flint-firstboot/ui/root/usr/share/flint/setup-ui/Texts.qml`, which is their
source of truth. They follow only what the engine says, so after a crash, a restart
or a power cut the right one comes up.

| Step | Screens | What they say (gist) | Time |
|---|---|---|---|
| Start-up | – | Flint logo, spinner (no password on the very first start) | about 1 min (USB 3), 2–3 min (old PC on USB 2) |
| 1 Language | Language | "Welcome to Flint. Choose your language. Your desktop and apps will use it. These setup screens are in English." | user |
| 2 Country | Country | "Where are you?" It picks the keyboards offered, and later the clock, paper size and number formats | user |
| 3 Keyboard | Which keyboard · Try your keyboard (after the screens restart) | "Type a few letters, numbers and signs. Do the right ones appear?" For Russian and the like: "You'll type your password on the English (US) keyboard. On the desktop, Windows + Space switches between the two." | user |
| 4 Password | Choose a password | "You'll type it every time Flint starts. It locks the whole stick: if you forget it, nobody can get your files back, not even with help. (You can make a recovery key after setup.)" With a strength meter and "Suggest one" (four random words) | user |
| 5 Check | Let's make sure your password works · Getting ready… | "Flint will restart. … If it doesn't work after 3 tries, Flint restarts and brings you back here. Nothing is lost." In a USB 2 port with a USB 3 stick: "Securing it will take about an hour here. In a faster port … it takes 5 to 30 minutes", with **Shut down to move it**. With a USB 2 stick: "about an hour, whichever USB port it's in" | 1–5 min, then a restart |
| – | Start-up | The real password prompt | about 1 min |
| – | *(only if it failed)* Your password didn't work | "This can happen with a typing mistake, with Caps Lock on, with accented letters, or on a different keyboard. Nothing is lost." **Try again** · **Choose a different password** | – |
| 6 Securing, and About you | A line above every question: "Securing your stick", percentage, time left, and "If the stick comes out or the power goes off, nothing is lost". Below it: name · place and clock · dark or light · privacy · "Almost there" | The personal questions, asked while securing runs | table below |
| – | *(only if needed)* Type your password once more · That didn't work | After an interruption, if the engine couldn't take the password over from the start-up prompt; or a failure, with **Try again** | – |
| – | *(only on a fake stick)* This stick holds less than it says | "It says it holds N GB, but it really holds less. … about 1 GB is free for your files." | – |
| 7 The end | All set | "Your stick is secured. Flint will restart into your desktop. From now on, type your password when Flint starts." Nothing happens until the user clicks **Restart into my desktop** | under 1 min, then a restart |
| – | *(only if `damaged`)* Flint has to be put on the stick again | "None of your own files are affected, because there weren't any yet." | – |

**If setup stops before the password was tested** (screens 1–5), the language and
keyboard are kept and the password must be chosen again, because it was only in
memory.

**Accessibility during setup:** text size, high contrast, the screen reader (Ctrl +
Windows + Enter on any screen) and an on-screen keyboard. Zoom and sticky keys are not
offered during setup; the desktop has them.

**The first desktop:** `flint-welcome` shows four cards: Wi-Fi, a recovery key (opens
the Password app), a backup stick (only if Back up Flint is installed) and Help. It
appears at each sign-in until it has been closed once, and stays in the Start menu. It
never appears on a test image. Two notifications frame the background work on the rest
of the stick: "Flint is getting the rest of your stick ready" (on a reused stick "Flint
is cleaning your stick") and "All space is available" (exact texts:
`clock-power-health.md` §4.3).

**Securing time** (journal mode, the shipped root of about 6 GB; W0.3 in QEMU
throttled to measured stick speeds, scaled from its 7.25 GiB test root; the
lower figure is without the test's once-a-second `fsync`, the upper with it):

| Stick and port | Securing | Whole setup, start to desktop |
|---|---|---|
| Good USB 3 flash drive (about 60 MB/s writes) in a USB 3 port | about 4–5 min | about 12–15 min |
| Cheap USB 3 flash drive (12–15 MB/s writes, pauses) in a USB 3 port | 22–28 min | about 30–40 min |
| Cheap flash drive in a USB 2 port (about 5 MB/s writes) | about 1 hour (projected from the first 25 %) | about 1 hour 15 min |

"Whole setup" adds this document's estimates for the other steps. After the
bar reaches 100 % securing still needs 20 s (good stick) to about 2 min (cheap
stick), and 3–4 min on USB 2, to finish (§4.4 S2). No setting tested brings a
cheap stick in a USB 2 port under 30 minutes in journal mode: it writes every
block twice, and 2 × 6 GB at 5 MB/s is 40 minutes of writes alone. That is
why the Check screen offers to move the stick first.

The background cleaner reads 1 GiB of empty space in 10 to 40 s. On a reused stick
it writes 1 GiB in 10 s to 3 min and rests as long again, so it takes from a few minutes up to a day or more of use on a large
slow stick. On a new stick it only reads: about a quarter of an hour for 64 GB at 100 MB/s, an hour at 30 MB/s (§4.8). No one waits for it.

The wizard shows `eta_ms` from `--progress-json` once 2 % is done. Before that
it shows "about 5–30 minutes" (USB 3) or "about an hour" (USB 2 port).

---

## 7. Who runs what: the privileged split

### 7.1 Processes

| Process | Runs as | Started by | Can |
|---|---|---|---|
| `flint-setup-ui.service`: the window manager `kwin_wayland` plus this one program (Python, PySide6/QML); with basic graphics an X server and `kwin_x11` instead (decisions K7) | `flint-setup` (no password, no `sudo`, `HOME=/run/flint-setup` on tmpfs) | `flint-setup.target` | draw the UI; call the helper over D-Bus; power off or restart through logind |
| `flint-setupd.service`, the handover engine and D-Bus API `org.flint.Setup1` | root | `flint-setup.target` at boot (D-Bus `Type=dbus`; it stays D-Bus-activatable), so it reads the keyring cache early (P2) | everything in section 4, using fixed binaries with argument lists and no shell |
| `flint-handover-finish.service`, `flint-grow.service` | root | the normal boot, conditioned on the state | the housekeeping in 4.7 and the cleaner in 4.8 |

**The screens' unit** takes the first text console (tty1) from the start-up picture,
signs `flint-setup` in through its own PAM file, and starts `flint-setup-session`,
which runs KDE's window manager with nothing but the setup program in it. A frozen
start-up picture is killed first, because it could hold tty1 (decision D9). Its session
is of the class **`greeter`**, like a sign-in screen's, not `user`: with `user`, a quick
restart of the screens can fail with "already occupied". It restarts after a crash, and
comes back at the right screen. Language and keyboard come from `/run/flint-setup.env`,
written by the engine.

There is no plasmashell, KRunner or file dialog, and the wizard has no "Open
with". Text sign-in on the other consoles is switched off during setup, and nobody
could sign in there anyway: root is locked, and the setup user has no password.

**The engine's unit** (`flint-setupd.service`) runs only while `A` exists, waits for
`/boot`, needs `KeyringMode=shared` (P2), never writes a core dump, and restarts after a
failure.

The engine also calls `prctl(PR_SET_DUMPABLE, 0)`, keeps the passphrase in a
`bytearray` that it overwrites after use, and never logs it.

**`flint-setup.target`:** `Requires=basic.target`, `Wants=flint-setupd.service
flint-setup-ui.service flint-unplugd.service`, `AllowIsolate=yes`. It pulls in
nothing network-related.

**Generator** `/usr/lib/systemd/system-generators/flint-setup-generator`:

```sh
#!/bin/sh
[ -e /var/lib/flint/handover/active ] || exit 0
ln -sf /usr/lib/systemd/system/flint-setup.target "$2/default.target"   # $2 = early dir
```

Test HO-12 checks that the early-dir `default.target` overrides `systemctl
set-default graphical.target`. If it doesn't, add `systemd.unit=flint-setup.target`
to both GRUB entries during setup instead, and keep the generator as a guard
that refuses `graphical.target` while `A` exists.

**D-Bus policy** (`/usr/share/dbus-1/system.d/org.flint.Setup1.conf`): root may
own the name; root and `flint-setup` may send to it; the default context is
denied. The engine also checks every caller with `GetConnectionUnixUser`. It
refuses everything when `phase=done` or `A` is missing. After housekeeping the
setup user no longer exists and the services are masked.

### 7.2 The engine's interface (`org.flint.Setup1`, object `/org/flint/Setup1`)

**Source of truth:** the file
`packages/flint-firstboot/root/usr/share/dbus-1/interfaces/org.flint.Setup1.xml`. The
engine loads it when it starts, and it describes every call, error and phase. In short:

| Method | Allowed in phase | What it starts | Messages if that fails |
|---|---|---|---|
| `SetLocale(s)` | `factory`, `locale-set` | job `locale` | `locale` |
| `SetKeyboard(s layouts, s variants)`, up to 4, separated by commas | same | job `keyboard`; the screens restart if it changed | `keyboard` |
| `PrepareCheck(ay password)` | `locale-set`, `preparing`, `proof-failed` | job `check`: phase A, then a restart | `keys`, `start-files`, `start-entry` |
| `RetryCheck()` | `proof-failed` | job `retry`, then a restart | `start-entry` |
| `SupplyPassphrase(ay)` | only while `NeedsPassphrase` | job `passphrase` | `wrong` |
| `SetPersonal(a{sv})` | `proof-ok` to `grown` | nothing; kept in memory | – |
| `Finish()` | `grown`, `configured`, `finalized` | job `finish`: phases C and F, then a restart | `account`, `finish` |
| `Retry()` | `proof-ok` to `reencrypted` | job `secure`, from where it stopped | `secure`, `grow`, `boot-partition`, `damaged` |
| `PowerOff()`, `Restart()` | any | – | – |

- `SetPersonal` needs `full_name`, `user_name`, `timezone` and `look`; `country`,
  `formats` and `formats_time` are optional, and so are the accessibility choices:
  `text_size` (`normal`, `large`, `largest`) and the yes/no answers `high_contrast`,
  `screen_reader` and `touch_keyboard`. Password strength is the screens' job.
- Every method answers at once; the work goes on as a job, one at a time, and ends with
  one `JobFinished(job, ok, message)`. Any job can also fail with `failed`.
- Errors (`org.flint.Setup1.Error.…`): `NotAllowed`, `WrongPhase`, `Busy`, `BadValue`,
  `NotReady`, `Failed`. Messages are fixed IDs; the screens hold the texts.

| Property | Type | Meaning |
|---|---|---|
| `Phase` | `s` | the current phase (§4.0) |
| `UnlockedBy` | `s` | `key` (the factory key) or `password` |
| `Job`, `LastProgress` | `s`, `(sdx)` | the running job; its newest stage, fraction and seconds left |
| `NeedsPassphrase` | `b` | the engine waits for `SupplyPassphrase` |
| `PersonalGiven` | `b` | `SetPersonal` was accepted since the last start |
| `Error` | `s` | why the engine's own work stopped: `secure`, `grow`, `boot-partition`, or empty |
| `Interruptions` | `u` | how often securing was taken up again |
| `TailState`, `DiskSize` | `s`, `t` | §4.0; the size the stick claims, in bytes |
| `SlowPort`, `SlowStick` | `b` | USB 2 speed now; the stick knows nothing faster |
| `Locale`, `Keyboard`, `BootKeyboard` | `s` | what was chosen, and the keyboard the start-up prompt will use |

**Signals:** `PhaseChanged(s)` (may skip quick phases), `Progress(s stage, d fraction,
x eta_seconds)` with −1 for unknown, and `JobFinished(s job, b ok, s message)`.

**Order of calls:** `SetLocale` → `SetKeyboard` → check the password with
`password_rules.py` for `BootKeyboard` → `PrepareCheck` → (restart, prompt) → the engine
secures and grows by itself while the screens collect `SetPersonal` → `Finish` →
(restart, desktop). On every connection the screens read all properties first. A crash
of the screens never stops the engine, and the engine resets the count of failed starts
(`updates-and-recovery.md` §7.3) as soon as the screens call it. The engine always works
on its own stick's `/boot` (found with `own-disk`), even when another stick's `/boot`
was mounted.

### 7.3 Removing the dev-only pieces

- Everything that belongs only to test images is listed by name in `build.sh`
  (`DEV_ONLY_HOOKS`, `DEV_ONLY_OVERLAY`) and left out unless `FLINT_DEV=1`.
- A dev build also:
  - keeps `rd.luks.key=` in `20-flint-root.cfg` (it auto-unlocks, as today);
  - writes `phase=done` and no `A` (so no setup mode);
  - shows a "development build" notice, and its image is called `flint-DEV-…`.
- Root is locked in every build.
- Release-build assertions are listed in section 8.1.

### 7.4 What this design needs from the password design

| # | Interface | Used in |
|---|---|---|
| PW-1 | **A verified passphrase is supplied here:** the password page hands `PrepareCheck` a passphrase that is confirmed and meets the strength policy. The handover never judges strength. | A3 |
| PW-2 | **Key stretching:** `/usr/lib/flint/luks-params` (variable `FLINT_PBKDF_ARGS`, password design §6) holds the one set of fixed argon2id values. The handover passes it to `luksAddKey` and `reencrypt` and checks it with `luksDump`. | A3, S2, S4 |
| PW-3 | **Start-up keyboard:** `boot-keyboard set <layout> <variant>` (password design §4.2, §12.2) writes everything the initramfs and the kernel command line need so the prompt uses that layout. | A1/A2, A3 step 4 |
| PW-6 | **Failure guidance text** for "Your password didn't work" (layouts, accents). | P |
| Shared | **Boot prompt behaviour:** this design puts `rd.shell=0 rd.emergency=reboot` on the permanent command line (3 wrong tries, then restart). The password design uses the same after setup. | P, every boot |

---

## 8. What changes in the build, the initramfs and the packages

### 8.1 `build.sh`

**1. Shrink the root partition after copying the system in** (after GRUB is
installed, before the final unmount). The man page warns that `reencrypt
--device-size` is destructive, so the partition itself must be small. The setting is
`ROOT_FREE`: 256 MiB in a release, 3 GiB in a test image (which is never grown, so it
needs room to work in). `IMAGE_SIZE` is only the working size before shrinking (11 GiB,
12 GiB for a test image).

Why 256 MiB and not more: every megabyte of the shipped root is written twice
during securing, on a flash drive at 5–15 MB/s. W0.3 projected 22–28 min on a
cheap USB 3 stick with 256 MiB against 25–31 min with 1 GiB (about 11 % less;
6.0 GB against 6.7 GB). Nothing needs the larger margin before phase G grows
the root: before then setup writes only the locale, the state file and the
keymap configuration (the initramfs goes to `/boot`), and the space reserve
(`clock-power-health.md` §4) is created only when more than 4 GiB is free.
Two places live with the smaller margin: a counterfeit stick (not grown)
keeps about 1 GB free instead of about 1.9 GB, and every stick reaches its
first desktop with about 1 GB free until the cleaner's first steps (§4.8),
so `flint-health` holds back its low-space notices while
`tail_state` is `unread` or `dirty`.

`build.sh` shrinks btrfs to what is allocated plus `ROOT_FREE`, rounded up to 256 MiB,
then ends partition 4 there, cuts the file off and writes the backup partition table at
the new end.

Check that `P4_END + 1` is a multiple of 8. Partition 4 is named "Flint": the
start-up prompt shows systemd's sentence, and the partition name is how it
names Flint (`password-and-unlock.md` §11.1).

**2. Kernel command line.** `20-flint-root.cfg` loses `rd.luks.key=` and gains
`rd.shell=0 rd.emergency=reboot`:

```
GRUB_CMDLINE_LINUX="rd.luks.uuid=$LUKS_UUID rd.luks.options=$LUKS_UUID=discard,tries=0 rd.shell=0 rd.emergency=reboot systemd.gpt_auto=0 rd.lvm=0 rd.md=0 rd.dm=0"
```

**3. Setup state** (not in a package, so a package upgrade can never re-arm
setup):

`phase=factory`, `factory_slot=0`, the marker `A`, the two setup drop-ins from section
4.1, and the system user `flint-setup` (no password, not in `sudo`). After `update-grub`:
`saved_entry=flint-setup`, and a check that `grub.cfg` contains that entry.

**4. `FLINT_DEV=1`** (section 7.3).

**5. Release assertions**, which fail the build unless `FLINT_DEV=1`:

- no `flint` account and no `/home/*`;
- none of the test-only files;
- the setup screens (`flint-setup-ui.service`) are there;
- root locked (`passwd -S root` shows `L`);
- `flint-setup` exists, is not in `sudo` and has no password;
- `S` says `phase=factory` and `A` exists;
- no `/var/lib/systemd/random-seed`, `/var/lib/systemd/credential.secret` or
  `/var/lib/NetworkManager/secret_key`;
- `/etc/machine-id` is empty;
- no `/etc/cryptsetup-keys.d/` (systemd-cryptsetup tries automatic key files
  there, which would defeat the proof boot);
- `luksDump` shows exactly one keyslot.

### 8.2 dracut (`overlay/etc/dracut.conf.d/`)

- `90-flint-factory-key.conf` becomes conditional, so a stray conffile can't add
  the key back after housekeeping (audit M1). dracut confs are sourced as shell:

  ```sh
  if [ -e /etc/flint/factory.key ]; then install_items+=" /etc/flint/factory.key "; fi
  ```
- `hooks/90-initramfs.sh` checks that the factory key is in a release image's initramfs
  (the setup entry needs it).
- The keymap files come from the password design (PW-3). Its
  `91-flint-unlock.conf` omits Debian's `console-setup` dracut module (W0.2).
- `91flint-unlock` installs `systemd-cryptsetup@.service.d/flint-failure.conf`
  with `[Unit] FailureAction=reboot` in the initramfs, so a check start
  restarts within seconds of the third wrong password. Without it, dracut
  waits `rd.retry` (180 s) first (W0.2 Q2).
- `95flint-luks-finish` (from `flint-firstboot`; removed with the factory key
  by the housekeeping, §4.7): installs a small copy of `python3`,
  `/usr/lib/flint/luks-finish` and `flint-luks-finish.service`
  (`DefaultDependencies=no`; `After=` and `Requires=` the root partition's
  device unit; `Before=cryptsetup-pre.target`; `WantedBy=sysinit.target`).
  The initramfs can't see the setup marker `A` before the root is unlocked, so
  the arming happens at build time instead: the module's dracut `check()`
  includes it only while `A` exists, and the housekeeping's initramfs rebuild
  (§4.7) drops it. The finisher's own refusal of every other state keeps it
  safe on any start in between. See §4.4 S3a. W0.3's prototype module
  (`95hxfinish`) did not grow the initramfs measurably (139 MB before, 136 MB
  after).
- Nothing else changes. `crypt`, `systemd-cryptsetup`, `plymouth` and `btrfs`
  are already listed. `rd.emergency` is handled by dracut's existing
  `dracut-emergency` and needs `rd.shell=0` (`dracut.cmdline(7)`).

### 8.3 GRUB

- The setup and proof entries come from `/etc/grub.d/05_flint` in `flint-boot`
  (`updates-and-recovery.md` §7.3 lists every Flint entry): "Flint – first-time setup"
  (`--id flint-setup`) while the phase is `factory` to `proof-ok`, and "Check the
  password" (`--id flint-proof`) while it is `proof-pending`.
- The normal `10_linux` entry is the final entry (the proof uses `flint-proof`). It is
  the first entry, so it is the default once `saved_entry` is cleared. W0.2 confirmed that
  Debian's `00_header` spends the one-time entry (`set next_entry=; save_env`)
  before booting it, so a failed or power-cut proof can't repeat.
- During setup the GRUB menu shows two entries. Picking the normal one early is
  harmless: before the user slot exists it can't be unlocked (the prompt repeats
  because of `tries=0`; power off, and setup comes back), and after it exists
  it counts as a proof.

### 8.4 Packages

- **`flint-firstboot`** (`packages/flint-firstboot/`) holds the engine (`flint-setupd`,
  `setup_steps.py`, `setup_state.py`), the screens (its `ui/` folder), the housekeeping
  (`handover-finish`), the cleaner (`stick-grow`), `capacity-probe`, the header repair
  (`luks-finish` with its dracut module), the generator, and the D-Bus files. It creates
  no state, and its package scripts never touch `S` or `A`.
- **`flint-welcome`** is the first-desktop tour, a separate package.
- A build hook fails the build if a program the engine needs (`sgdisk`, `keyctl` and
  others) is missing.
- `graphical.target` stays the default; the generator overrides it during setup.

### 8.5 SDDM and the session

- Release images have no SDDM autologin until phase F writes
  `20-flint-autologin.conf`. During setup SDDM never starts, because it isn't in
  `flint-setup.target`.
- The KWallet note in SPEC "Apps" stays valid. The wallet is created at the first
  real login, under the new key.

### 8.6 Identities (decision 5)

What changes per stick: in phase A, before the proof boot, the LUKS UUID and
the `/boot` ext4 UUID (A3 step 3a); in phase G the GPT disk GUID and the four
partition GUIDs (G4). fstab finds `/boot` and `/boot/efi` by PARTUUID.

| ID | Changed? | Why |
|---|---|---|
| LUKS UUID | yes, A3 step 3a | the initramfs unlocks `rd.luks.uuid`; with two sticks from one image it may prompt for, or open, the other stick (W0.3: 0 of 6 clean starts of two finished sticks) |
| ext4 `/boot` UUID | yes, A3 step 3a | the EFI stub finds `/boot` with `search --fs-uuid`, which takes the first match, not the disk GRUB started from; GRUB loaded the other stick's kernel and initramfs in 2 of the 3 shared-ID starts that came up |
| GPT disk and partition GUIDs | yes, G4 | fstab finds `/boot` and the ESP by them |
| FAT serial | no | nothing looks it up once fstab uses PARTUUID |
| btrfs fsid | no | Linux 6.12 mounts a second btrfs with the same fsid under a temporary fsid (W0.3: both written and scrubbed clean); spares made by Back up Flint get new ones anyway |

Remaining risk: two *fresh* sticks plugged in together at the first start may
mix (W0.3: one start mounted the other stick's `/boot`). A3 step 3a therefore
works on the disk that holds the unlocked root, never on what a UUID or the
mounted `/boot` points to. The help page still says "start with one Flint
stick plugged in".

---

## 9. The security argument

**Threat model** (SPEC): a lost or stolen stick, or a copy of it. The attacker
has the public image, so they know the factory volume key `VK0`. They may image
the stick at any moment, and with lab tools may read old flash pages the
controller has remapped. Out of scope: evil maid (tampering with `/boot`), and
live-RAM or cold-boot attacks.

**What an attacker with `VK0` gets from a copy taken at each moment.** The last
column is what chip-off of remapped pages can add at that moment.

| Moment | Logical copy of the stick | Extra from flash remnants |
|---|---|---|
| Image or fresh stick | the public OS, which is everything there is | old plaintext from the stick's previous life, outside the image |
| After phase A | + language and keyboard; + a user keyslot wrapping `VK0` with the password, offering offline guessing at argon2id cost | same |
| Proof boot (slot killed) | same, minus the factory slot | old headers, holding the factory slot (`VK0`: public anyway) |
| During re-encryption | the region already done is under `VK1`, which only the password slot unwraps; the rest is public OS bytes and system noise under `VK0` | old `VK0` copies of OS blocks: public |
| After securing | everything under `VK1`. Personal data appears only now. | `VK0` OS blocks; old header versions holding only `VK0` slots; nothing personal |
| After setup | same; the account, Wi-Fi, browser data and files exist only under `VK1` | same |
| After the cleaner (reused stick) | old plaintext overwritten logically with `VK1` ciphertext | remapped copies of the old plaintext may survive. No software can reach them. |

Re-encryption rewrites every logical block (W0.3 item 4: 0 of 1,900,544
data blocks unchanged, no old key material in the header), but a USB flash
drive writes each block to a fresh flash page, so ciphertext under `VK0` can
survive in remapped pages that no software can reach. Only the image and the
language and keyboard choice can be there, because nothing personal is
written before `reencrypted` (rule 1, §4.6). That rule, not the overwrite, is
what protects the user.

**Why each piece holds:**

- **`VK1` is never wrapped by anything public.** The factory slot is gone before
  re-encryption starts (P4 before S2). cryptsetup then creates exactly one new
  keyslot, from the single active passphrase. `VK1` is generated with
  `--use-random` on the user's PC. It exists unwrapped only in kernel memory
  (dm-crypt and the kernel keyring), never on disk.
- **No personal data ever exists under `VK0`.** By rule 1, the password is never
  written. The account hash, the name, the time zone, the look, Wi-Fi and the
  machine ID (regenerated) are all written after `reencrypted`. Logs are
  volatile and core dumps are off until then. NetworkManager isn't running, so
  there are no DHCP leases and no `secret_key`. Flash remnants can't leak what
  was never written. Overwriting can't be relied on, and this design doesn't
  need it.
- **Old keyslots and headers in remnants:**
  - Factory slot: wraps `VK0`, which is public. No loss.
  - The proof-time user slot wrapping `VK0`: an attacker can test password
    guesses against it, at the same pinned argon2id cost as against the live
    slot. That gives them nothing they didn't already have.
  - The header backup (decision 6) and later password changes: an old header
    plus an old password unwraps `VK1` (`cryptsetup-luksHeaderBackup(8)`
    warning). That is inherent to slot-only password changes. The password
    design (security-sol D4) owns "compromised password, so rotate the volume
    key".
- **Torn writes during re-encryption** are restored by journal mode (W0.3,
  8 of 8 simulated tears). Any damage that still happens hits OS blocks, never
  user data, because there is none yet. S4's scrub detects it, and the fix is
  to write the stick again.
- **Remaining leaks, accepted and documented:**
  - Discard shows which blocks are used (audit 1 I1, security-sol L2). Most USB
    sticks ignore discard.
  - The kernel version, labels, LUKS parameters and the boot keymap are readable
    on `/boot` (audit 1 I2).
  - Two sticks from one build share their btrfs fsid (8.6); the LUKS and
    `/boot` IDs are the stick's own after phase A.
  - Remapped flash copies of a reused stick's old files may survive.

  **Advice in SPEC:** use a new stick if its earlier contents were sensitive.

**Compared with the old spec:** before, Wi-Fi PSKs, the account hash, cookies and
documents could sit under `VK0` indefinitely, because nothing resumed the
re-encryption and nothing kept writes away from the unconverted region. Now
there's nothing personal to find under `VK0`, at any moment, in any copy.

---

## 10. Test plan (QEMU, nothing on host disks)

Checks 11–19 in `tools/test/checks/` are written for these and have not run. Not
written: HO-15 (planting forbidden things in a release build; `build.sh` refuses them,
but nothing proves it), torn writes in the new checks (W0.3 covered them), and HO-1 on
real sticks (W5.2).

**Setup for all tests:**

- `tools/run-vm.sh` with the stick as `-device usb-storage` on a throwaway copy
  or `qcow2` overlay, in all three modes (`uefi-sb`, `uefi`, `bios`) unless a
  test says otherwise.
- Slow sticks are simulated as W0.3 does, with the `flash-*` profiles in
  `tools/exp/handover/env.sh`: `flash-good` (150/60 MB/s), `flash-cheap`
  (90/12 MB/s, all I/O stops 2 s every 30 s) and `flash-cheap-usb2`
  (25/5 MB/s, 4 s stops). Each also charges every write at least one 128 KiB
  write, which gives the slow small-write rates of real flash drives.
- Rare events are forced, not waited for: power cuts on the N-th write into a
  byte range (W0.3's `hctl.py killwhen`), torn blocks written by the harness,
  injected crashes. No artificial CPU or disk load on the build PC.
- Keys are typed with QMP `send-key` (scancodes, so the guest layout applies).
- "Pull" means QMP `device_del` of the stick. "Power cut" means QMP `quit`.
- Every test ends with the **leak check** (HO-0) on the final disk file.

| # | Test | Steps | Pass when |
|---|---|---|---|
| HO-0 | Nothing personal under the public key | From the pristine image, get `VK0` with `cryptsetup luksDump --dump-volume-key --key-file config/factory.key`. On the tested disk file, map the old root range with `dmsetup create` (crypt target, `aes-xts-plain64`, `VK0`, 4 KiB sectors, offset 16 MiB), then search it and the raw file for: the password, the user name, the full name, a canary file `CANARY-<random>` written on the desktop, and the time zone string. Also take a `qemu-img` snapshot at every phase boundary and search each one. | no hit anywhere, in any snapshot, except the language/keyboard strings before `reencrypted` |
| HO-1 | Times | Run the whole setup at the 3 `flash-*` profiles in journal mode, then on 3 real flash drives (good USB 3, cheap USB 3, a cheap stick in a USB 2 port; W5.2). Record the times of re-encryption, the time after 100 %, initramfs preparation and each boot, and the `fsync` latency during S2. | numbers recorded and section 6 updated |
| HO-2 | Interrupt everywhere | 25 runs. In each, power-cut or pull at a random moment, including at least once inside every row of section 5. Restart and finish setup. | setup always completes or ends in `damaged` with "Flint has to be put on the stick again". Never a stick that neither unlocks nor reaches setup. `btrfs scrub` clean at the end except in `damaged` runs |
| HO-3 | Torn re-encryption | In journal mode: 10 power cuts during S2, each with a simulated torn write as W0.3 does (`t-syn.sh`: the first 4 KiB block of the cut write keeps half its new bytes); compare that block's plaintext after recovery, because scrub only sees blocks btrfs uses. Then 10 restarts (`systemctl reboot`) during S2: W0.3 saw one shutdown hang for over 5 minutes (checksum mode) in 3, followed by one refused correct password; its cause is unknown. Keep a console log of each restart. Then cuts on the 1st, 3rd and 6th header-area write after 100 % (the finisher, S3a). | every torn block restored; every restart reaches the firmware within 60 s and the next start unlocks with the password (at most one retype); every post-100 % cut finishes by itself after the password. Report any `damaged` |
| HO-4 | GRUB one-time boot and IDs | After A3: `grub-editenv list` shows `next_entry`. The proof boot clears it (check from setup mode after a forced fail). The IDs `flint-setup` and `flint-proof` match `grub.cfg`. `05_flint`'s setup entry matches `10_linux`'s lines apart from the command line. | in all 3 modes, including Secure Boot (signed GRUB writes `grubenv` on ext4) |
| HO-5 | 3 wrong passwords | On the proof boot, type a wrong password 3 times. | the password box is still there after the 2nd wrong one; after the 3rd the PC restarts by itself within 15 s (`tries=4` + `FailureAction=reboot`), lands in setup, and shows "Your password didn't work". "Try again" with the right password proceeds. Prototype passed in W0.2 |
| HO-6 | Key file no longer matches a slot | After P4, choose the old setup entry by hand (if a test build keeps it). | the Plymouth prompt appears (systemd-cryptsetup falls back) and the password works |
| HO-7 | Keyring cache | On the proof boot, check `keyctl show @u` as root from the engine (debug build) and time the gap from unlock to `flint-setupd` start. Repeat with the first try wrong and the second right. | the cache is read with `KeyringMode=shared`; the wrong entry is skipped; the fallback prompt appears when the cache is gone (simulate by waiting out the 150 s expiry, not with `keyctl clear`). W0.2 measured the read with `shared`, 2.5 min lifetime, newest entry last |
| HO-18 | Missing proof entry | Arm `boot-once flint-proof` with `05_flint`'s output removed from `grub.cfg`. | `boot-once` regenerates `grub.cfg` and the proof entry boots; with `05_flint` broken so it never emits the id, `boot-once` refuses and setup shows an error instead of restarting (W0.2 Q7.2) |
| HO-8 | Grow on an in-use disk | Run G4 on a 32 GiB, a 64 GiB and a 256 GiB virtual stick. Check the exit codes of `sgdisk` and `partx`, `lsblk` sizes, `cryptsetup status` and `btrfs filesystem show`. Power-cut between every command, 5 runs. | sizes are right after every resume; the backup GPT is at the end (`sgdisk -v`); 4 KiB alignment holds |
| HO-9 | Writing to the mapping while mounted | `grep BLK_DEV_WRITE_MOUNTED /boot/config-*` on the image, then run the G7 sentinel test. | `=y`, and the test passes. If `=n`: switch the cleaner to a fill file with a reserve and redesign 4.8 |
| HO-10 | Reused stick | Prefill a 32 GiB raw file with a text pattern, `dd` the image over its start, and run setup. Check KDE's low-space notifier threshold. | `tail_state=dirty`; the cleaner finishes; `grep -c PATTERN` on the raw file returns 0; free space grows; no low-space warning. A zero-filled file gives `unread`, next to no writes and the whole size after one read; one old file between the samples is found and wiped (check 13) |
| HO-11 | Kiosk | Boot the setup. Try Alt+Tab, Alt+F2, Meta, Ctrl+Alt+T, Ctrl+Alt+F2 to F6 (login with any name), and killing the wizard (it must restart and resume). | no shell, no other app, no login; the wizard resumes at the right screen |
| HO-12 | Setup-mode generator | With `A` present, boot the normal entry. | whatever `systemctl get-default` says, the running target is `flint-setup.target`, and `NetworkManager` and `sddm` are inactive. Without `A`, `graphical.target` |
| HO-13 | Counterfeit stick | Give QEMU a `dmsetup` device that wraps (a 16 GiB loop file mapped 4 times as a 64 GiB linear table), one that wraps at a modulus that is not a multiple of 256 MiB (12 GiB + 100 MiB shown as 64 GiB), then one whose tail drops writes (a dm `zero` target for the upper part), and a genuine 64 GiB control. | G2 detects both wrapping fakes; G7 detects the third; the size isn't grown and "This stick holds less than it says" is shown; the image region is unharmed (HO-0 and scrub pass); the control grows |
| HO-14 | Keyboard at the proof | With the password design's PW-K1 matrix (fr, de, ru, tr layouts, accented and Cyrillic passwords), run proof boots. | the proof passes when the password design says it should, and fails safely ("Your password didn't work", nothing lost) otherwise |
| HO-15 | Release assertions | Build with and without `FLINT_DEV=1`. Then plant each forbidden item (dev user, autologin conf, random seed) and rebuild. | the release build fails on each planted item; the dev build boots to the desktop as today |
| HO-16 | Final state | After setup: run `luksDump`, `lsinitrd` on all images, `grubenv`, check that `flint-setup` and `A` are gone, `cat /etc/machine-id`, `ls /var/lib/systemd/coredump`, `journalctl --list-boots`. | one keyslot with the pinned argon2id parameters; no factory key in any initramfs; no setup entry; a new machine ID different from the setup-time one; no core dumps; no persistent journal from before `reencrypted` |
| HO-17 | Two sticks from one image (added in reconciliation, decisions B10) | Make two finished sticks from the same image (handover done on both, different passwords). Attach both, start from the first: the prompt must unlock the first stick with its password, and `/`, `/boot` and the ESP must all be the first stick's (`findmnt`, `own-disk`). Repeat with the order swapped in the firmware. Then two *fresh* sticks: run setup on one with the other attached. Also cut power inside A3 step 3a, between each of its writes, and run the BIOS path. | the first stick's password unlocks it, and `/`, `/boot` and the ESP are all the first stick's, in both firmware orders and in BIOS mode; with two fresh sticks `/`, `/boot` and the ESP are one stick's; every cut inside step 3a either finishes on the next start or leaves a stick that a rewrite fixes, with nothing personal on it |

---

## 11. SPEC.md

`SPEC.md` "First setup (the 'handover')" is the plain-language summary of this
document. Any change here that a user would notice (screens, times, what is
written when) is made there too, in the same commit.

---

## 12. What was checked, and what still needs a test

**Checked against the Debian 13 man pages** (WSL `Debian` distro: cryptsetup
2.7.5, systemd 257.13, btrfs-progs 6.14, gdisk 1.0.10, util-linux 2.41.5):

| Man page | Facts used |
|---|---|
| `cryptsetup-reencrypt(8)` | online vs offline selection; resume with `--resume-only`; automatic recovery on activation; `--key-file` single-slot rule; `--key-slot` removes other slots at the end; `--resilience` checksum, journal and none, including "requires that the device sector write is atomic"; `--progress-json` fields; PBKDF options apply to the new keyslot; `--device-size` is destructive; SIGTERM is safe; encrypt mode = "the whole device must be treated as unencrypted" |
| `cryptsetup-luksAddKey(8)` | `--key-file` is the existing passphrase; `--new-keyfile -` reads stdin; `--new-key-slot` |
| `cryptsetup-luksKillSlot(8)` | needs a remaining passphrase unless `-q`; stdin implies batch mode |
| `cryptsetup-resize(8)` | needs a token or a passphrase |
| `cryptsetup-luksHeaderBackup(8)` | old backup plus old passphrase still decrypts; flash may keep sectors |
| `cryptsetup-luksUUID(8)` | can set a new UUID (A3 step 3a) |
| `cryptsetup-luksDump(8)` | `--dump-json-metadata`, `--dump-volume-key` |
| `systemd-ask-password(1)` | key name in root's kernel keyring, 2.5 min timeout, NUL-separated list |
| `systemd.exec(5)` | `KeyringMode=` private, shared and inherit |
| `btrfs-filesystem(8)` | resize to a size, or `max` |
| `btrfstune(8)` | `-m`/`-u` need the filesystem unmounted (not used) |
| `sgdisk(8)` | `-e`, `-I`, `-u`, `-U`, `-G` |
| `partx(8)` | `-u` |

**Checked upstream:**

- [systemd-cryptsetup(8), Debian trixie](https://manpages.debian.org/trixie/systemd-cryptsetup/systemd-cryptsetup.8.en.html):
  the order of unlock methods; automatic key files in `/etc/cryptsetup-keys.d/`.
- [crypttab(5), systemd 257](https://www.freedesktop.org/software/systemd/man/257/crypttab.html):
  `password-cache=` defaults to yes with a 2.5 min timeout; `tries=` defaults to 3.
- [pam_systemd_loadkey(8)](https://www.man7.org/linux/man-pages/man8/pam_systemd_loadkey.8.html)
  and [Red Hat bug 2150649](https://bugzilla.redhat.com/show_bug.cgi?id=2150649):
  the `cryptsetup` keyring entry is consumed after boot, and wrong attempts can
  stay in it.
- [dracut.cmdline(7)](https://man.archlinux.org/man/dracut.cmdline.7.raw) and
  [Red Hat bug 1359144](https://bugzilla.redhat.com/show_bug.cgi?id=1359144):
  `rd.emergency=` works only together with `rd.shell=0`.
- [Debian linux `block/Kconfig`](https://sources.debian.org/src/linux/6.19.6-2/block/Kconfig):
  `BLK_DEV_WRITE_MOUNTED` defaults to `y`. That was the 6.19 source; trixie's
  6.12 is to be confirmed in HO-9.
- From audit 1 (source-level): systemd 257's systemd-cryptsetup falls back to
  the password prompt when the key file doesn't match.

**Needs a test (the exact test is in section 10):**

| Question | Test |
|---|---|
| Re-encryption times on real flash drives, and the cause of the hung restart during S2 | HO-1 (real sticks in W5.2), HO-3 |
| GRUB clears `next_entry` under Secure Boot and BIOS, and the exact `10_linux` entry ID | HO-4 |
| Time from the 3rd wrong password to the restart (W0.2: ~8 s with the drop-in) | HO-5 |
| Key-file-to-prompt fallback | HO-6 |
| The keyring cache reaches the engine with `KeyringMode=shared` | HO-7 |
| `sgdisk` exit code when the table reread fails, and `partx -u` on the mounted root partition | HO-8 |
| The G7 sentinel test on the shipped kernel (`BLK_DEV_WRITE_MOUNTED=y` on 6.12 confirmed by W0.3) | HO-9 |
| KDE's free-space notifier threshold | HO-10 |
| `kwin_wayland` kiosk flags and the PAM and logind session from a system unit | HO-11 |
| The early-dir `default.target` override | HO-12 |
| Counterfeit-stick detection | HO-13 |
| The keyboard layout at Plymouth (password design T2) | HO-14 |

## 13. A later candidate: encrypt at first setup instead of re-encrypting

**Not part of this version** (decisions B15). Today the image ships encrypted with a
public key and setup encrypts everything again under a secret one, writing every block
twice. The alternative ships the system **unencrypted** and encrypts it once, in place,
at the first start (`cryptsetup reencrypt --encrypt --reduce-device-size 32M`; each
block moves 32 MiB to make room for the header, hence the name *datashift*).

**What experiment W0.8 showed** (`tools/exp/datashift/RESULTS.md`, virtual machine,
2026-12-11; it was stopped early, with four of its five questions answered):

| Question | Answer |
|---|---|
| Does it work on the real image, at the first start? | Yes |
| Is it safe when the power goes? | Yes, **with two repair steps of our own**. 284 simulated cut points (141 of them with a half-written block) all came back identical. Half-written blocks are as safe as in today's mode |
| What are the two steps? | (1) The header is written before its keyslot is complete, for about 30–75 ms; a saved copy written first fixes it. (2) After the last block there is a window of 0.3–3 s in which cryptsetup can never resume; a small program that needs no key finishes the job. The second is like today's S3a |
| What else is gained? | No public key exists at any time, and the stick's encryption ID is its own from the start |
| How long does it take? | **Not measured.** One write per block instead of two, so about half of today's securing time and wear is expected |

**What it would cost:** 5 to 7 days of a builder's work and medium risk. Phases A and S,
the factory image and the start-up entries change, and a third kind of start (plain,
half encrypted, encrypted) must be tested in all three firmware modes. The first key on
the stick must then be the user's own password, so the encryption starts when the
password check does. The download gets only 14–16 % smaller (about 4.2–4.3 GB).

**When to look at it again:** after this version works, if W5.2 shows that securing
takes too long on the sticks people really buy.
