# First-boot encryption handover (milestone 4)

> **Status:** design, 2026-12-10, updated 2026-12-11 with W0.3's results.
> Nothing here is built yet. `SPEC.md` "First setup" summarises it
> ([section 11](#11-specmd)).
> **Inputs:** SPEC.md and the code on `m2-integration` (`fb89e05`), audit
> findings `4-unbuilt-design.md` C1, C2, M1, M6, I1–I4, L1, L3;
> `security-sol.md` D1, D3, L2; `1-encryption-boot.md` M3, L1, I1, I2, I4 and its
> "Outside my area" note. The sister document `docs/design/password-and-unlock.md`
> (password strength, boot keyboard layout, PBKDF cost, change password, recovery
> key) is referred to as **the password design**. Section 7.4 gives the interface
> this design needs from it.

> **Reconciled 2026-12-11.** Where this document and `docs/decisions.md`
> differ, `decisions.md` wins; the edits below are already applied in the text.
> This document **owns** the handover state machine, the setup kiosk and
> `flint-setupd`, the setup screens and their order (decisions B1–B11), the
> grow step, the counterfeit check and the background cleaner. It **uses**,
> without redefining: the start-up menu entries, one-time starts and
> `install-bootloader` (owned by `updates-and-recovery.md` §5, §7, package
> `flint-boot`); keyslot roles, `keyslots.json`, the LUKS lock, the boot
> keyboard, the shared PBKDF file and the proof contract (owned by
> `password-and-unlock.md` §4, §6, §8.3, §12); the header copy (owned by
> `backup.md` §14 and `clock-power-health.md` §5); notices (`flint-health`,
> `clock-power-health.md` §4). Changes made in reconciliation:
>
> 1. **Decision 6 is reversed** (decisions C9): no header copy on `/boot`.
>    Phase C step 5 is removed; Back up Flint keeps the only copy, inside
>    the spare's encrypted space.
> 2. **Recovery key** is offered on the first desktop, not in phase C
>    (decisions C8); `SetPersonal` has no recovery field, interface PW-4 moves
>    to the welcome tour, PW-5 is withdrawn.
> 3. **Screens** follow decisions B2: language → country and keyboard →
>    password → check → securing with "About you" (name, time zone
>    pre-selected from the country, look, privacy summary) → finishing.
> 4. **Wrong password:** `tries=0` is permanent (`rd.luks.options`), together
>    with `rd.shell=0 rd.emergency=reboot`. Only the proof start, the
>    dedicated entry `flint-proof` with `flint.proof=handover` and `tries=4`
>    (3 typed attempts, W0.2), restarts after 3 wrong tries (decisions C5, D4). `05_flint_setup` is folded into
>    `/etc/grub.d/05_flint` in `flint-boot`, which emits both `flint-setup`
>    and `flint-proof`; phase A runs `boot-once flint-proof`, the checked
>    `grub-reboot` wrapper (decisions D3).
> 5. **Keyslots:** factory key in slot 0, password added with
>    `--new-key-slot 1`. After re-encryption the surviving slot is read from
>    `luksDump` and written to `keyslots.json`; nothing later assumes a slot
>    number (decisions C6). *(Changed after W0.2:)* nobody unlinks the
>    keyring entry; its 2.5-minute expiry clears it (decisions C13).
> 6. **Key stretching:** `` from `/usr/lib/flint/luks-params`.
> 7. **Sizes:** `/boot` is 2 GiB (`updates-and-recovery.md` §4.1); the
>    shipped image is about 8.7 GB (decisions D6).
> 8. **After the ID change** the ESP and BIOS code are rewritten with
>    `install-bootloader --self --force`, never with `grub-install`.
> 9. **Identity:** decision 5 is extended by HO-17 (W0.3): the LUKS and
>    `/boot` IDs also change, in phase A (§8.6, decisions B10).
> 10. Paths are `/usr/lib/flint` (packaging rule); tests H0–H16 are now
>     HO-0–HO-16.
>
> **W0.2 results applied (2026-12-11)** (`tools/exp/boot-unlock/RESULTS.md`,
> proven in QEMU):
>
> 1. **Proof entry:** `tries=4`, not `tries=3`. systemd-cryptsetup's retry of
>    the cached password uses one try, so `tries=N` gives N−1 typed attempts.
> 2. **Restart after the third wrong password:** `91flint-unlock` installs
>    `systemd-cryptsetup@.service.d/flint-failure.conf` (`FailureAction=reboot`)
>    in the initramfs. Without it dracut first waits `rd.retry` (180 s, measured
>    ~200 s). With it the PC restarts within seconds (HO-5 now expects 15 s).
> 3. **Arming the proof:** `/usr/lib/flint/boot-once flint-proof` checks that
>    `grub.cfg` contains `--id flint-proof` (running `update-grub` once if
>    not) and refuses to restart otherwise. A plain `grub-reboot` with a
>    missing id silently boots the default, which here is the setup entry: the
>    proof would be reported as failed with no prompt ever shown.
> 4. **Keyring:** `KeyringMode=shared` is required (the default denies the
>    read even to root); P2 no longer unlinks the entry.
> 5. **Keyboard at the proof** comes from `91flint-unlock` with Debian's
>    `console-setup` dracut module omitted (`password-and-unlock.md` §4.3);
>    without that omission every non-US proof would fail.
> 6. **Proven in the prototype (W0.2 Q4):** the proof via the one-shot entry,
>    detection from `/proc/cmdline` plus the keyring, safe return on failure
>    with all slots and data intact, P4's `luksKillSlot` refusing a wrong
>    passphrase from stdin or an fd, and HO-6 (a stale key file falls back to
>    the prompt).
>
> **W0.3 results are in the text** (`tools/exp/handover/RESULTS.md`, QEMU,
> 2026-12-11): journal resilience (§4.4 S2), the key-less finisher for a cut
> after the data pass (S3a, §8.2), the S1/S3 rule for a cut in S2's first
> seconds, per-stick LUKS and `/boot` IDs in phase A (A3 step 3a, §8.6), the
> stride capacity probe (G2), measured times and the USB 2 notice (§6), the
> keyring read at service start (P2), the surviving slot's number and priority
> (S4), and a 256 MiB margin on the shipped root (§8.1). What changed and why
> is in `docs/decisions.md` B7, B9, B10 and R2.

---

## Decisions for the owner

Each has a recommendation. Everything else in this document follows from the
audits and doesn't need your input.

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
   New sticks are detected and skip this.
5. **Each stick gets its own IDs during setup.** The encryption (LUKS) and
   `/boot` IDs change in phase A, before the password check and before anything
   personal exists; the partition IDs change in the grow step, and `/boot` and
   the ESP are then found by them. Without this, two sticks made from the same
   image and plugged in together at start-up mixed or failed to start in 6 of 6
   tries (W0.3). The btrfs ID stays as built (section 8.6).
6. ~~Keep a copy of the encryption header on the stick's `/boot`.~~
   **Reversed in reconciliation** (decisions C9): a plaintext copy keeps old
   password slots attackable after a password change. The only copy lives
   inside a backup stick's encrypted space (`backup.md` §14).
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
   with no networking. The wizard asks for **language, keyboard and the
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
   encryption mapping to fill the stick. The filesystem grows at once on a new
   stick. On a reused stick it grows step by step behind a background wipe of the
   old contents.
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
  path for both plaintext and LUKS roots. Its gains are a smaller download and,
  possibly, one write per block instead of journal mode's two: section 13
  weighs it as a proposal.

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
| `tail_state` | `blank`, `dirty`, `clean` or `counterfeit` |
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
- The GRUB setup entry as default:
  - `GRUB_DEFAULT=saved` in `/etc/default/grub.d/30-flint-setup.cfg`;
  - `grub-editenv /boot/grub/grubenv set saved_entry=flint-setup`.
- The kernel command line in `20-flint-root.cfg` **without** `rd.luks.key=`. Only
  the setup entry adds it (section 8.3).
- A `flint-setup` system user (`useradd --system --no-create-home --shell
  /usr/sbin/nologin flint-setup`, no password, not in `sudo`).
- Setup-time drop-ins:
  - `/etc/systemd/journald.conf.d/50-flint-setup.conf` (`Storage=volatile`)
  - `/etc/systemd/coredump.conf.d/50-flint-setup.conf` (`Storage=none`)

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

It records `S: phase=locale-set locale=… kbd_layout=… kbd_variant=…`. The kiosk
restarts itself (about 2 s) so the new language and keyboard layout apply to the
whole UI.

**The USB port.** When setup mode starts, the helper reads the stick's link
speed from `/sys/bus/usb/devices/<dev>/speed`, where `<dev>` is the USB device
above the root's disk. `480` means a USB 2 port; USB 3 ports report 5000 or
more. It publishes the answer as the property `SlowPort` (§7.2). The Check
screen (section 6, screen 4) then shows the USB 2 notice before the user
presses **Restart now**, when moving the stick costs nothing but a restart.
*(Proposal from W0.3, not yet tested.)*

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
    in this order:
    1. write the ESP's `EFI/BOOT/grub.cfg` stub to search the new `/boot`
       UUID and fall back to the old one (`search --fs-uuid --set=root NEW ||
       search --fs-uuid --set=root OLD`), temp file and rename;
    2. `tune2fs -U NEW` on the unmounted `/boot`;
    3. `cryptsetup luksUUID --uuid NEW P4`, then rewrite `rd.luks.uuid` and
       `search --fs-uuid` in `/boot/grub/grub.cfg` (temp file and rename);
    4. rewrite `/etc/default/grub.d/20-flint-root.cfg`;
    5. `install-bootloader --self --force` (the BIOS core embeds the `/boot`
       UUID).

    The initramfs takes the LUKS UUID from the command line, so it needs no
    change for this. The proof boot then proves the new IDs. Nothing personal
    exists yet: a crash between step 3's two writes costs at most a rewrite of
    the stick. This step runs here, before S2, because `luksUUID` writes the
    LUKS2 header that S2 holds, and before anything else writes to `/boot` or
    the ESP, so those writes go to this stick. W0.3 proved the step itself
    (4 of 4 clean starts next to another stick, both firmware orders); its own
    crash windows and the BIOS path are tested in HO-17.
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
  and the wizard shows the failure screen (section 6, screen 5).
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

**P3.** Record `phase=proof-ok`. Then make the normal entry the default:
`grub-set-default "gnulinux-simple-…"` (through `flint-boot`'s wrapper). From here on, an interruption brings the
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
- Take a logind inhibitor lock for `sleep:idle:handle-lid-switch` (shutdown stays
  allowed, because SIGTERM is safe, per I3).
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
dropped keyslot areas. It needs no key and refuses every other state (no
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
uncorrectable errors, record `phase=damaged` and show screen 8 ("write Flint to
the stick again"). There is no user data yet, so nothing is lost.

Record `phase=reencrypted`. Release the inhibitor.

### 4.5 Phase G: grow (`reencrypted → grown`)

All of this runs while the passphrase is still in memory.
`cryptsetup resize` needs it (`cryptsetup-resize(8)`: it tries a token, and
"only if it failed, it'd ask for a passphrase").

**G1. Pick and check the disk** (rule 7). `lsblk -ndo TRAN DISK` must be `usb`
or `mmc`. The `MAJ:MIN` of `findmnt -no SOURCE /boot` must equal `DISK`
partition 3, and of `/boot/efi` partition 2. `P4` must be partition 4. Otherwise
stop with an internal error and don't grow.

**G2. Read-only capacity check and blank check** (helper code, `O_DIRECT` reads
of 4 KiB, on the raw disk). Let `E` be the current end of partition 4.

- **Wrap check (stride probe).** Hash every 512-byte sector of three 16 MiB
  reference windows: the start of the disk (PMBR and GPT), the start of P4
  (the LUKS2 header) and P4 + 16 MiB (the first ciphertext). Then read 4 KiB
  every 16 MiB from `E` to the disk end (the same reads as the blank check)
  and look each 512-byte sector up in those hashes. A hit means the stick
  wraps around: it's counterfeit. Because the stride equals the window size,
  every wrap period puts at least one sample inside each window, whatever the
  modulus. A read error counts the same. (W0.3: it caught a 12 GiB + 100 MiB
  wrap that a check at 256 MiB boundaries missed, and whose G7 sentinels then
  destroyed the root; 1.6–3.7 s on a 64 GiB fake.)
- **Blank check.** Read one block every 16 MiB from `E` to the end. If every
  block is all `0x00` or all `0xFF`, record `tail_state=blank`. Otherwise
  `dirty`. A 128 GB stick needs about 7,600 reads, 10–20 s on USB 2; the wrap
  check uses the same reads.
- **If counterfeit:** record `tail_state=counterfeit`, skip G3 to G6, and keep
  the current size (about 1 GB free, the shipped margin plus the slack inside
  btrfs's allocated chunks). Show screen 9.

**G3. New IDs** (decision 5). Choose `guid_disk` and `guid_p1` … `guid_p4` once
(random UUIDs) and record them in `S`.

**G4. Rewrite the GPT** (`sgdisk(8)`). Read the start of partition 4 with
`sgdisk -i 4 DISK`. Then:

```
sgdisk --move-second-header DISK
sgdisk --align-end --delete=4 --new=4:<start>:0 --typecode=4:8309 \
       --change-name=4:"Flint root" \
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
record `counterfeit` and show screen 9. Writes through `/dev/mapper` while btrfs
is mounted are allowed: `CONFIG_BLK_DEV_WRITE_MOUNTED=y` on trixie's 6.12
kernel (W0.3). G7 is what catches a stick whose upper part reads as zeros and
drops writes; G2 has already excluded wrapping, so its writes land beyond the
image (W0.3 item 6).

- `tail_state=blank`: `btrfs filesystem resize max /`.
- `tail_state=dirty`: leave btrfs as it is. The background cleaner (section 4.8)
  grows it step by step.

Record `phase=grown`.

### 4.6 Phase C: personal settings, applied under the new key (`grown → configured`)

The wizard has collected these during phase S, in memory only (decision 3):

- full name and user name;
- time zone;
- light or dark look;
- privacy summary (read only).

`ApplyPersonal` is refused until `phase ≥ grown`. Then the helper does the
following, each step idempotent:

1. **Account.** Create it, or update it if it already exists:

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
   `flint-look` from it in the user's session.
4. *(Removed in reconciliation: the recovery key is offered on the first
   desktop, decisions C8, and there is no header copy on `/boot`, decisions C9.)*

Record `phase=configured`.

### 4.7 Phase F: finish (`configured → finalized`, then `done` on the next start)

1. **Autologin.** Write `/etc/sddm.conf.d/20-flint-autologin.conf` (temp file
   and rename):

   ```
   [Autologin]
   User=<user>
   Session=plasma
   ```
2. Remove the two setup drop-ins (journald and coredump).
3. **New machine ID.** The one generated on the first start was written under
   the public key: `systemd-id128 new > /etc/machine-id.new`, `chmod 0444`, then
   `mv` it over `/etc/machine-id`. Also delete
   `/var/lib/NetworkManager/secret_key` if it somehow exists; NetworkManager
   didn't run in setup mode. Don't use `uninitialized`: that would trigger
   systemd's first-boot preset handling.
4. **Back to the normal start-up.** Delete `A` and
   `/etc/default/grub.d/30-flint-setup.cfg`. Run `grub-editenv
   /boot/grub/grubenv unset saved_entry next_entry`, then `update-grub`. The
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
3. If `tail_state=dirty`, enable `flint-grow.service`.
4. Record `phase=done`.

This is housekeeping, not security. Once the slot is gone, the key file is
harmless (audit I1).

### 4.8 Background cleaner (only for reused sticks, `tail_state=dirty`)

`flint-grow.service` runs with `IOSchedulingClass=idle` and `Nice=19`. It starts
on every boot until it finishes, and loops:

1. Write zeros through `/dev/mapper/MAP` over the next 1 GiB beyond the current
   btrfs size `B` (`O_DIRECT`, 4 MiB blocks, `fdatasync`). Through dm-crypt the
   zeros land on the stick as ciphertext, overwriting the old plaintext.
2. Read back 4 random blocks of that GiB. They must decrypt to zeros. If not,
   stop: the stick is counterfeit or failing. Notify the user and keep the
   current size.
3. `btrfs filesystem resize <B + 1 GiB> /`, then record `clean_to`.

When it reaches the end: `btrfs filesystem resize max /`, record
`tail_state=clean`, and disable the service.

- **Interruptions:** each GiB is redone at most once.
- **What the user sees:** one notification at the start ("Flint is clearing
  leftovers from this stick's earlier use. Free space grows as it goes.") and one
  at the end.
- **Free space** is never below the build margin (256 MiB, plus the slack
  inside btrfs's allocated chunks: about 1 GB in all) plus what has been
  cleaned. KDE's own low-space notifier is off (`clock-power-health.md` §4),
  and `flint-health` holds back its low-space notices while
  `tail_state=dirty`; test HO-10 checks that none appears.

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
| A3 steps 1–4 (`preparing`) | maybe a user slot; maybe new IDs, partly written (step 3a); maybe a new initramfs (old one intact thanks to rename) | setup entry; if step 3a was cut between its writes, the stub falls back to the old `/boot` UUID, and a stick whose LUKS UUID no longer matches `grub.cfg` waits at start-up: power off and write Flint to the stick again (nothing personal exists) | the password was only in RAM: the wizard asks again. Step 2 removes stale user slots with the factory key, then redoes steps 3–5; step 3a compares each ID with the recorded new one and finishes the writes it finds missing |
| After `proof-pending` was recorded, before `boot-once` ran | the check isn't armed | setup entry (key used) | sees `proof-pending` and that the key was used, records `proof-failed`: "Flint didn't get to check your password. Restart to try again, or choose a different one." |
| Proof boot, at the prompt (pulled, powered off, 3 wrong tries) | `next_entry` already used up by GRUB | setup entry | same as the row above |
| Proof boot, unlocked, before `proof-ok` recorded | same | setup entry | same. The user types the password once more on the next attempt. Harmless |
| P3 (after `proof-ok`, before `grub-set-default` finished) | factory slot still there | setup entry (key used) | `proof-ok` already holds: redo P3, then continue P4 with the passphrase from the wizard (the keyring doesn't have it because no password was typed) |
| P4 (killing the factory slot) | the LUKS2 header write is atomic (two copies with seqid) | normal entry, password prompt | if `luksDump` shows the factory slot gone, record `factory-slot-removed`; otherwise redo P4. If someone picks the old setup entry, the wrong key file falls back to the password prompt (audit 1, systemd 257; test HO-6) |
| S1/S2, before the re-encryption metadata was written | nothing changed, or a new keyslot not yet bound to any segment (S2's first 2–6 s) | normal entry, password | S3: segment `0`'s digest unchanged and no requirement: kill any unbound keyslot, then start S2 |
| S2 mid-way (pull, power loss, battery, shutdown, restart) | header holds the reencrypt segment and hotzone metadata | normal entry, password; systemd-cryptsetup recovers the hotzone on activation (the journal restores a torn block) | `reencrypt --resume-only`, `interruptions++`, then a scrub in S4 |
| S2 after the progress bar reached 100 % (old keyslots being wiped, last header writes) | requirement still set; old password slot gone or half wiped; no password opens it | normal entry: the initramfs finisher (S3a) completes the header, then the password prompt | S3 finds no requirement and a new segment-`0` digest: record `reencrypted`, run S4 |
| S2 finished, before `reencrypted` recorded | done | normal entry, password | segment `0`'s digest salt differs and no requirement: record `reencrypted`, run S4 |
| S4 scrub | read-mostly | normal entry, password | rerun the scrub |
| G2 (reading) | nothing written | normal entry, password | redo G2 |
| G4 (GPT) | one GPT copy has the old or new layout, both valid | normal entry, password | redo G4 with the recorded GUIDs (idempotent). `/boot` uses `nofail` if its PARTUUID isn't there yet |
| G5/G6/G7 | fstab via rename; resize only changes the in-memory mapping; btrfs resize is transactional | normal entry, password | redo them all. They re-check the sizes |
| Phase C apply | account half made, or files written by rename | normal entry, password | the wizard asks the personal questions again (RAM was lost), then re-applies (`useradd` becomes `usermod`) |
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

| # | Screen | Words (gist) | Time |
|---|---|---|---|
| 0 | Start-up | Flint logo, spinner (no password on the very first start) | about 1 min (USB 3), 2–3 min (old PC on USB 2) |
| 1 | Welcome: language | "Welcome to Flint. Choose your language." | user |
| 2 | Country and keyboard | "Where are you? Choose your keyboard and try typing here." The country pre-selects formats, paper size and the time zone; the start-up keyboard (first Latin layout) is named on screen (languages research §7, password design §4). | user |
| 3 | Password | Owned by the password design. Includes "you'll type this every time Flint starts". | user |
| 4 | Check | "Let's make sure your password works. Flint will restart. When it starts again, type your password on the start-up screen. If it doesn't work after 3 tries, Flint restarts and brings you back here, and nothing is lost." Button: **Restart now**. Then "Getting ready…". **Only when the stick is in a USB 2 port** (`SlowPort`, §4.2), before the button: "This stick is plugged into a slow USB port. Securing it will take about an hour here. In a faster port (usually blue inside, or marked SS) it takes 5–30 minutes. To move it, shut down with the button below, plug the stick into another port, and start Flint again; or just continue here." Buttons: **Shut down to move it**, **Continue here**. Shutting down keeps the language and keyboard; the password is asked again after the move, because it was only in memory. | 1–4 min, then a restart |
| — | Start-up | Password box (the real one) | about 1 min |
| 5 | *(only if the check failed)* | "Your password didn't work on the start-up screen. This sometimes happens with accented letters or a different keyboard layout. Nothing is lost." Buttons: **Try again**, **Choose a different password**. | — |
| 6 | Securing | A progress bar across the top: "Securing your stick: 43 %, about 12 minutes left." Body: "Keep the stick plugged in and your laptop charging. If the stick comes out or the power goes off, nothing is lost: Flint carries on where it stopped the next time it starts. Meanwhile, tell Flint about you:" then name, time zone, look (live preview drawn inside the wizard), and a one-page privacy summary. When the answers are done and securing isn't: "Almost there: about N minutes left." From 100 % until securing really ends: "Finishing securing…" (S2, Progress). The screens respond more slowly than usual while this runs, especially on a cheap stick. | see table below |
| 6b | *(after an interruption)* | Start-up password box, then "Carrying on securing your stick: 61 %." If interrupted: "Checking the stick…" | +1–6 min for the check |
| 7 | Finishing | "Setting things up…", then "All set. Flint will restart into your desktop. From now on, type your password when Flint starts." | under 1 min, then a restart |
| — | Start-up | Password box, then the desktop. First-login tour, including "Connect to Wi-Fi: click the network icon at the bottom right", the optional recovery key (password design §10) and the Help page. | about 1 min |
| 8 | *(only if `damaged`)* | "Flint's system files were damaged when the stick lost power during setup. Your password and personal files aren't affected, because none were saved yet. Please write Flint to the stick again." | — |
| 9 | *(only if counterfeit)* | "This stick says it holds N GB but really holds less. Flint will work, but only with the space it already has (about 1 GB free). A genuine stick from a known brand is worth it." | — |
| — | Desktop notifications *(reused sticks only)* | "Flint is clearing leftovers from this stick's earlier use. Free space grows as it goes." / "Done: all space is available." | background |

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
why the Check screen offers to move the stick first (screen 4).

The background cleaner (reused sticks only) takes 1 GiB per 10 s to 3 min, so
from a few minutes up to several hours on a large slow stick. No one waits for
it.

The wizard shows `eta_ms` from `--progress-json` once 2 % is done. Before that
it shows "about 5–30 minutes" (USB 3) or "about an hour" (USB 2 port).

---

## 7. Who runs what: the privileged split

### 7.1 Processes

| Process | Runs as | Started by | Can |
|---|---|---|---|
| `flint-setup-ui.service`: `kwin_wayland` kiosk plus the Flint Welcome wizard (Python, PySide6/QML) | `flint-setup` (no password, no `sudo`, `HOME=/run/flint-setup` on tmpfs) | `flint-setup.target` | draw the UI; call the helper over D-Bus; power off or restart through logind |
| `flint-setupd.service`, the handover engine and D-Bus API `org.flint.Setup1` | root | `flint-setup.target` at boot (D-Bus `Type=dbus`; it stays D-Bus-activatable), so it reads the keyring cache early (P2) | everything in section 4, using fixed binaries with argument lists and no shell |
| `flint-handover-finish.service`, `flint-grow.service` | root | the normal boot, conditioned on the state | the housekeeping in 4.7 and the cleaner in 4.8 |

**Kiosk unit** (sketch; the exact flags need test HO-11):

```ini
[Unit]
After=systemd-user-sessions.service flint-setupd.service
Conflicts=getty@tty1.service
[Service]
User=flint-setup
PAMName=flint-setup           # /etc/pam.d/flint-setup: pam_permit account, pam_unix + pam_systemd session
TTYPath=/dev/tty1
StandardInput=tty-fail
UtmpIdentifier=tty1
RuntimeDirectory=flint-setup
Environment=HOME=/run/flint-setup XDG_SESSION_TYPE=wayland XDG_SESSION_CLASS=user
EnvironmentFile=-/run/flint-setup.env   # XKB_DEFAULT_LAYOUT/VARIANT, LANG: written by the helper after A1/A2
ExecStartPre=+/usr/bin/plymouth quit --retain-splash
ExecStartPre=+-/usr/bin/pkill -KILL -x plymouthd   # a frozen splash must not hold tty1 (W1.8, decision D9)
ExecStart=/usr/bin/dbus-run-session -- /usr/bin/kwin_wayland --no-lockscreen \
          --no-global-shortcuts --exit-with-session=/usr/lib/flint/flint-setup-ui
Restart=always
RestartSec=1
LimitCORE=0
```

There is no plasmashell, KRunner or file dialog, and the wizard has no "Open
with". The wizard reads the phase from the helper when it starts, so a crash or
restart resumes at the right screen. The VTs have nobody to log in as: root is
locked, and the setup user has no password.

**Engine unit:**

```ini
[Unit]
ConditionPathExists=/var/lib/flint/handover/active
[Service]
Type=dbus
BusName=org.flint.Setup1
ExecStart=/usr/lib/flint/flint-setupd
KeyringMode=shared
LimitCORE=0
Restart=on-failure
```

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

### 7.2 The helper's interface (`org.flint.Setup1`, object `/org/flint/Setup1`)

**Properties:**

| Property | Type | Meaning |
|---|---|---|
| `Phase` | `s` | the current phase |
| `UnlockedBy` | `s` | `key` or `password`, from `/proc/cmdline` |
| `Interruptions` | `u` | how often re-encryption was resumed |
| `NeedsPassphrase` | `b` | the engine is waiting for `SupplyPassphrase` |
| `SlowPort` | `b` | the stick's USB link runs at 480 Mbit/s (a USB 2 port), §4.2 |
| `TailState` | `s` | `blank`, `dirty`, `clean` or `counterfeit` |
| `Error` | `s` | the last error, empty if none |

**Methods.** Each is refused outside the phases listed.

| Method | Allowed in phase | Validation and effect |
|---|---|---|
| `SetLocale(s locale)` | `factory`, `locale-set` | `locale` must be in `/usr/share/i18n/SUPPORTED` |
| `SetKeyboard(s layout, s variant)` | same | must be in `/usr/share/X11/xkb/rules/evdev.lst`. Also writes `/run/flint-setup.env` and restarts the kiosk |
| `PrepareCheck(ay passphrase)` | `locale-set`, `preparing`, `proof-failed` | 1–512 bytes, valid UTF-8, no NUL, CR or LF. Strength is the password design's job, already checked by its page. Runs A3 steps 1–5 asynchronously and signals `JobFinished`. The last step reboots |
| `RetryCheck()` | `proof-failed` | re-arms with `boot-once flint-proof` and reboots (the slot is kept) |
| `SupplyPassphrase(ay)` | when `NeedsPassphrase` | tested against the user slot. Wrong: `JobFinished(false, "wrong")` |
| `SetPersonal(a{sv})` | any phase from `proof-ok` | keys: `full_name` (1–64 chars, no control characters, `:` or `,`); `user_name` (`^[a-z][a-z0-9-]{0,30}$`, not an existing account, not reserved); `timezone` (from `timedatectl list-timezones`); `look` (`light` or `dark`); `recovery_key` (`b`). Kept in RAM only |
| `Finish()` | `grown`, `configured`, `finalized` | runs phases C and F with the stored answers, then reboots |

**Signals:** `PhaseChanged(s)`, `Progress(s stage, d fraction, x eta_seconds)`,
`JobFinished(s job, b ok, s message_id)`. The message IDs are translated by the
wizard; the engine never sends display text.

The engine starts S, G and C on its own as soon as the passphrase is available.
The wizard only shows progress. A wizard crash therefore never stops the
handover.

### 7.3 Removing the dev-only pieces

- Move `hooks/50-dev-user.sh` to `dev/hooks/50-dev-user.sh` and
  `overlay/etc/sddm.conf.d/zz-flint-dev-autologin.conf` to `dev/overlay/…`.
  `build.sh` applies `dev/` only when `FLINT_DEV=1`.
- A dev build also:
  - keeps `rd.luks.key=` in `20-flint-root.cfg` (it auto-unlocks, as today);
  - writes `phase=done` and no `A` (so no setup mode);
  - adds a "DEV BUILD" watermark (Plymouth text) and the image name suffix
    `-dev`.
- Move `passwd -l root` out of the dev hook into `hooks/10-system.sh`, so root is
  locked in every build.
- Release-build assertions are listed in section 8.1.

### 7.4 What this design needs from the password design

| # | Interface | Used in |
|---|---|---|
| PW-1 | **A verified passphrase is supplied here:** the password page hands `PrepareCheck` a passphrase that is confirmed and meets the strength policy. The handover never judges strength. | A3 |
| PW-2 | *(Reconciled: the file is `/usr/lib/flint/luks-params`, variable `FLINT_PBKDF_ARGS`, password design §6.)* **`$PBKDF`:** one place (for example `/usr/share/flint/luks-pbkdf` holding the argument list) with fixed argon2id memory, parallel and iteration values. The handover passes it to `luksAddKey` and `reencrypt` and checks it with `luksDump`. | A3, S2, S4 |
| PW-3 | *(Reconciled: the command is `boot-keyboard set <layout> <variant>`, password design §4.2 and §12.2.)* **Boot keymap hook:** a root command `flint-boot-keymap apply <layout> <variant>` that writes everything the initramfs and kernel command line need so Plymouth (and the console fallback) use that layout. The handover calls it before rebuilding the initramfs and running `update-grub`, and checks the files it lists with `lsinitrd`. | A1/A2, A3 step 4 |
| PW-4 | *(Moved to the first desktop, decisions C8.)* **Recovery key:** `flint-recovery-key enroll`, passphrase on stdin, key on stdout. It must only be called once `phase ≥ reencrypted` (I2). | C step 4 |
| PW-5 | *(Withdrawn, decisions C9.)* **Header backup:** Change password must refresh `/boot/flint/luks-header.img` (decision 6) and, with it, any recovery-key slot story. | after setup |
| PW-6 | **Failure guidance text** for screen 5 (layouts, accents). | P |
| Shared | **Boot prompt behaviour:** this design puts `rd.shell=0 rd.emergency=reboot` on the permanent command line (3 wrong tries, then restart). The password design should confirm that's the behaviour it wants after setup too. | P, every boot |

---

## 8. What changes in the build, the initramfs and the packages

### 8.1 `build.sh`

**1. Shrink the root partition after copying the system in** (after GRUB is
installed, before the final unmount). The man page warns that `reencrypt
--device-size` is destructive, so the partition itself must be small. Add the
setting `ROOT_FREE=${ROOT_FREE:-256M}`.

Why 256 MiB and not more: every megabyte of the shipped root is written twice
during securing, on a flash drive at 5–15 MB/s. W0.3 projected 22–28 min on a
cheap USB 3 stick with 256 MiB against 25–31 min with 1 GiB (about 11 % less;
6.0 GB against 6.7 GB). Nothing needs the larger margin before phase G grows
the root: before then setup writes only the locale, the state file and the
keymap configuration (the initramfs goes to `/boot`), and the space reserve
(`clock-power-health.md` §4) is created only when more than 4 GiB is free.
Two places live with the smaller margin: a counterfeit stick (not grown)
keeps about 1 GB free instead of about 1.9 GB, and a reused stick reaches its
first desktop with about 1 GB free until the cleaner's first steps (§4.8),
so `flint-health` holds back its low-space notices while
`tail_state=dirty`.

```sh
btrfs filesystem sync "$MNT"
ALLOC=$(btrfs filesystem usage -b "$MNT" | awk '/Device allocated:/{print $3}')
TARGET=$(( (ALLOC + $(numfmt --from=iec "$ROOT_FREE") + 268435455) / 268435456 * 268435456 ))
btrfs filesystem resize "$TARGET" "$MNT"     # relocates any chunks above TARGET
# ... unmount everything, cryptsetup close (as now) ...
P4_START=$(sgdisk -i 4 "$IMG" | awk '/First sector/{print $3}')
P4_GUID=$(sgdisk -i 4 "$IMG" | awk '/Partition unique GUID/{print $4}')
P4_END=$(( P4_START + (TARGET + 16*1024*1024) / 512 - 1 ))   # + LUKS2 header (16 MiB offset)
sgdisk --delete=4 --new=4:"$P4_START":"$P4_END" --typecode=4:8309 \
       --change-name=4:"Flint" --partition-guid=4:"$P4_GUID" "$IMG"
truncate -s $(( (P4_END + 1) * 512 + 1024*1024 )) "$IMG"
sgdisk --move-second-header "$IMG" && sgdisk --verify "$IMG"
```

Check that `P4_END + 1` is a multiple of 8. Size, `IMAGE_SIZE` and the log
message become "built at 11G, shipped at N". Partition 4 is named "Flint": the
start-up prompt shows systemd's sentence, and the partition name is how it
names Flint (`password-and-unlock.md` §11.1).

**2. Kernel command line.** `20-flint-root.cfg` loses `rd.luks.key=` and gains
`rd.shell=0 rd.emergency=reboot`:

```
GRUB_CMDLINE_LINUX="rd.luks.uuid=$LUKS_UUID rd.luks.options=$LUKS_UUID=discard,tries=0 rd.shell=0 rd.emergency=reboot systemd.gpt_auto=0 rd.lvm=0 rd.md=0 rd.dm=0"
```

**3. Setup state** (not in a package, so a package upgrade can never re-arm
setup):

```sh
install -d -m 0700 "$ROOTFS/var/lib/flint/handover"
printf 'phase=factory\nfactory_slot=0\ninterruptions=0\n' > "$ROOTFS/var/lib/flint/handover/state"
: > "$ROOTFS/var/lib/flint/handover/active"
printf 'GRUB_DEFAULT=saved\n' > "$ROOTFS/etc/default/grub.d/30-flint-setup.cfg"
in_chroot "$ROOTFS" useradd --system --no-create-home --shell /usr/sbin/nologin flint-setup
```

Plus the two setup drop-ins from section 4.1. After `update-grub` in step 4:
`grub-editenv /boot/grub/grubenv set saved_entry=flint-setup`, and check that
`grub.cfg` contains `--id flint-setup`.

**4. `FLINT_DEV=1`** (section 7.3).

**5. Release assertions**, which fail the build unless `FLINT_DEV=1`:

- no `flint` account and no `/home/*`;
- no `zz-flint-dev-autologin.conf`;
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
- `hooks/90-initramfs.sh` keeps its "key is present" check for release builds
  (the setup entry needs it).
- The keymap files come from the password design (PW-3). Its
  `91-flint-unlock.conf` omits Debian's `console-setup` dracut module, and
  `install_items+=" /etc/default/keyboard "` is removed from `10-flint.conf`
  (task W2.6; W0.2).
- `91flint-unlock` installs `systemd-cryptsetup@.service.d/flint-failure.conf`
  with `[Unit] FailureAction=reboot` in the initramfs, so a check start
  restarts within seconds of the third wrong password. Without it, dracut
  waits `rd.retry` (180 s) first (W0.2 Q2).
- `95flint-luks-finish` (from `flint-firstboot`; removed with the factory key
  by the housekeeping, §4.7): installs `python3` (or a small C helper),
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

- **Reconciled:** the script is `/etc/grub.d/05_flint` in `flint-boot`
  (`updates-and-recovery.md` §7.3 lists every Flint entry). It emits
  "Flint – first-time setup" (`--id flint-setup`) and, while the phase is
  `proof-pending`, "Check the password" (`--id flint-proof`: the normal command
  line with `tries=0` replaced by `tries=4`, plus `flint.proof=handover`). The
  setup entry is emitted only while the phase is one
  of `factory`, `locale-set`, `preparing`, `proof-pending`, `proof-failed` or
  `proof-ok`. Its command line is the normal one plus
  `rd.luks.key=U=/etc/flint/factory.key flint.setup=factory`. Sketch (to be
  checked against `10_linux`'s output in test HO-4):

  ```sh
  #!/bin/sh
  set -e
  STATE=/var/lib/flint/handover/state
  [ -r "$STATE" ] || exit 0
  case "$(sed -n 's/^phase=//p' "$STATE")" in
    factory|locale-set|preparing|proof-pending|proof-failed|proof-ok) ;;
    *) exit 0 ;;
  esac
  . "${pkgdatadir:-/usr/share/grub}/grub-mkconfig_lib"
  linux=$(version_find_latest /boot/vmlinuz-*); ver=${linux#/boot/vmlinuz-}
  U=$(printf '%s\n' "$GRUB_CMDLINE_LINUX" | sed -n 's/.*rd\.luks\.uuid=\([^ ]*\).*/\1/p')
  echo "menuentry 'Flint – first-time setup' --id flint-setup {"
  echo "	load_video"; echo "	insmod gzio"; echo "	set gfxpayload=keep"
  prepare_grub_to_access_device "$(grub-probe --target=device /boot)" | sed 's/^/	/'
  echo "	linux /vmlinuz-$ver root=UUID=$(grub-probe --target=fs_uuid /) ro rootflags=subvol=@ $GRUB_CMDLINE_LINUX rd.luks.key=$U=/etc/flint/factory.key flint.setup=factory $GRUB_CMDLINE_LINUX_DEFAULT"
  echo "	initrd /initrd.img-$ver"
  echo "}"
  ```
- The normal `10_linux` entry is the final entry (the proof uses `flint-proof`). Its ID
  `gnulinux-simple-<root fs UUID>` is used with `boot-once` and
  `grub-set-default` (test HO-4 checks the exact ID). W0.2 confirmed that
  Debian's `00_header` spends the one-time entry (`set next_entry=; save_env`)
  before booting it, so a failed or power-cut proof can't repeat.
- During setup the GRUB menu shows two entries. Picking the normal one early is
  harmless: before the user slot exists it can't be unlocked (the prompt repeats
  because of `tries=0`; power off, and setup comes back), and after it exists
  it counts as a proof.

### 8.4 Packages

- **New package `flint-firstboot`**, built from `packages/flint-firstboot/`.
  It contains:
  - `/usr/lib/flint/flint-setupd` and the wizard `/usr/lib/flint/flint-setup-ui`
  - `/usr/lib/systemd/system/{flint-setup.target, flint-setupd.service, flint-setup-ui.service, flint-handover-finish.service, flint-grow.service}`
  - `/usr/lib/systemd/system-generators/flint-setup-generator`
  - `/usr/lib/flint/capacity-probe` and `/usr/lib/flint/luks-finish`
  - `/usr/lib/dracut/modules.d/95flint-luks-finish/` (§8.2)
  - `/etc/pam.d/flint-setup`
  - `/usr/share/dbus-1/system.d/org.flint.Setup1.conf`
  - `/usr/share/dbus-1/system-services/org.flint.Setup1.service`

  It creates no state. Its maintainer scripts never touch `S` or `A`. The
  setup GRUB entries come from `/etc/grub.d/05_flint` in `flint-boot` (§8.3).
- **The wizard** (Python plus PySide6/QML) is part of the same package, in
  `packages/flint-firstboot/ui/` (build plan W2.4). `flint-welcome` is the
  first-desktop tour, a separate package.
- **Add to `config/packages`:** `gdisk` (sgdisk at runtime), `keyutils` (keyctl),
  `python3-dbus` (or `python3-gi`), and the PySide6 QML modules the wizard uses.
  `cryptsetup`, `btrfs-progs`, `dosfstools`, `dracut` and `kwin-wayland` are
  already listed. A build hook fails the build if `sgdisk` or `keyctl` is
  missing from the image: the M2 image had neither, and G4 fails without
  `sgdisk` (W0.3). (Alternatively drop `keyutils`: W0.3's
  `guest/keyring.py` reads the cache with the raw `keyctl` system call.)
- **`hooks/20-services.sh`:** enable `flint-setupd` so that
  `flint-setup.target` starts it at boot (it stays D-Bus-activatable), guarded
  by `A`. `graphical.target` stays the default; the generator overrides it
  during setup.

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
| HO-2 | Interrupt everywhere | 25 runs. In each, power-cut or pull at a random moment, including at least once inside every row of section 5. Restart and finish setup. | setup always completes or ends in `damaged` with screen 8. Never a stick that neither unlocks nor reaches setup. `btrfs scrub` clean at the end except in `damaged` runs |
| HO-3 | Torn re-encryption | In journal mode: 10 power cuts during S2, each with a simulated torn write as W0.3 does (`t-syn.sh`: the first 4 KiB block of the cut write keeps half its new bytes); compare that block's plaintext after recovery, because scrub only sees blocks btrfs uses. Then 10 restarts (`systemctl reboot`) during S2: W0.3 saw one shutdown hang for over 5 minutes (checksum mode) in 3, followed by one refused correct password; its cause is unknown. Keep a console log of each restart. Then cuts on the 1st, 3rd and 6th header-area write after 100 % (the finisher, S3a). | every torn block restored; every restart reaches the firmware within 60 s and the next start unlocks with the password (at most one retype); every post-100 % cut finishes by itself after the password. Report any `damaged` |
| HO-4 | GRUB one-time boot and IDs | After A3: `grub-editenv list` shows `next_entry`. The proof boot clears it (check from setup mode after a forced fail). The IDs `flint-setup` and `gnulinux-simple-…` match `grub.cfg`. `05_flint`'s setup entry matches `10_linux`'s lines apart from the command line. | in all 3 modes, including Secure Boot (signed GRUB writes `grubenv` on ext4) |
| HO-5 | 3 wrong passwords | On the proof boot, type a wrong password 3 times. | the password box is still there after the 2nd wrong one; after the 3rd the PC restarts by itself within 15 s (`tries=4` + `FailureAction=reboot`), lands in setup, and shows screen 5. "Try again" with the right password proceeds. Prototype passed in W0.2 |
| HO-6 | Key file no longer matches a slot | After P4, choose the old setup entry by hand (if a test build keeps it). | the Plymouth prompt appears (systemd-cryptsetup falls back) and the password works |
| HO-7 | Keyring cache | On the proof boot, check `keyctl show @u` as root from the engine (debug build) and time the gap from unlock to `flint-setupd` start. Repeat with the first try wrong and the second right. | the cache is read with `KeyringMode=shared`; the wrong entry is skipped; the fallback prompt appears when the cache is gone (simulate by waiting out the 150 s expiry, not with `keyctl clear`). W0.2 measured the read with `shared`, 2.5 min lifetime, newest entry last |
| HO-18 | Missing proof entry | Arm `boot-once flint-proof` with `05_flint`'s output removed from `grub.cfg`. | `boot-once` regenerates `grub.cfg` and the proof entry boots; with `05_flint` broken so it never emits the id, `boot-once` refuses and setup shows an error instead of restarting (W0.2 Q7.2) |
| HO-8 | Grow on an in-use disk | Run G4 on a 32 GiB, a 64 GiB and a 256 GiB virtual stick. Check the exit codes of `sgdisk` and `partx`, `lsblk` sizes, `cryptsetup status` and `btrfs filesystem show`. Power-cut between every command, 5 runs. | sizes are right after every resume; the backup GPT is at the end (`sgdisk -v`); 4 KiB alignment holds |
| HO-9 | Writing to the mapping while mounted | `grep BLK_DEV_WRITE_MOUNTED /boot/config-*` on the image, then run the G7 sentinel test. | `=y`, and the test passes. If `=n`: switch the cleaner to a fill file with a reserve and redesign 4.8 |
| HO-10 | Reused stick | Prefill a 32 GiB raw file with a text pattern, `dd` the image over its start, and run setup. Check KDE's low-space notifier threshold. | `tail_state=dirty`; the cleaner finishes; `grep -c PATTERN` on the raw file returns 0; free space grows; no low-space warning. A zero-filled file gives `blank` and an immediate full grow |
| HO-11 | Kiosk | Boot the setup. Try Alt+Tab, Alt+F2, Meta, Ctrl+Alt+T, Ctrl+Alt+F2 to F6 (login with any name), and killing the wizard (it must restart and resume). | no shell, no other app, no login; the wizard resumes at the right screen |
| HO-12 | Setup-mode generator | With `A` present, boot the normal entry. | whatever `systemctl get-default` says, the running target is `flint-setup.target`, and `NetworkManager` and `sddm` are inactive. Without `A`, `graphical.target` |
| HO-13 | Counterfeit stick | Give QEMU a `dmsetup` device that wraps (a 16 GiB loop file mapped 4 times as a 64 GiB linear table), one that wraps at a modulus that is not a multiple of 256 MiB (12 GiB + 100 MiB shown as 64 GiB), then one whose tail drops writes (a dm `zero` target for the upper part), and a genuine 64 GiB control. | G2 detects both wrapping fakes; G7 detects the third; the size isn't grown and screen 9 is shown; the image region is unharmed (HO-0 and scrub pass); the control grows |
| HO-14 | Keyboard at the proof | With the password design's PW-K1 matrix (fr, de, ru, tr layouts, accented and Cyrillic passwords), run proof boots. | the proof passes when the password design says it should, and fails safely (screen 5, nothing lost) otherwise |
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

## 13. Proposal: encrypt at first setup instead of re-encrypting

**Status:** a desk study (2026-12-11, about 20 minutes), not part of the
design. Nothing here was tried. Sources: the `cryptsetup-reencrypt(8)` man page
of cryptsetup 2.7.5 as installed in Debian 13 (`2:2.7.5-2`), and the upstream
release notes for 2.2.0 and 2.5.0
(`cdn.kernel.org/pub/linux/utils/cryptsetup/v2.2/v2.2.0-ReleaseNotes`,
`…/v2.5/v2.5.0-ReleaseNotes`).

**The idea.** The factory image ships the root unencrypted. At the first start
Flint encrypts it in place with
`cryptsetup reencrypt --encrypt --reduce-device-size 32M`. The data moves by
32 MiB to make room for the LUKS2 header (the "data shift", or *datashift*),
and each block is read as plain text and written once as ciphertext. Today's
design writes every block twice, because journal mode copies each piece to a
journal first (§4.4 S2).

**What the documents say, point by point.**

- **Online on a mounted root? Not entirely.** The 2.2.0 notes: "the
  encryption or decryption process cannot be run entirely online - there must
  be at least short offline window where operation adds/removes device-mapper
  crypt (LUKS2) layer." The man page's example does this in two steps:
  `reencrypt --encrypt --init-only --reduce-device-size 32m <device> <name>`
  writes the header and opens the device as `<name>` before any data is
  encrypted; then `reencrypt --resume-only` (or `--active-name <name>`) does
  the data while the filesystem is mounted on `<name>`. The man page also
  warns that `--reduce-device-size` is "a destructive operation and cannot be
  reverted" and that the last 32 MiB must hold no data. So the first step
  can't run on a root that is already mounted. It would have to run in the
  initramfs at the very first start, before the root is mounted, and the
  running system would then mount the root through the new LUKS device and
  resume online, as now.
- **Safe against power cuts and torn writes? Not established.** The man page
  says an interrupted operation is recovered "automatically on next
  activation", and that the resilience mode can't be changed when datashift is
  used: neither `checksum` nor `journal` can be chosen. Neither the man page
  nor the release notes explain how datashift survives a cut in the middle of
  a block, or whether it depends on whole-sector writes, the weakness W0.3
  measured in checksum mode (8 of 8 torn blocks lost). The 2.5.0 notes add
  combined "datashift + checksum/journal" modes, but only for decryption.
  This is the deciding unknown, and only an experiment can settle it: W0.3's
  HO-3 with injected torn writes.
- **Gains.**
  - **Securing takes about half as long** (estimate): one write per block
    instead of two, so on a cheap USB 3 flash drive roughly 11–14 minutes
    instead of 22–28, and about half the wear.
  - **A smaller download.** A plain root compresses; ciphertext doesn't. The
    public image might shrink from about 5 GB to perhaps 2.5–3 GB (estimate),
    two parts instead of three (decision N9).
  - **No shared volume key.** The volume key is made on the stick at the
    first start, so there is no public factory volume key at all. The
    exposure before securing finishes is the same as today (the man page:
    "the whole device must be treated as unencrypted"), but nothing written
    after securing ever depended on a public key.
  - **Simpler IDs.** The LUKS UUID is new from the start, so A3 step 3a's
    `luksUUID` write would go.
- **What it changes in the start-up chain.**
  - The factory GRUB entry starts a plain btrfs root (by PARTUUID, no
    `rd.luks`); every later start uses `rd.luks.uuid` as now. Two command
    lines, switched by `update-grub` once the header exists.
  - A new initramfs step at the first start: `--init-only` before the root is
    mounted, a key for the new keyslot (a random key kept in the kernel
    keyring until the user's password is added, replacing the factory key),
    then mount through the new device. It must survive a cut at every point
    of its own, and it runs before the user sees anything.
  - A start during encryption opens a LUKS2 device that is part-way through a
    datashift encryption, in the initramfs. W0.3 proved this only for
    ordinary re-encryption.
  - Phase S, S1–S4, the segment-0 digest rule, the key-less finisher (S3a)
    and the HO-3 test matrix would all be redesigned.
- **What it changes in the factory image.** The root partition is the plain
  btrfs plus 32 MiB unused at the end; no factory LUKS header; the factory
  key file and `90-flint-factory-key.conf` go. HO §9's security argument is
  rewritten.
- **What it costs elsewhere.**
  - The datashift mode is fixed at the start; the hotzone can't be changed on
    resume (man page).
  - The 2.2.0 notes warn that re-encryption "triggers too many udev scans on
    metadata updates", causing extra I/O; whether that still holds in 2.7.5
    wasn't established.
  - A third boot path (plain, mid-encryption, encrypted) to test in all three
    firmware modes.
  - Roughly a week of redesign and rebuild of phases A and S (estimate) if adopted after
    W2.3 is built; much less if decided before.

**Recommendation.** Don't change the design now. The gain is large (about half
the securing time and wear on the sticks Flint targets, plus a smaller
download), but the deciding question, how datashift survives a power cut and
a torn write, is not answered by cryptsetup's documentation. Run one
experiment of about two hours before W2.3 starts, using W0.3's harness and
fault injection: `--init-only` in a test initramfs, an online resume, 10 cuts
during the data pass, torn writes, and starts in between. If it is at least as
safe as journal mode, switch the design before W2.3 builds phase S; if not,
keep journal mode and close this proposal.

