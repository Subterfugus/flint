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

ITEM1_PLACEHOLDER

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
