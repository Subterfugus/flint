# W0.8 datashift: encrypt the plain root at first setup: results

**Status: in progress** (2026-12-11, started 17:50). Question: should Flint ship
the root UNENCRYPTED and encrypt it at the first start with
`cryptsetup reencrypt --encrypt --reduce-device-size 32M` (HO §13), instead of
re-encrypting a factory-keyed root in journal mode (HO §4.4)? cryptsetup
2.7.5 as in Debian 13, everything else as W0.3 (`tools/exp/handover/`).

| Item | Test | Verdict |
|---|---|---|
| 0 | how datashift encryption works (cryptsetup 2.7.5 source) | done, below |
| 1 | mechanics on the real image, initramfs | **works**: stock dracut/systemd-cryptsetup opens every mid-way state; one small initramfs step of ours |
| 2 | power cuts at every phase | **no data lost, but not safe as shipped by cryptsetup**: two windows need our own repair step (both proven) |
| 3 | torn writes | **nothing lost** (as safe as journal mode) |
| 4 | time and responsiveness | pending |
| 5 | start-up chain cost | listed: about 5–7 builder days, medium risk; the first key is the main change |

## Setup

- cryptsetup **2.7.5** in the guest (Debian 13 image `flint-DEV-20261211-090648.img`,
  read-only through overlays) and on the WSL host (Debian 13, same package
  `2:2.7.5-2`); source `cryptsetup-2.7.5.tar.xz` from
  `cdn.kernel.org/pub/linux/utils/cryptsetup/v2.7/`. Kernel 6.12.121 in the
  guest, QEMU 10.0, KVM in WSL2, the stick as `usb-storage` on `qemu-xhci`,
  at most two VMs.
- Harness copied from W0.3 (`hvm.sh`, `hctl.py`, `lib.sh`, `guest/latency.sh`,
  …): power cut = QMP `quit` on the K-th guest write into a byte range (QEMU
  `blk_co_pwritev` trace); torn write = the first 4 KiB block of the cut
  write keeps its first 2 KiB and gets 2 KiB of random bytes.
- The command under test, with Flint's LUKS settings (`env.sh` `DS_ARGS`):
  `cryptsetup reencrypt --encrypt --reduce-device-size 32M --sector-size 4096
  --label flint-root` plus `$FLINT_PBKDF_ARGS` (argon2id 512 MiB, 4
  iterations, 4 threads), split into `--init-only` (offline) and
  `--resume-only` (online, mounted), as the man page's example and HO §13 do.

## Item 0: how datashift encryption works (source)

Read in `src/utils_reencrypt.c` (`encrypt_luks2_init`, lines 492–647) and
`lib/luks2/luks2_reencrypt.c` (2.7.5). With `--reduce-device-size 32M` and no
`--header`:

1. **The header is built in a file first.** The CLI creates
   `LUKS2-temp-<uuid>.new` **in the current directory** (line 571), formats it
   there with `--offset` = half the reduction (16 MiB, line 587), halves the
   shift to 16 MiB (line 589) and sets `CRYPT_REENCRYPT_MOVE_FIRST_SEGMENT`.
   In an initramfs the command must therefore run in a writable directory
   (`/run`).
2. **Layout** (`reencrypt_set_encrypt_segments`, lines 1922–1985, its own
   comment): `[future LUKS2 header 16M][second data segment][gap 16M][first
   data segment 16M]`. The plain filesystem must end 32 MiB before the
   partition end. The first 16 MiB of plain data are copied to the last
   16 MiB of the partition (the "moved segment"); the rest stays where it is.
   Direction is **backward**: the hotzone that ends the device is done first,
   the moved segment last.
3. **Init order** (`reencrypt_init`, lines 3080–3175, and the CLI 620–640):
   exclusive open of the plain device (fails if mounted, line 3089),
   metadata in the temp file, `reencrypt_move_data` (16 MiB copied from the
   head to the end, lines 2405–2452), the requirement flag in the temp file,
   then `crypt_header_restore` writes the whole 16 MiB header (JSON copies and
   keyslot area) over the head of the device (line 635). Only from that write
   on is the plain filesystem gone from the head.
4. **Each hotzone is 16 MiB** (= the shift, lines 904–906) and is written
   16 MiB further on than it is read (`data_offset ± data_shift`), so **a
   hotzone's writes never touch its own source.** The source of the hotzone
   in progress is the target of the next one, which starts only after the
   metadata records this one as done.
5. **Recovery** (`reencrypt_recover_segment`, `REENC_PROTECTION_DATASHIFT`,
   lines 1687–1724): read the whole hotzone again from its source (the moved
   segment for the last hotzone) and write it again. No checksums, no
   journal: correctness rests on the source being untouched, which item 4
   above guarantees, **not** on sector writes being atomic. So a torn data
   write should always be repaired; contrast checksum mode, whose recovery
   compares each block's hash with the old and new ciphertext and leaves a
   torn block as it is (W0.3 round 3).
6. **Metadata**: two JSON header copies (primary at 0, secondary at 16 KiB)
   with sequence ids, written one after the other: a torn header write leaves
   the other copy valid. This is the same for every LUKS2 operation.

From this, the only step that does not have an untouched copy to recover from
is **the header write in `--init-only`**: once it starts, the head of the
plain filesystem (its superblock at 64 KiB and its first chunks) is being
overwritten, and the LUKS2 metadata only becomes usable when the header and
its keyslot are complete. Item 2 cuts it write by write.

### Two corrections and two additions to item 0, from the recorded writes

`rec.sh` records every write and flush of one whole run (guest kernel 6.12,
`usb-storage`, QEMU `blklogwrites`); `replay.py LOG map` prints the order:

```
0–127    copy of the first 16 MiB to the last 16 MiB        128 x 128 KiB
128–255  the new header over the head: entry 128 = both JSON copies and the start
         of the password keyslot, 129–130 = the rest of that keyslot, then filler
256      FLUSH  (the first one)
then per 16 MiB hotzone: JSON copy 1, F, copy 2, F, 128 data writes, F, copy 1, F, copy 2, F
13855–13861  last JSON update of the data pass; 13863–13990 random data over the saved
             copy; 13992–14031 wipe of the reencrypt keyslot; 14033–14039 final JSON
```

1. **The saved copy isn't flushed before the head is overwritten.**
   `reencrypt_move_data` has no `fsync`, and the recording shows none between
   entries 127 and 128. On a stick with a write cache the header could land
   and the copy be lost.
2. **The keyslots can't be changed while the encryption is pending.**
   `luksAddKey`, `luksChangeKey`, `luksUUID --uuid` and `config` answer
   "Operation incompatible with device marked for LUKS2 reencryption"
   (`lib/setup.c`: they call `onlyLUKS`/`onlyLUKS2`, which accept no
   `online-reencrypt` requirement). `luksKillSlot` does work, and will kill
   the only slot. So **the password that starts the encryption is the
   password until it has finished.**
3. `--init-only` together with the password derivation wrote 32 MiB and took
   2.1 s in the guest at full speed.
4. After the last block is encrypted only about 16 MiB of writes follow (the
   saved copy is overwritten, then 40 passes over a 4 KiB slot), not the
   ~550 MB of W0.3's re-encryption: there is no old key to wipe.

## Item 1: mechanics on the real image

`mkplain.sh` turns the dev image into a "shipped unencrypted" stick: partition 4
= the plain btrfs of W0.3's size (7.25 GiB) plus 32 MiB, no factory key, and a
prototype dracut module (`90flint-ds`). Its one service runs before
`cryptsetup-pre.target`; if the partition is a plain btrfs it runs
`reencrypt --encrypt --init-only --reduce-device-size 32M --uuid <fixed>` in
`/run`, then `udevadm trigger`. Everything after that is stock Debian 13:
`rd.luks.uuid=` makes systemd-cryptsetup ask for the password, and
`root=/dev/mapper/luks-<uuid>` is mounted.

- **First start (plain root):** header made in 2.1 s, prompt, unlocked, desktop
  up. The root runs on a two-piece plain mapping (`dmsetup table`: 16 MiB
  `linear` to the copy at the end, the rest `linear` in place).
- **Online resume on the mounted, in-use root** (usb-storage): `cryptsetup
  reencrypt --resume-only /dev/sda4` finds the active mapping by itself, rc 0,
  desktop running, then one `crypt` mapping, `req=none`, one argon2id slot.
  1 GiB file set and all of `/usr` identical, scrub clean.
- **Starts half-way through:** running (`t-real.sh cut`), table to follow.
- The mapped size stays 32 MiB under the partition until the next open, then
  grows by 16 MiB (final segment `dynamic`); phase G's `btrfs resize` covers it.
- `--init-only` needs the device unmounted (exclusive open) and a writable
  current directory (its temporary header is 16 MiB, in RAM under `/run`).
  Its argon2id derivation needs 512 MiB of RAM in the initramfs, as the
  unlock itself does.

## Item 2: power cuts

Two methods:

- **Live cuts in a VM** (`t-ds.sh`, `sweep.sh`): the second stick of a running
  guest, QMP `quit` when the K-th write to a range is seen, then recovery and
  comparison on the host. The cut takes effect tens to a
  few hundred writes after its trigger (QEMU's trace file is buffered), so it
  can't aim at a window of three writes. Rows "at 0..16M#1" of the first sweep look like cuts at the
  first header write; by the time QEMU had stopped, the keyslot had been
  written too. The rows aimed at the last hotzone mostly landed after it.
- **Exact replay** (`rec.sh`, `t-replay.py`): the recorded writes are applied
  one by one to a pristine copy, stopped at write K, and the stick as it
  would be at that moment goes through the next start's steps:
  `ds-guard.py state`, `cryptsetup open` (runs cryptsetup's recovery), the
  **whole 1501 MiB filesystem compared bit for bit** with the pristine one,
  and for a sample the resume to the end and a second comparison.

| Phase | Live cuts | Exact cuts | Opens with the password | Data | Finishes by itself |
|---|---|---|---|---|---|
| `--init-only`, copying the head to the end | 3 | 10 | still a plain btrfs | identical | yes: run `--init-only` again |
| `--init-only`, header write, **before the password keyslot is complete** (entries 129, 130) | not hit | 2 | **NO** | the head is overwritten; a whole copy sits at the end | **no: locked out** without our own step |
| `--init-only`, rest of the header write | 5 | 16 | yes | identical | yes |
| first hotzone and its metadata | 6 | 27 | yes | identical | yes |
| middle of the data pass | 3 | 33 | yes | identical | yes |
| last hotzone and its metadata | 3 (late, see above) | 24 | yes | identical | yes |
| **after the last hotzone, before the final metadata** (13859–14036) | 6 | 27 | yes | identical | **no: stuck**, `--resume-only` fails |
| during and after the last metadata copy | 0 | 4 | yes | identical | yes |

(Live "first hotzone" includes the 3 cuts in its metadata. Torn-write rows are
in item 3. One live row of the first sweep says DAMAGE: two copies of the same
btrfs were mounted on the host at once, which the kernel refuses; the harness now
takes turns and the repeat was clean.)

In all: 284 different exact states in which writes arrived in order (143 cut,
141 torn), **all recovered with identical data**, window A and B with our repair
steps below; and 4 with the unflushed copy lost, all damaged (window A).

**Window A: locked out for three writes of the header.** Entry 128 puts a
valid LUKS2 header on the stick; the key it needs is only complete with
entry 130. A cut in between (384 KiB: about 30 ms on a cheap USB 3 stick,
75 ms on USB 2) leaves a stick that says "LUKS", refuses every password, and
has no filesystem at its head. With a cache that reorders writes (point 1
above) the window is the whole header write, 1.4–3.5 s, and the damage is
real: in 4 of 4 replays with the unflushed copy lost, the first 16 MiB were
gone (the password opened 3 of the 4, onto a filesystem with no superblock).
**Fix, prototyped and proven** (`ds-guard.py`): before `--init-only`, copy the
head to the end ourselves and flush (`precopy`; cryptsetup then writes the
same bytes again), and at every start, if no key opens the header, the saved
copy has a valid btrfs superblock and the 16 MiB in front of it are still
zero, put the head back and start over (`restore`). It brought back the
identical filesystem in 4 of 4 states of the window (2 clean cuts, 2 torn), and
with `precopy` done first the 4 reordered cases came back too. `restore` itself
can be cut anywhere and run again (16 cuts, each with a torn write; in 2 of them
8 KiB of junk stays in the first 16 KiB of the partition, which btrfs never
reads).

**Window B: the encryption can't be completed.** After the last block is
encrypted, cryptsetup first records "one encrypted segment", then overwrites
the saved copy and only then drops the `online-reencrypt` requirement. A cut
in between leaves a stick that works (password opens, data identical) but on
which `reencrypt --resume-only` always ends with "Failed to set device
segments for next reencryption hotzone." (exit code 1): 22 of 22 resumes in
the exact replay, 7 of 7 live ones. `cryptsetup repair` returns 0 and changes
nothing. The password could then never be changed, and up to 16 MiB of plain
system data stays at the end of the partition. The window is about 16 MiB of
writes: 0.3 s on a good stick, 1.4 s on a cheap one, 3 s on USB 2 (plus the
flushes). **Fix, proven:** W0.3's key-less finisher, extended to wipe the
saved copy first (`guest/ds-finish.py`): finished the stick and left the data
identical in 22 of 22. This looks like an upstream bug (the resume should
treat "nothing left to do" as success) and is worth reporting with W0.3's.

**Verdict:** cryptsetup's own recovery loses nothing during the data pass, but
it isn't enough at the two ends. With `ds-guard.py` and `ds-finish.py` every
tested state recovers.

## Item 3: torn writes

In each "torn" state, write K arrived in part: its first half is new, then one
4 KiB block is half new and half random bytes, the rest is old.

| Where the torn write was | Exact replays | Live | Result |
|---|---|---|---|
| copying the head to the end | 9 | 1 | plain filesystem untouched |
| header write, JSON or keyslot (entries 128, 129) | 2 | – | `restore` (window A), then identical |
| header write, from entry 130 on | 16 | 1 | identical |
| data and metadata, first / middle / last hotzone | 84 | 8 | identical |
| after the last hotzone | 30 | 1 | identical (then window B's finisher) |

**Datashift sits with journal mode, not with checksum mode** (W0.3: checksum
lost the torn block 8 of 8 times, journal 0 of 8). The reason is in the source
(item 0, points 4 and 5): while a hotzone is written, its plain source is
still whole 16 MiB lower down, and recovery writes the whole hotzone again
from there. It doesn't ask which blocks arrived. Checksum mode has only the
hash of the old block and no copy of it, so a block that matches neither the
old nor the new ciphertext can't be rebuilt.

## Item 5: what would change in Flint (a list, nothing built)

**The first key decides the shape.** HO §13 imagined a random first key that
the user's password replaces later. cryptsetup refuses to add or change a key
until the encryption has finished (item 0, point 2), so a random key would
have to sit on the stick through the whole of phase S, and every restart in
phase S would be without a password check. Better: **start the encryption with
the user's own password, at the check start** (today's proof boot). The stick
is still plain while the wizard asks for language and password; the check
start asks for the password in the initramfs, compares it with the one chosen,
and only then runs `--init-only` with it. A mistyped or untypeable password
then costs nothing: the stick is still plain and the wizard comes back. There
is never a factory key.

To compare, phase A can leave a small LUKS2 file on `/boot` holding a keyslot
with the chosen password and Flint's own argon2id settings; the initramfs runs
`cryptsetup open --test-passphrase` on it and deletes it afterwards. It is
exactly as hard to attack as the stick's own keyslot.

| Part | What changes | Difficulty | Risk |
|---|---|---|---|
| `build.sh` | root partition stays a plain btrfs; partition = filesystem + 32 MiB (now + 16 MiB LUKS header); no `cryptsetup luksFormat`, no factory key; GPT type 8300 | small (half a day) | low |
| Factory key | `/etc/flint/factory.key`, `90-flint-factory-key.conf`, the hook's "key is present" check and the key's removal in housekeeping all go | small | low |
| Initramfs, new step "start encrypting" (with the first real start's password question) | at the check start: ask (Plymouth, `systemd-ask-password --keyname=cryptsetup`, so the unlock that follows doesn't ask twice), compare, `precopy`, `--init-only --uuid U --use-random`, hand over to systemd-cryptsetup. Prototype: `90flint-ds` in `mkplain.sh`, without the question | **medium–large (2 days)** | **medium**: the one step that can lose the stick; needs window A's guard and cut tests in all three firmware modes |
| Initramfs, `ds-guard.py` `restore` | on every start while setup is armed, before the unlock | small (prototype exists) | low–medium |
| Initramfs, plain root | the same menu entry must start a plain, a half-way and a finished stick, because a cut can fall between the header write and the GRUB change. So the step must look at the disk, not at the menu entry: if it is still plain, map it under the same name (`dmsetup create luks-U`, linear) so `root=/dev/mapper/luks-U` is always right | small–medium (half a day) | medium |
| GRUB (`05_flint`) and command line | setup entry without `rd.luks.key=`; check entry gains the "start encrypting" flag; `root=/dev/mapper/luks-U` in place of `root=UUID=` while setup is armed; normal entry unchanged afterwards | small | low |
| Phase A (A3) | steps 2–3 (slot handling with the factory key) go; new: write the comparison file. Step 3a: the LUKS UUID is only *chosen* and put in `grub.cfg`; `cryptsetup luksUUID` and its crash window go | small, mostly deletion | low |
| Phase P | P4 (delete the factory slot) goes; "proof ok" = the header exists | small, deletion | low |
| Phase S, S1–S4 | S2 = `reencrypt --resume-only` from the start, the same command as after a cut. The segment-0 digest rule, `vk_digest` and the S3 table go: requirement set = resume, not set = done. S4 checks the same end state | small, mostly deletion (half a day) | low |
| Finisher (S3a) | still needed, for window B: W0.3's tool plus the wipe of the saved copy (`ds-finish.py`). Shorter window, and a missed run no longer locks anyone out | small | low |
| Phase G (grow) | must run after the finisher; the open device is 16 MiB smaller than it can be until the next start (`cryptsetup resize` covers it) | small | low |
| Checks and HO tests | a third start-up state (plain / half-way / encrypted) in `uefi-sb`, `uefi`, `bios`; HO-2, HO-3, HO-4 rewritten for the new cut points | medium (1–2 days) | – |
| Security text (HO §9) | gets shorter: no public volume key, ever. New to say: what was written while plain (language, keyboard, the comparison file) can stay in remapped flash | small | low |

**W0.3's four fixes:**

| W0.3 fix | With datashift |
|---|---|
| the extra S3 row for an early unbound keyslot | **not needed**: no second keyslot is ever made |
| the key-less finisher in the initramfs | **redo**: same idea and tool, plus the wipe (proven here) |
| `--resilience journal` | **not needed**: datashift has its own protection and the mode can't be chosen |
| own LUKS and `/boot` IDs in phase A | **half**: `/boot` as before; the LUKS UUID is simply chosen when the header is made |

**The smaller download is mostly a mistake in HO §13.** The factory root is
already compressed (`zstd:1`), so compressing it again gains little. Files from
the image (753 MB of `/usr`, stored the way btrfs stores them, 409 MB) shrank
by 14 % with `zstd -3` and 16 % with `zstd -19`. So a download of about 5 GB
becomes about 4.2–4.3 GB, not 2.5–3 GB, probably still three parts.
