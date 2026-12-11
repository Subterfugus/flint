# W0.3 online re-encryption, grow, keyring: results

**Status: in progress (partial, committed early).** Date 2026-12-11.

## Setup (all items)

**Image:** private copies of `flint-DEV-20261211-055117.img` (integrated
`m2-integration`), turned into a "shipped" stick by `mkbase.sh`:

- a 1 GiB known file set (`/srv/hx-fileset`, 507 incompressible files) plus
  SHA-256 manifests of it and of all of `/usr` (126,167 files);
- a marker file `/root/hx-marker.bin` (marker string + random data per 4 KiB
  block) written **under the factory volume key**;
- partition 4 shrunk with the build-plan recipe (HO §8.1 step 1) to
  **7440 MiB (btrfs 7,784,628,224 bytes = 7.25 GiB)**, the shipped root size;
- password slot 1 (`$FLINT_PBKDF_ARGS` = argon2id 512 MiB / 4 iterations /
  4 threads, priority `prefer`) and the factory slot 0 → `base-factory.img`;
  factory slot killed (state `factory-slot-removed`) → `base.img`;
- the release-style command line (no `rd.luks.key`, `tries=0`,
  `rd.shell=0 rd.emergency=reboot`);
- the HX test agent plus `guest/*` helpers (pushed on each boot by `gpush`).
  The M2 image has neither `gdisk` nor `keyutils` (HO §8.4 adds both): `gpush`
  installs the trixie packages, and `guest/keyring.py` reads the keyring through
  the raw `keyctl` syscall where `keyctl` isn't installed yet.

Versions: cryptsetup 2.7.5, systemd 257.13, kernel 6.12.121
(`CONFIG_BLK_DEV_WRITE_MOUNTED=y`), btrfs-progs 6.14, QEMU 10.0.13. VMs: KVM in
WSL2 (i7-14700F), 2 vCPUs, 2560 MiB, the stick as `usb-storage` on `qemu-xhci`,
UEFI (OVMF) unless noted, at most two VMs at a time. "Pull" is QMP
`device_del stick-dev`; "kill" is QMP `quit` (power cut). Speeds are QEMU
`throttling.bps-read/-write` on the stick:

| Profile | Read | Write |
|---|---|---|
| good-usb3 | 150 MB/s | 60 MB/s |
| cheap-usb3 | 80 MB/s | 15 MB/s |
| usb2 ("any stick, USB 2", HO §10) | 35 MB/s | 20 MB/s |
| cheap-usb2 (HO §10) | 25 MB/s | 6 MB/s |

Raw result lines are appended to `$EXP/results.txt` (`out/exp` in the WSL
clone); this file quotes them.

## Scripts

| Script | What it does |
|---|---|
| `env.sh`, `lib.sh` | paths, speed profiles, `grun`/`gpush`/`vm_up`/`overlay` helpers |
| `hvm.sh NAME [--stick F] [--stick2 F] [--speed P] [--mode M] [--trace] [--order 1\|2]` | headless QEMU with the stick(s) as usb-storage |
| `hctl.py NAME VERB` | `tools/vm-ctl.py` plus `unlock` (types the password), `pull`, `throttle`, `qmp`, `agent`, `killwhen LO-HI[#N]` (power cut on the Nth write touching a byte range, from QEMU's `blk_co_pwritev` trace) |
| `mkbase.sh` | builds `base.img`/`base-factory.img` from the dev image (above) |
| `syn-keyslots.sh [VARIANT…]` | item 3/4 on a 320 MiB loop device built like `build.sh` |
| `t-reenc.sh NAME SPEED RESIL [KEEP]` | item 1/2: S2 on the mounted root, timing, latency probe, verify |
| `t-interrupt.sh NAME POINT pull\|kill [RESIL] [SPEED]` | item 1: interrupt S2 at a time, %, or header write; restart, S3, verify |
| `t-oldkey.sh` | item 4 on the real image |
| `mkfake.sh CASE`, `t-fake.sh NAME CASE [design\|stride]` | item 6: dm fake sticks, probes, phase G on them |
| `t-grow.sh NAME POINT [SIZE]` | item 5: phase G on the live stick, power cut inside G4/G7 |
| `t-twostick.sh prepare\|run` | item 7 |
| `guest/reenc.sh`, `guest/s3.sh`, `guest/grow.sh`, `guest/capacity-probe.py`, `guest/verify.sh`, `guest/keyring-probe.sh`, `guest/latency.sh` | the design's steps S2, S3 (fixed), G1–G7 as written, the checks |

`verify.sh` = all file-set and `/usr` checksums + `btrfs scrub start -B -R /`
+ a LUKS summary (slots, KDF, priority, segments, requirements, digests).

(Sections for each item follow; the final version replaces this note.)

---

## Item 1: online re-encryption of the mounted root, interrupted

**Setup.** `t-interrupt.sh NAME POINT pull|kill [RESIL] [SPEED]` boots the
re-encryption base (`base.img`, state `factory-slot-removed`: one password
slot) with the stick as usb-storage, throttled to good-usb3, and runs S2
exactly as §4.4 writes it (`--key-file - --resilience checksum --use-random
--progress-json $PBKDF`) on the mounted root. It interrupts at a time after
start (`tN`), at a `--progress-json` percentage (`pN`), or on the Nth guest
write into a byte range of the LUKS2 header, caught live from QEMU's
`blk_co_pwritev` trace (`hdrA@N` = primary JSON header, P4+0…16 KiB; `hdrB@N`
= secondary copy, P4+16…32 KiB; `kslot@N` = keyslot area; `end` = the first
header-area write after `--progress-json` reported 100 %). "Kill" is a power
cut (QMP `quit`, nothing flushed); "pull" is `device_del` of the stick while
the VM keeps running. Then the next start: the release command line, the
password typed at the Plymouth prompt, then the harness's S3
(`guest/s3.sh`, run as `systemd-run -p KeyringMode=shared` so it gets the
password from the keyring as P2 does), S4 and `verify.sh`. Restarts run
unthrottled, so resume times below are not comparable with item 2.

P4 starts at byte 1,612,709,888 of the stick; its data segment starts 16 MiB
later.

| Point (resilience) | Cut at | Header after the cut | Next start | S3 did | Verify |
|---|---|---|---|---|---|
| t1 kill | 2.2 s | slot 1 only, no requirement | unlocked (21 s) | S2 again, 47 s | clean |
| t1.5 kill | 2.1 s | same | unlocked | S2 again, 108 s | clean |
| t3 kill | 4.2 s | same | unlocked | S2 again, 45 s | clean |
| t2.5, t3.5, t4 kill | 3.4–4.2 s | **slots 0 and 1**; slot 0 is new, *unbound* (no segment); no requirement; `digests."0"` unchanged | unlocked | see "early cuts" below | clean, but see below |
| t4.5, t5, t6 kill | 5.3–6.2 s | same (unbound slot 0) | unlocked | fixed rule: kill unbound slot 0, S2 again, 44–58 s | clean, 1 slot |
| t8 kill | 8.2 s | requirement `online-reencrypt-v2`, slots 0, 1 and 2 (`reencrypt`) | unlocked | `--resume-only`, 50 s | clean |
| t10 pull | 19.9 s | same | unlocked | `--resume-only`, 51 s | clean |
| p10 kill | 16.6 %, 98 s | same | unlocked | `--resume-only`, 41 s | clean |
| p40 pull (journal) | 40.4 %, 116 s | same | unlocked | `--resume-only`, 48 s | clean |
| p50 pull | 58.2 %, 137 s | same | unlocked | `--resume-only`, 17 s | clean |
| p75 pull | 83.1 %, 178 s | same | unlocked¹ | `--resume-only`, 6.5 s | clean |
| hdrA@30 kill | 30th write to the primary header | same | unlocked¹ | `--resume-only`, 39 s | clean |
| hdrB@45 kill | 45th write to the secondary header | same | unlocked¹ | `--resume-only`, 14 s | clean |
| kslot@60 kill | 60th write to the keyslot area | same | unlocked | `--resume-only`, 11 s | clean |
| **p95 kill** | 100.0 %, 201 s | **stranded** (below) | **password refused** | — | — |
| **p99.5 pull** | 100.0 %, 203 s | **stranded** | **password refused** | finisher², then S3 "reencrypted" | clean |
| **end kill** | first header write after 100 % | **stranded** | **password refused** | finisher², then S3 "reencrypted" | clean |
| **end kill (journal)** | same | **stranded** | **password refused** | ITEM1_JEND | |
| p99.9 pull | ITEM1_P999 | | | | |

¹ The harness's first restart attempt didn't get past the prompt (its typed
keys were lost: stuck modifier keys, a QEMU monitor that stopped answering
under load; see "Harness notes"). `t-resume.sh` then booted the kept disk:
it unlocked with one typed password in 24–28 s.
² `guest/luks-finish.py finish`, see below.

S2 itself on an unthrottled stick: 37.8 s for 7.25 GiB; full times in item 2.

**Data.** Every run that unlocked ended with all 507 file-set files and all
126,167 `/usr` files matching their SHA-256, `btrfs scrub` 0 errors, one
keyslot (argon2id 524288/4/4), one `dynamic` segment, no requirement. HO-3's
question: **0 `damaged`** in 12 cuts during the data pass (8 checksum kills or
pulls inside the run, 3 header-area kills, 1 journal pull). That is fewer than
HO-3's 10 + 10; no cut came anywhere near a torn sector problem, and QEMU's
write path never tears a 4 KiB write, so torn sectors were not tested (could
not test: needs real sticks).

**What the initramfs needs mid-re-encryption (HO-2/HO-3).** Nothing beyond
what is there. In every state with the `online-reencrypt-v2` requirement, the
stock dracut `systemd-cryptsetup` (libcryptsetup 2.7.5) asked once, opened
the device with the user's password (both the old and the new slot carry the
same password), recovered the hotzone itself, and the system booted to the
desktop; `unlocked_at` 8.0–12.7 s after power-on unthrottled. The keyring
entry was there for the setup service in every run (item 8). No new dracut
module or kernel option is needed for these states.

### Early cuts (first ~6 s): the S3 table needs one more row

In the first seconds cryptsetup adds the new keyslot (slot 0, `--key-file -`
plus `$PBKDF` = 2–3 s of argon2id) **before** it writes the reencrypt
metadata. A cut in that window leaves two active password slots, the new one
*unbound* (its digest is bound to no segment), no requirement, and the
volume key unchanged.

- §4.4 S3's table read literally (`digests."0".salt` still equals
  `vk_digest`) says "S2 again". That is the right verdict, but **S2 again
  fails**: with two active slots, `reencrypt --key-file -` refuses ("Key file
  can be used only with --key-slot or with exactly one key slot active",
  `syn-keyslots.sh noslot2`, rc 1). Setup would stop at "Securing your stick"
  with every restart, data still under the factory key.
- The harness's first S3 compared all digest salts, said "reencrypted" for
  t2.5/t3.5/t4, and left the stick **with the root still under the factory
  volume key** and two slots; verify was "clean" because the data was intact.
  That is the failure HO-0 exists to prevent. Any S3 that looks only at
  "is there a new digest/slot" makes it.
- **Working rule** (`guest/s3.sh`, runs t4.5/t5/t6): (1) a requirement
  starting `online-reencrypt` → `--resume-only`; (2) otherwise find the
  digest bound to segment `0`; if its salt equals `vk_digest`, re-encryption
  never took effect: kill every *unbound* keyslot (`luksKillSlot -q P4 N`
  for each slot whose number is in no digest that has segments), then S2
  again; (3) if it differs → `reencrypted`. All three runs ended with one slot
  and the data under the new key.

### Cuts after the data pass reached 100 %: the stick can't be unlocked

Every cut that came after `--progress-json` reported 100 % (4 of 4: p95 kill,
p99.5 pull, end kill in checksum mode, end kill in journal mode) left a header
that **no password opens**: the Plymouth prompt rejects the right password
forever (`tries=0`), so with the release command line the user is locked out
of a stick whose data is intact. Screenshots `int-a-p95-noboot.png`,
`int-c-end-noboot.png`.

The header (`luksDump`, `t-initrd-finish.sh` host check):

- requirement `online-reencrypt-v2` still set;
- segment 0 = the whole device under the new key, segment 1
  `backup-previous`, segment 2 `backup-final`;
- slot 0 (new, argon2id) bound to the new digest; slot 2 `reencrypt`
  (unbound); **the old password slot 1 already destroyed**;
- the digest of `backup-previous` has **no keyslot**.

cryptsetup finishes in this order: it destroys the keyslots of the old
digest, *then* writes the header without the requirement and backup segments.
A cut between the two header writes strands it: to activate a device with the
requirement, libcryptsetup needs the old volume key too (for the
`backup-previous` segment), and no slot holds it any more. Then:

- `cryptsetup open` / systemd-cryptsetup: "No usable keyslot is available."
- `cryptsetup repair`: doesn't fix it (for reencryption metadata it needs a
  passphrase, and none opens).
- `reencrypt --resume-only`, `--volume-key-file`, `luksAddKey --unbound`: all
  need the device to be loadable; refused.

All data is already under the new key; only the header's bookkeeping is
behind. ITEM1_FINAL

**Working mechanism: a key-less finisher.** `guest/luks-finish.py`
(standard-library Python, 130 lines) recognises exactly this state and
nothing else: a requirement starting `online-reencrypt`; exactly one
non-backup segment, identical (offset, size, cipher, sector size) to the
`backup-final` segment; the digest bound to it has a keyslot; the
`backup-previous` digest has none. It then writes what cryptsetup would have
written: segment `0` only, the new digest with `segments ["0"]`, the luks2
keyslots of that digest, no requirement, `seqid + 1`, both header copies with
fresh checksums. It needs no key. Proven:

- offline on copies of the p99.5 and end disks: afterwards the password
  opens, the next boot unlocks, S3 says "reencrypted" (the segment-0 digest
  differs from `vk_digest`), verify clean, factory key refused (results
  08:29–08:32);
- in the initramfs, the place it must run, because the user can't reach any
  other: `t-initrd-finish.sh` adds a dracut module (`95hxfinish`: python3 and
  the script; `hx-luks-finish.service`, `DefaultDependencies=no`,
  `After/Requires=` the P4 device unit, `Before=cryptsetup-pre.target`,
  wanted by `sysinit.target`), cuts S2 on the first header write after 100 %,
  checks on the host that the header is stranded, restarts. ITEM1_INITRD

Every other state the finisher sees (no requirement, or a requirement with
the old digest still holding a keyslot) it leaves alone (exit 1), so it is
safe to run on every boot of a setup-mode stick.

**Upstream.** A web search (cryptsetup-reencrypt(8), cryptsetup-repair(8),
reports of "No usable keyslot" after an interrupted reencrypt) found nothing
about this state. It should be reported to cryptsetup
with `t-initrd-finish.sh`'s reproduction; if upstream changes the order (drop
the requirement before destroying the old slots), the finisher becomes a
no-op.

**Verdict: FAILED** as written, for two reasons, each with a proven
alternative:

1. S3's table misses the early-cut state (new unbound slot); fixed by the
   rule above (kill unbound slots before S2 again; compare the digest bound to
   segment 0).
2. A cut in the last seconds of S2 leaves a stick no password opens; fixed by
   the key-less finisher in the initramfs.

Everything else in item 1 is CONFIRMED: every cut before 100 % resumed from
the keyring password and ended clean, in checksum and journal mode, and the
initramfs needs nothing new for those states.

### Job 2 (in progress, 2026-12-11 10:25): re-verification on the fixed stick

Interim note, committed early; the full table replaces it.
Image rebuilt: `flint-DEV-20261211-090648.img` (m2-integration `c48ada3`),
`mkbase.sh` → same geometry as before (P4 7440 MiB at sector 3,149,824,
btrfs 7,784,628,224 B). `mkfix.sh` → `base-fix.qcow2`: the finisher in the
initramfs (`95hxfinish`) and `hx-s3.service` (automatic resume with the
keyring password). Initramfs 139 MB before, 136 MB after (python3 adds
nothing visible next to the dev image's firmware).

- Clean so far with nothing typed but the password: t1, first#1, t4 (S2
  again), p1, p30 pull, hdrA@50 (`--resume-only`), p99 pull, end#1, end#2,
  p99.9 pull journal (stranded → finisher in the initramfs → unlocked).
- **A third lockout state** (cut `kslot@85` checksum, and `end#1` journal):
  the cut lands in cryptsetup's multi-pass wipe of the OLD password slot's
  area (write at P4+290,816 = slot 1's area), before the JSON drops that slot.
  The JSON still binds slot 1 to the old digest, its key material is half
  overwritten, so the password opens nothing ("Keyslot 0 unusable for digest
  0", saved header `hdr-b3-kslot@85.img`), and the first finisher refused
  ("a keyslot still holds the old key"). Fix (commit `c4de6f5`): the finisher
  now finishes whenever the one data segment is the final layout under the
  `backup-final` digest, drops every slot not bound to it and zeroes their
  areas. Offline on that header: before, password refused; after, it opens.
- **The final phase is long.** On the synthetic stick, after the data pass
  cryptsetup writes ~80 times (10 MB) over the old slot's 252 KiB area (the
  `kold` window), updates the JSON (old slot gone, requirement kept: the
  stranded state), then ~4,260 times (≈540 MB) over the 16 MiB reencrypt
  keyslot area, and only then writes the final JSON. The stranded state lasts
  for those 540 MB: ~9 s at 60 MB/s, ~36 s at 15 MB/s, ~90 s at 6 MB/s.

## Item 2: time, and whether the desktop stays usable (HO-1)

ITEM2_PLACEHOLDER

## Item 3: keyslots through re-encryption

**Setup.** `syn-keyslots.sh`: a 320 MiB loop device formatted like `build.sh`
(LUKS2, `aes-xts-plain64`, 512-bit key, 4 KiB sectors, factory key in slot 0
with pbkdf2 1000), password slot 1 added as A3 does (`$FLINT_PBKDF_ARGS`,
`--priority prefer`), btrfs, the file set and the marker. The mapping stays
open and mounted, so every variant is **online** re-encryption. Then on the
real image (`t-reenc.sh`, `verify.sh`, `luks-summary.py`).

| Variant | Command (password on stdin) | Result |
|---|---|---|
| **design** (P4 then S2) | `luksKillSlot --key-file - P4 0`, then `reencrypt --key-file - --resilience checksum --use-random $FLINT_PBKDF_ARGS P4` | rc 0. Slots after: **only slot 0** (argon2id m=524288 t=4 p=4, **priority `normal`**). One `crypt` segment `dynamic`, no requirement. Digest 0 replaced by digest 1. |
| `keyslot1`: both slots still there, `--key-slot 1` | `reencrypt --key-file - --key-slot 1 …` | rc 0. Factory slot 0 **gone** too, the survivor is **slot 2** (new area at 548864). |
| `noslot2`: both slots, no `--key-slot` | `reencrypt --key-file - …` | **refused**, rc 1: "Key file can be used only with --key-slot or with exactly one key slot active." Nothing changed (positive control: the marker still reads through the old key, 2,260 hits). |
| `nopbkdf`: design without `$FLINT_PBKDF_ARGS` | as design, no PBKDF options | rc 0. The new slot **copies the old slot's** argon2id m=524288 t=4 p=4; no re-benchmark. |
| `journal`, `none` | `--resilience journal` / `none` | same end state as design |

On the real image (S2 online on the mounted root, 7.25 GiB, `t-reenc.sh`):
survivor **slot 0**, argon2id 524288/4/4, priority `normal`; the factory key
is refused; the file set, `/usr` and `btrfs scrub` are clean.

**Is the factory key provably gone, and is old key material left?** For every
variant that ran (design, keyslot1, nopbkdf, journal, none), comparing the
header and data area before and after:

- 0 of 504 non-zero 512 B blocks of either old keyslot area remain anywhere in
  the new header (cryptsetup wipes a keyslot area when it frees it);
- 0 of 4 old salts/digests remain in the JSON (both header copies);
- the old volume key's bytes (whole, or the first half alone) appear nowhere on
  the device;
- 0 old-ciphertext 4 KiB blocks remain in the data area or the header;
- the factory key and `--dump-volume-key` with the old header give nothing.

LUKS2 keeps its secondary header copy inside the same 16 MiB header area and
rewrites both copies on every update, so there is no separate backup to leak.
A `luksHeaderBackup` file is only ever made if someone runs it.

**Verdict: CONFIRMED, with two corrections to the design text.**

1. **The survivor's number is 0, not 1** (the design's flow, P4 then S2). With
   `--key-slot 1` and both slots present, it is 2. Decisions C6 already says to
   read the slot number from `luksDump`; nothing may hard-code it.
2. **The `prefer` priority is lost**: the new slot is `normal`. Harmless with
   one slot, but if the design wants `prefer` (password design: the user's slot
   is tried first), S4 must re-apply it:
   `cryptsetup config --priority prefer --key-slot <survivor> P4`.
3. Argon2id parameters survive even without `$PBKDF`; keep `$PBKDF` anyway
   (explicit, and survives a cryptsetup default change).

## Item 4: anything written under the old key recoverable?

**Setup.** `mkbase.sh` writes `/root/hx-marker.bin` (marker + random per 4 KiB
block, so it is incompressible and not deduplicated) under the factory volume
key `VK0`, and saves `VK0` (`--dump-volume-key` with the factory key) and the
dm table `table0` (`crypt aes-xts-plain64 VK0 0 DEV 32768 sector_size:4096`).
`t-oldkey.sh` maps the before and after images with `table0` (read-only) and
greps the plaintext for the marker; the raw device is grepped too.

| Check (real image, 7.25 GiB root, re-encrypted online by S2) | Before | After |
|---|---|---|
| marker lines readable through the OLD volume key | **512** | **0** |
| marker in raw plaintext anywhere on the stick | 0 | 0 |
| data-area 4 KiB blocks identical before/after | — | **0 of 1,900,544** |
| old keyslot areas (factory pbkdf2, password argon2id) in the new header | — | 0 of 504 blocks each |
| old salts/digests in the new header | — | 0 of 4 (factory header), 0 of 3 |
| old volume key bytes anywhere on the stick | — | none |

Synthetic positive control: the same search finds the marker 513 times before
and, when re-encryption is refused (`noslot2`), 2,260 times after.

**Verdict: CONFIRMED** for everything software can see: every logical block
of the root was rewritten under the new key, and nothing in the header can
reproduce the old key.

**Flash remapping.** A USB stick's controller writes each logical block to a
fresh physical page and leaves the old page for garbage collection. After S2,
old-key ciphertext of every block written before S2 can survive in physical
pages that no command can reach (no stick exposes a secure-erase that the
kernel can rely on; `blkdiscard` only marks blocks unused). Someone who
desolders the flash chips and has `VK0` (public: it is in every shipped
header with the factory key) could read those pages. Before S2 the stick holds
only the image itself plus the locale and keyboard answers, which HO-0 allows.
The design already orders setup so that no personal data is written before
`reencrypted` (rule 1, §4.6); this test confirms that rule is what protects the
user, not the re-encryption's overwrite. Keep the §9 wording that remapped
copies "can't be reached by any software", and add: "Only the image and the
language/keyboard choice can exist there, because nothing personal is written
before `reencrypted`."

## Item 5: grow a live stick (HO-8)

**Setup.** `t-grow.sh NAME POINT [SIZE]`: an overlay of the re-encrypted stick
(`reenc-done.qcow2`, state `reencrypted`) enlarged to SIZE, so the image's
backup GPT sits 7.5 GiB in and the rest of the stick reads zeros. Booted with
the stick as usb-storage, unlocked, then `guest/grow.sh` runs G1–G7 as §4.5
writes them (`sgdisk --move-second-header`, then the one `sgdisk --align-end
--delete=4 --new=4:<start>:0 … --partition-guid=…` call, `partx --update
--nr 4`, `udevadm trigger --settle`, G5 fstab by PARTUUID with `nofail`,
`cryptsetup resize --key-file -`, G7). The cut is a power cut on the Nth
guest write into a byte range (`gpt0#N`: LBA 0–33; `gptend#N`: the last
33 sectors of the stick; `btrfs#N`: partition 4 after G6), or a pull after
G4. Then restart, password, run phase G again from the start, reboot, check.

| Point | Cut | After restart | Rerun of phase G, reboot | Verify |
|---|---|---|---|---|
| none | — | — | P4 32,745,979,904 B, btrfs 32,729,202,688 B, `sgdisk -v` "No problems found" | clean |
| gpt0#1 | 1st write to LBA 0–33 (first sgdisk save) | boots; P4 still 7,801,405,440 B; `/boot` from `/dev/sda3` | same final sizes, "No problems found" | clean |
| gpt0#2 | 2nd write there (second sgdisk save) | boots; P4 already 32,745,979,904 B | same | clean |
| gptend#1 | 1st write to the stick's last 33 sectors | boots; old P4 | same | clean |
| gptend#3 | 3rd write there | boots; old P4 | same | clean |
| pull after G4 | stick pulled after G4, before G5 | boots; P4 already grown; G5 not done, `/boot` still mounted | same | clean |
| btrfs#5 | 5th write into P4 after G6 (`btrfs resize`) | boots | same | clean |
| ITEM5_256 | | | | |

The "backup GPT at the real end" check: after every run `sgdisk -v` on the
stick reports no problems (it reports a misplaced backup header otherwise) and
`blockdev --getsize64 /dev/sda4` equals what `sgdisk -i 4` gives; P4's size is
a multiple of 4 KiB.

Exit codes (HO-8's question): both `sgdisk` calls return **0** and print
"Warning: The kernel is still using the old partition table… The operation has
completed successfully." `partx --update --nr 4` returns 0 and the kernel's
size for sda4 matches at once; `cryptsetup resize` returns 0. One run per
point, 32 GiB stick; the first btrfs#5 run lost its restart to the harness
(see notes) and was repeated.

**Two findings for the design:**

- `sgdisk` is **not in the M2 image** (`gdisk` package). §8.4 already lists
  `gdisk`; the build must actually install it. Without it G4 fails before
  writing anything; `guest/grow.sh` now checks for it after G1.
- The dev image's `/boot` is 1 GiB (P3), not the 2 GiB the build plan
  mentions in places. Not a grow problem; noted for whoever owns §8.1.

**Verdict: CONFIRMED** (for 32 GiB with cuts; ITEM5_SIZES).

## Item 8: the setup service reads the boot password (PW-S1 / HO-7)

**Setup.** `guest/hx-keyring.service`: `Type=oneshot`, `KeyringMode=shared`,
`After=local-fs.target`, run as root at every boot; `keyring-probe.sh` records
the uptime, when `systemd-cryptsetup@` finished, how many NUL-separated entries
`%user:cryptsetup` holds, which entry opens the user's slot
(`cryptsetup open --test-passphrase --key-slot N --key-file -`) and the key's
expiry. W0.2 already showed the read works with `shared`; here, the
handover-specific part: the resume after an interruption (S3) gets the
password from the keyring, with no second prompt.

| Observation | Result |
|---|---|
| unit with `KeyringMode=shared` reads `user:cryptsetup` at boot | yes, every restart (≈ 30 boots), 1 entry, it opens the slot |
| time from unlock to the read | 2.8–4.7 s on unthrottled boots (`unlocked_at` 8.0–12.7 s, read at 11–23 s uptime) |
| the same read from a unit **without** `KeyringMode=shared` (the test agent) | EACCES, as expected |
| S3 resume (`reencrypt --resume-only`) and S2-again, run with `systemd-run -p KeyringMode=shared` | `pw-from=keyring` in every run; no prompt needed |

**Verdict: CONFIRMED.** (Times on a throttled stick: see item 2.)

Notes for the design:

- `keyctl` is not in the M2 image yet (HO §8.4 already lists `keyutils`). The
  helper can also read the key without it (`guest/keyring.py`, the raw
  `keyctl(KEYCTL_SEARCH/READ)` syscall), which avoids a package if wanted.
- HO §4.3 P2 already says the helper must not unlink the entry (decisions
  C13); this test never unlinked it.
