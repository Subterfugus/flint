# W0.3 online re-encryption, grow, keyring: results

**Status: complete.** Date 2026-12-11. The design changes are in the last
section.

| Item | Test | Verdict |
|---|---|---|
| 1 | interrupted online re-encryption (HO-2, HO-3) | **FAILED as written**, three proven fixes: an S3 row for the early unbound slot, a key-less finisher in the initramfs, journal resilience (R2) |
| 2 | time and responsiveness (HO-1) | **CONFIRMED with changes**: journal mode about 5 min (good USB 3), 25–31 min (cheap USB 3), about 68 min (cheap stick on USB 2: over 30 min, mitigations given) |
| 3 | keyslots through re-encryption | **CONFIRMED** with two text corrections (slot number 0, priority reset) |
| 4 | data under the old key afterwards | **CONFIRMED** for everything software can see; remapped flash can't be checked |
| 5 | grow a live stick (HO-8) | **CONFIRMED** (32 GiB with cuts, 64 and 256 GiB) |
| 6 | counterfeit sticks (HO-13) | **FAILED as written** (odd wrap destroys the root); the stride probe is proven |
| 7 | two sticks from one image (HO-17) | **FAILED as written** (0 of 6 clean starts); own LUKS and `/boot` IDs in phase A proven (4 of 4) |
| 8 | setup service reads the boot password (HO-7) | **CONFIRMED** |
| Extra A | keyring read on a slow stick | **CONFIRMED** with margin |
| Extra B | a typed password that doesn't unlock | no product fault |

## Setup (all items)

**Image:** private copies of `flint-DEV-20261211-055117.img` (integrated
`m2-integration`; item 1 round 1, items 3–6, 8) and, after WSL was restarted,
of the rebuilt `flint-DEV-20261211-090648.img` (`c48ada3`; item 1 rounds 2–3,
items 2 and 7, Extras A and B), each turned into a "shipped" stick by
`mkbase.sh` with the same geometry:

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
`device_del stick-dev`; "kill" is QMP `quit` (power cut). Speeds for items 1,
3–8 are QEMU `throttling.bps-read/-write` on the stick (bandwidth only; item 2
uses the `flash-*` profiles defined there, which also model small writes and
stalls):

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

### Harness notes

What went wrong in the harness, so nobody mistakes it for a finding:

- **QEMU's monitor stalls under I/O load.** With a throttled usb-storage stick
  and the host disk busy (two VMs, each rewriting 7 GiB), QMP sometimes didn't
  accept a connection or answer within 10 s. Typed keys were then lost or
  arrived with a modifier still held, and the boot sat at the prompt. Round 1
  worked around it by booting the kept disk again (`t-resume.sh`). Round 2's
  `hctl.py unlock` releases every modifier before typing, does not count a
  monitor failure as a typing, checks for the agent before each retype and
  gives up only after 420 s; `t-interrupt.sh` retries the first boot once. On
  any restart failure it now saves the header and **opens it on the host with
  the password** (`cryptsetup open` read-write via `qemu-nbd`), so a harness miss
  ("OPENS … harness missed") can't be confused with a lockout ("does NOT open").
- **Correction (round 3): the "stalls" were the harness's own leak.** On
  13:26 a stuck boot was inspected live: QEMU's main loop was idle in
  `ppoll`, and its QMP socket had one established client, the harness's own
  `hctl.py unlock` (`ss -xp`), plus a full listen backlog. `vm-ctl.py`'s `QMP`
  opens the socket in `__init__`; when QEMU greets slowly (host busy), the
  timeout raises before `with` owns the object, and the half-open connection
  lives on until Python's cycle collector runs. QEMU serves one QMP client at
  a time, so every later connect got EAGAIN and the typed password never
  arrived. `hctl.py` now closes the socket when a connect fails (commit
  `9adaaff`), and `t-reenc.sh` retries a lost boot once and never leaves a VM
  behind. Every "harness missed" restart above fits this; none of them is a
  product fault (each header opened on the host).
- **Screenshots** (`screendump`) straight to `/mnt/c` stalled QEMU's main loop
  for seconds; they now go to a local file and are copied afterwards.
- **`nbd` partitions** sometimes weren't readable for a moment after
  `qemu-nbd --connect`; one synthetic run read an empty header that way
  (below, A1). `nbd_attach` now waits until `p1` reads.
- Lost restarts in round 2 (a4, b2, b6 first runs): every header opened on the
  host afterwards, so all were harness misses, and each point was run again.

(Sections for each item follow.)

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
| **end kill (journal)** | same | **stranded** | **password refused** | —³ | — |

¹ The harness's first restart attempt didn't get past the prompt (its typed
keys were lost: stuck modifier keys, a QEMU monitor that stopped answering
under load; see "Harness notes"). `t-resume.sh` then booted the kept disk:
it unlocked with one typed password in 24–28 s.
² `guest/luks-finish.py finish`, see below.
³ This disk was deleted before the finisher was tried on it, and round 1's
p99.9 pull (journal) result line was lost with `results.txt` when WSL was
restarted. Both points are covered with the finisher in round 2 (rows 10
and 15: journal mode, cut after 100 %, recovered by the password alone).

S2 itself on an unthrottled stick: 37.8 s for 7.25 GiB; full times in item 2.

**Data.** Every run that unlocked ended with all 507 file-set files and all
126,167 `/usr` files matching their SHA-256, `btrfs scrub` 0 errors, one
keyslot (argon2id 524288/4/4), one `dynamic` segment, no requirement. HO-3's
question: **0 `damaged`** in 12 cuts during the data pass (8 checksum kills or
pulls inside the run, 3 header-area kills, 1 journal pull). That is fewer than
HO-3's 10 + 10; round 2 adds 16 more and round 3 another 21 on a synthetic
stick. QEMU's write path never tears a 4 KiB write, so torn sectors are
simulated in round 3 (a torn block written by the harness after the cut);
real sticks' tearing could not be tested.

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
behind. (Shown by the finisher runs below: after it rewrites only the JSON,
the password opens the volume with the new key alone and every checksum and
the scrub are clean, which can only be true if every block was already
re-encrypted.)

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
  checks on the host that the header is stranded, restarts. Round 1's result
line for this run was lost with `results.txt`; round 2 (below) proves the
same module on the real boot six times (rows 9, 10, 12–15): the user typed
only the password and the stick finished by itself.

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

### Round 2: re-verification on the fixed stick (job 2)

**Setup.** Image rebuilt: `flint-DEV-20261211-090648.img` (m2-integration
`c48ada3`), `mkbase.sh` → same geometry as round 1 (P4 7440 MiB at sector
3,149,824, btrfs 7,784,628,224 B, 5.9 GB used). `mkfix.sh` → `base-fix.qcow2`,
the stick with both fixes, as the design would ship them:

- the **key-less finisher in the initramfs** (`95hxfinish`, as in round 1,
  with finisher v2, below). Initramfs 139 MB before, 136 MB after;
  `dracut -f` 21 s;
- the **fixed S3, run automatically at every start** (`hx-s3.service`:
  `After=local-fs.target`, `KeyringMode=shared`, armed while
  `/var/lib/hx/s3-armed` exists, as setup mode would be). It gets the password
  from the keyring (P2), applies the fixed table, runs `--resume-only` / S2
  again / nothing, and disarms itself at `reencrypted`.

`t-interrupt.sh` (default base `base-fix.qcow2`) runs S2 at good-usb3 on the
mounted root, cuts it, reads the header on the host (read-only), boots again
and types **only the password** at the Plymouth prompt. Everything after that
is automatic; the harness only waits for `S3-AUTO END` and then runs
`verify.sh` (all file-set and `/usr` SHA-256, `btrfs scrub`, LUKS summary).
"Clean" below means: 0 bad files, scrub 0 errors, one keyslot (argon2id
524288/4/4), one `dynamic` segment, no requirement, digest ≠ the factory
`vk_digest`. Restarts run unthrottled.

| # | Point (method, mode) | Where the cut landed | Header after the cut | Restart (password typed once) | What ran by itself | Data |
|---|---|---|---|---|---|---|
| 1 | `t1` kill | 2.3 s after start (new keyslot being made) | not started, 1 slot | unlocked, 22 s | S3 → S2 again, 61.5 s | clean |
| 2 | `first#1` kill | the first header write (P4+32 KiB, new keyslot area) | not started, 1 slot | 26 s | S2 again, 87 s | clean |
| 3 | `t4` kill | 4.4 s | not started, 1 slot | 21 s | S2 again, 134 s | clean |
| 4 | `first#3` kill | the 3rd header write (P4+0, the primary JSON, 4 KiB) | not started, 1 slot | 32 s | S3 → S2 again, 86 s | clean |
| 5 | `p1` kill | 8.3 % (45 s) | in progress (requirement, slots 0, 1, 2) | 23 s | `--resume-only`, 51 s | clean |
| 6 | `p30` pull | 33.3 % (97 s) | in progress | 29 s | `--resume-only`, 38 s | clean |
| 7 | `hdrA@50` kill | a primary-JSON write after 50 % | in progress | 106 s¹ | `--resume-only`, 17 s | clean |
| 8 | `hdrB@70` kill | a secondary-JSON write after 70 % | in progress | 106 s¹ | `--resume-only`, 9 s | clean |
| 9 | `kslot@85` kill | the wipe of the 16 MiB reencrypt-keyslot area (P4+2.9 MiB) | **stranded** (round 1's lockout) | 34 s, **finisher ran in the initramfs** | S3: reencrypted | clean |
| 10 | `kold#40` kill, journal | the 40th write of the wipe of the **old** password slot (P4+421,888) | **old slot half-wiped, still bound** (the third lockout state, below) | 27 s, **finisher v2 ran** | S3: reencrypted | clean |
| 11 | `kold#40` kill, checksum | the 40th write of the old-slot wipe (P4+421,888) | old slot half-wiped, still bound | unlocked at 66 s after power-on, **finisher v2 ran** (dropped slots 1, 2) | S3: reencrypted | clean |
| 12 | `p99` pull | 100 % (209 s) | stranded | 27 s, finisher | S3: reencrypted | clean |
| 13 | `end#1` kill | 1st header-area write after the 100 % line | stranded | 27 s, finisher | S3: reencrypted | clean |
| 14 | `end#2` kill | 2nd | stranded | 29 s, finisher | S3: reencrypted | clean |
| 15 | `p99.9` pull, journal | 100 % (322 s) | stranded | 27 s, finisher | S3: reencrypted | clean |
| 16 | `p50` reboot (`systemctl reboot`) | 40.8 s, 33 % (mid-hotzone) | in progress (5 segments) | **the shutdown had not reached the firmware after 300 s**; the harness then cut power. On the restart the **first correct password was refused** (`LUKS2 reencryption recovery failed … Passphrase incorrect?`), the second opened it (66 s) | `--resume-only`, 39 s | clean |

¹ The harness retyped (QMP stalls, see harness notes); one password was
enough once the keys arrived.

**Reboot during S2, repeated** (row 16's hang): `p30` reboot again, in
checksum mode (shutdown reached the firmware 15 s after `systemctl reboot`,
header at a clean hotzone boundary, the first password opened it,
`--resume-only` 28 s, clean) and in journal mode (6 s, the same, 71 s,
clean). So 1 of 3 reboots during S2 hung (checksum, default 617 MiB hotzone;
its header was cut *inside* a hotzone, 5 segments, which a SIGTERM'd
cryptsetup does not leave), and the one journal reboot was clean. Without a
console log the hang's cause is open; the first refused password after it
is the only other place a correct password was refused in this work. In
journal mode a refused password would re-prompt (`tries=0`) and the next
attempt opens it, as here. W2.3 should repeat reboot-during-S2 ten times in
journal mode (HO-3's list has no reboot point).

Lost or uncut runs, kept for the record: `p30` pull, `hdrB@70` and `p50`
reboot each lost their first restart to the harness; the host check opened
every one of those headers with the password, and each point was run again.
`kold` without `#K` (checksum and journal) and three lane-S runs (`first#3`,
`first#4`, `kold`) ran **uncut**: the first two through a trace-reader bug,
the last three through a broken `hctl.py` commit (`ebd0732`, fixed in
`c39dcc9`). They count as nothing here; their reruns are rows 4, 11 and 16.

**Round-1 lockouts, re-checked:** the first round-2 runs of `kslot@85` (b3)
and `end#1` journal (a7), made before finisher v2, both cut in the old-slot
wipe and locked out. b3's saved header, refused before, opens after finisher
v2 (offline: `open --test-passphrase` rc 0, old slot and reencrypt areas
zeroed; an untouched not-started header is still refused by the finisher). On the real boot the same state
(row 10) recovers with nothing but the password.

**The third lockout state (found in round 2, fixed).** After the data pass,
cryptsetup 2.7.5 finishes in this order (measured write by write on the
synthetic stick, below):

1. ~80 writes (≈10 MB) over the **old password slot's** 252 KiB area: a
   multi-pass wipe, *while the JSON still binds that slot to the old digest*;
2. one JSON update: old slot gone, requirement still set (the round-1
   *stranded* state);
3. ~4,260 writes (≈540 MB) over the 16 MiB reencrypt-keyslot area;
4. the final JSON (requirement and backup segments gone).

A cut in step 1 leaves the old slot's key material half overwritten while the
JSON still says it holds the old key, so the password opens nothing
(`Keyslot … unusable`), and round 1's finisher refused it ("a keyslot still
holds the old key"). **Finisher v2** (`guest/luks-finish.py`, commit
`c4de6f5`) finishes whenever the one data segment is the final layout under
the `backup-final` digest and that digest has a keyslot: it keeps only that
digest's luks2 slots, drops every other slot (old password, `reencrypt`),
writes both header copies (seqid + 1) and zeroes the dropped slots' areas. It
still refuses everything else (no requirement; two data segments = still
re-encrypting; data segment not the final layout), so it stays safe to run at
every start of a setup-mode stick.

**How long the user is exposed.** Steps 1–3 last ≈550 MB of writes after the
progress bar shows 100 %: ~9 s at 60 MB/s, ~37 s at 15 MB/s, ~90 s at
6 MB/s. Without the finisher, a pull or power cut anywhere in that window
locks the user out of an intact stick (the password is refused forever at the
prompt). With it, every cut in the window recovered: 6 on the real image
(rows 9, 10, 12–15) and every synthetic point from the first old-slot write
to the last JSON write (round 3, below).

### Round 3: synthetic stick, write counts and torn writes (HO-3, decision R2)

**Setup.** `t-syn.sh`: a 1.5 GiB stick built like `build.sh` (LUKS2,
aes-xts-plain64, 4 KiB sectors, factory slot killed, the user's argon2id slot),
btrfs with 600 MiB of random files and 3,000 small ones, attached as a second
usb-storage stick (good-usb3 bandwidth) to a VM running the dev image; the
mapping is open and mounted in the guest, so S2 is online, exactly as §4.4
writes it. A cut is a power cut on the K-th guest write into a range (QEMU
trace). **Tear**: after the cut, the first 4 KiB block of the cut write keeps
its first 2 KiB and gets 2 KiB of random bytes, a sector write that was not
atomic (QEMU itself never tears a write). Recovery on the host: the finisher,
`cryptsetup open` with the password (cryptsetup's own hotzone recovery), the
fixed S3, then the file checksums, `btrfs scrub`, and (added in this round)
the torn block's plaintext under the final key compared with its plaintext on
the pristine stick, because scrub only checks blocks btrfs uses.

**Where S2 writes** (whole runs, no cut, QEMU trace):

| Mode | S2 time (1.5 GiB) | Data area | Header area (16 MiB), whole run | Header area after the 100 % line |
|---|---|---|---|---|
| checksum | 44 s | 12,142 writes, 1,517 MiB (**128 KiB each**) | 5,201 writes, 641 MiB | 4,847 writes, 604 MiB |
| journal | 74 s | 12,155 writes, 1,517 MiB | 18,409 writes, 2,154 MiB (the journal: every hotzone written twice) | 4,427 writes, 552 MiB |

After the progress bar shows 100 %, cryptsetup still writes about 600 MB into
the header area: the multi-pass wipe of the old keyslot areas (item 1 round
2). That is a fixed cost of every S2, whatever the root size (item 2).

**Torn writes:**

| Mode | Cuts with a torn write | Data after recovery | Torn block |
|---|---|---|---|
| journal | 8: data writes #40, #300, #700, #1100, #1400; header-area writes #6, #20, #60 | all clean (0 bad files, scrub 0 errors, one slot, final key) | restored to its original plaintext in all 4 data cuts that had the check (#300–#1400) |
| checksum | 8: the same points; then 8 more data cuts with the check (#40, #200, #300, #700, #900, #1100, #1250, #1400) | files and scrub clean (each torn block lay in space btrfs did not use) | **wrong in 8 of 8**: after recovery the torn block decrypts to random bytes, not its original plaintext |

**The final phase, cut write by write** (checksum, no tear; the lockout
window of round 2):

| Cut | Where | Header after the cut | Password alone | After the finisher |
|---|---|---|---|---|
| `at:old-slot#1` | 1st write of the multi-pass wipe of the old password slot (P1+290,816) | requirement set, old slot still bound to the old digest, half wiped | **refused** | finished (dropped slots 1 and 2), opens, clean |
| `at:old-slot#40` | 40th write of that wipe | same | **refused** | same |
| `end#1` | 1st header-area write after the 100 % line | stranded (old slot gone, requirement set) | **refused** | finished (dropped slot 2), opens, clean |
| `end#3` | 3rd | stranded | **refused** | same |
| `end#6` | 6th | stranded | **refused** | same |

"Clean" = 0 bad files, scrub 0 errors, one keyslot under the final key, no
requirement. Every point tested, from the first old-slot write to the last
JSON write, locks a stick without the finisher and recovers with it.

**Torn writes, what it means.** In checksum mode cryptsetup recovers the
hotzone by comparing each block's checksum with the old and the new
ciphertext. A torn block matches neither, so it is left as it is and later
decrypted under the new key: 4 KiB of garbage. On the synthetic stick those
blocks happened to be unused, so the file checksums and scrub stayed clean.
What a torn block costs depends on where it lands: in free space, nothing
(btrfs writes before it reads); in a file or in metadata (5.68 of the
shipped root's 6.71 GB are allocated), S4's scrub finds an uncorrectable error or
repairs metadata from its second copy, and an uncorrectable one means
`damaged`, screen 8, write the stick again; in a NOCOW file (journald's logs
on btrfs) nothing notices. In journal mode the hotzone's
plaintext is in the journal, so recovery rewrites the torn block correctly
(4 of 4 checked). QEMU cannot tell whether a real stick tears a 4 KiB write
on power loss; NAND pages are 4–16 KiB and cheap controllers give no
guarantee, so the risk cannot be ruled out.

**Resilience mode (decision R2): journal.** R2 says setup switches to
journal mode if HO-3 shows any damage with the chosen mode. Checksum mode
damaged the torn block in 8 of 8 cuts; journal mode restored it every time.
The handover must run S2 with `--resilience journal`. Its cost in time is in
item 2 (about twice as long on a cheap stick). Its small hotzone (about
15 MiB, set by the journal's size) also keeps the desktop usable, which
checksum mode with its default 617 MiB hotzone does not.

*The alternative, for the owner to weigh:* checksum mode with
`--hotzone-size 16M` was the fastest and smoothest run on a cheap stick
(16.5 min, `fsync` p95 1.7 s, item 2). Its cost is the torn-block case
above: on a stick that tears a sector when the power goes, an interrupted
S2 can end at screen 8 (a used data block). R2 as written rules it out.

**Item 1 verdict: FAILED as written, fixed by three proven changes:** the
S3 row for the unbound early slot, the key-less finisher for cuts after the
data pass, and journal resilience instead of checksum. With the fix for its
state in place, every cut tested (22 real-image cuts in round 1, 16 in round 2,
29 synthetic in round 3) ended with the password opening the stick
and S2 finishing by itself; the data was intact in every cut except the
checksum-mode torn blocks, which journal mode fixes.

## Item 2: time, and whether the desktop stays usable (HO-1)

**Question (HO-1).** How long does S2 take on the shipped root (P4 7440 MiB,
btrfs 7.25 GiB) on ordinary USB flash drives, including poor ones, and do the
screens stay usable while it runs (decision 3: the wizard asks the personal
questions during securing)?

**What the sticks are like (sources).** Flint runs from an ordinary USB flash
drive. Measured figures for common current sticks:

| Stick | Sequential write | 4 KiB random write | Source |
|---|---|---|---|
| Samsung BAR Plus 128 GB (USB 3.1) | 66 MB/s (CrystalDiskMark SEQ1M), 35 MB/s for the 64 GB model | — | ssd-tester.com/samsung_bar_plus_128GB.html, …_64gb_usb_3_1.html |
| SanDisk Extreme Pro 128 GB (USB 3.1) | 221 MB/s read (hdparm) | 11.5 MB/s | jeffgeerling.com/blog/2020/fastest-usb-storage-options-raspberry-pi |
| Kingston DataTraveler Exodia (USB 3.2 Gen 1) | 20 MB/s (Kingston's figure); 14 MB/s measured (CrystalDiskMark) | 0.21 MB/s at QD1 (50 IOPS), 0.44 MB/s at QD32; 0.11 MB/s (AS SSD, 128 GB) | ssd-tester.com/kingston_datatraveler_exodia_256gb.html, …_128gb.html; izreview.com (Exodia 32 GB) |
| SanDisk Ultra USB 3.0 16/32 GB | 19 MB/s; **sustained 15.9 / 23.4 MB/s** | **0.08 MB/s** (≈20 IOPS) | usb.userbenchmark.com (SanDisk Ultra USB 3.0 16 GB, 32 GB) |
| SanDisk Ultra Flair 128 GB | — | 0.63 MB/s | goughlui.com 2018 review |
| SanDisk Ultra Dual m3.0 128 GB | peak 22.5, **sustained 15–18 MB/s** | — | goughlui.com 2018 review |
| SanDisk Cruzer Blade 32 GB on USB 2 | 27 MB/s read; 10.7 MB/s write (ATTO 64 MB); older 14–15 GB units 3–6 MB/s | — | hwpure.com (Cruzer Blade 32 GB); usbspeed.nirsoft.net |
| SanDisk Ultra (USB 2 generation) | 31.7 MB/s read, **2.5 MB/s write** | — | cdrlabs.com review |

Two things matter beyond the sequential speed. Cheap sticks write small random
blocks at 0.1–0.6 MB/s (20–150 IOPS), and they slow down or pause during long
writes (sustained well under peak; heat; garbage collection).

**Profiles used** (`env.sh`, `hvm.sh`, `hctl.py`):

| Profile | Stands for | Read | Write | Every write costs at least | 4 KiB random write this gives | Stalls |
|---|---|---|---|---|---|---|
| `flash-good` | a good USB 3 stick (BAR Plus class) | 150 MB/s | 60 MB/s | 1/457 s | 1.8 MB/s | none |
| `flash-cheap` | a typical cheap USB 3 stick (Exodia, SanDisk Ultra) | 90 MB/s | 12 MB/s | 1/91 s | 0.37 MB/s | all I/O stops 2 s every 30 s |
| `flash-cheap-usb2` | a cheap stick in a USB 2 port (Cruzer Blade, old Ultra) | 25 MB/s | 5 MB/s | 1/38 s | 0.15 MB/s | all I/O stops 4 s every 30 s |

"Every write costs at least" is QEMU `iops-write` = write ÷ 128 KiB with
`iops-size` = 128 KiB: a stream of 128 KiB or larger writes runs at the
sequential speed, and a 4 KiB write costs as much as a 128 KiB one, which
gives the random-write rates in the table. Stalls are applied from the host
(`hctl.py stalls`: the throttle drops to 4 KiB/s for the stall). The guest
sees the stick as SuperSpeed `usb-storage` (one command at a time, the way
a USB stick without UAS works), `max_sectors_kb` 1024.

*A first model was wrong and its runs are not used:* it charged every write
under 1 MiB as a random write. S2 writes 128 KiB requests (the synthetic
count below: 12,142 writes for 1,517 MiB), so it slowed S2 to 1.1 MB/s on
the cheap-USB2 profile (a data pass of about 2 hours), which real sticks don't
do for sequential writes. Only the slow-boot runs (Extra A) used it, as an
upper bound.

**Setup.** `t-reenc.sh NAME PROFILE RESIL`: boots `base.img` (one password
slot, release command line) with the stick as usb-storage, applies the
profile with its stalls, starts `guest/latency.sh` (every second: an uncached
4 KiB read from the file set, and a 4 KiB write + `fdatasync` on the root;
every fifth second an uncached read of a whole 1–8 MiB file, which is what
starting a program or opening a document costs), runs S2 exactly as §4.4
writes it, records the phases from `--progress-json`
(`guest/progress-times.py`), takes screenshots, then `verify.sh`.
`STOP_AT=N` stops a run at N % for rate samples (used for the mitigations).

**Times** (full S2 runs on the 7.25 GiB test root, one run each, then
`verify.sh`: every run clean, one argon2id slot, no requirement). "After
100 %" = from the last progress line to the command's exit (the old-slot and
reencrypt-slot wipes and the last header writes, about 600 MB of writes,
round 3). "Shipped" scales the data pass to the real image's root: the
measured dev image holds 4.83 GB in 5.68 GB of allocated chunks, so the
build-plan recipe (allocated + 1 GiB) gives a 6.71 GB root without this
test's 1 GiB file set.

| Stick | Mode | S2 total, 7.25 GiB | Data pass | First progress line | After 100 % | Shipped root 6.71 GB (projected) |
|---|---|---|---|---|---|---|
| good USB 3 (`flash-good`) | checksum | **3.7 min** (222 s) | 200 s, 38.9 MB/s | 17 s | 21 s | 3.2 min |
| good USB 3 | journal | **5.3 min** (316 s) | 298 s, 26.1 MB/s | 1 s | 18 s | 4.6 min |
| cheap USB 3 (`flash-cheap`) | checksum | **18.6 min** (1114 s) | 1002 s, 7.8 MB/s | 68 s | 112 s | 16.3 min |
| cheap USB 3 | journal | **35.9 min** (2154 s) | 2056 s, 3.8 MB/s | 3 s | 98 s | **31.2 min** |
| cheap USB 3 | checksum, `--hotzone-size 16M` | **16.5 min** (990 s) | 922 s, 8.4 MB/s | 2 s | 68 s | 14.4 min |
| cheap stick, USB 2 port (`flash-cheap-usb2`) | checksum | **41.7 min** (2499 s) | 2293 s, 3.4 MB/s | 182 s | 206 s | 36.4 min |
| cheap stick, USB 2 port | journal | about **78 min** (projected from the first 25 %: 1128 s) | 1.73 MB/s | 8 s | ~200 s (as checksum) | **about 68 min** |

Journal mode writes every hotzone twice (journal, then data; round 3 counts
2,154 MiB of header-area writes for a 1.5 GiB stick), so its data pass is
about half as fast wherever the stick's write speed is the limit.

**Is the desktop usable during S2?** `guest/latency.sh` samples (one every
second when nothing blocks it; fewer samples = the probe itself was stuck).
Idle on the same stick before S2: 4 KiB read 11 ms, 4 KiB write + fsync
27 ms, a 1–8 MiB file 27 ms (p50).

| Run | Samples / S2 time | 4 KiB read p50 / p95 / max | 4 KiB write + fsync p50 / p95 / max | 1–8 MiB file read p50 / p95 / max |
|---|---|---|---|---|
| good, checksum | 39 / 222 s | 26 ms / 97 ms / **16 s** | 31 ms / **15.8 s** / 16 s | 72 / 747 / 747 ms |
| cheap, checksum | 65 / 1114 s | 152 ms / 2.0 s / **68 s** | 0.5 s / **87 s** / **128 s** | 0.8 / 2.6 / 2.6 s |
| cheap, journal | 556 / 2154 s | 231 ms / 1.2 s / 3.0 s | 1.9 s / 6.0 s / 15.8 s | 58 ms / 1.9 s / 5.9 s |
| cheap USB 2, checksum | 68 / 2499 s | 372 ms / 4.5 s / **200 s** | 1.2 s / **188 s** / **199 s** | 1.0 / 6.8 / 6.8 s |
| cheap USB 2, checksum, hotzone 16 MiB (first 25 %) | 130 / 762 s | 206 ms / 3.3 s / 9.8 s | 3.8 s / 8.5 s / 21 s | 216 ms / 2.3 s / 8.6 s |
| cheap USB 2, checksum, `--use-directio` (first 33 %) | 37 / 997 s | 79 ms / 2.5 s / 3.0 s | 0.2 s / **183 s** / **365 s** | 303 / 566 / 566 ms |
| cheap USB 2, journal (first 25 %) | 107 / 1128 s | 545 ms / 3.9 s / 5.0 s | **6.2 s** / 18 s / **34 s** | 158 ms / 1.4 s / 3.2 s |
| cheap USB 3, checksum, hotzone 16 MiB | 507 / 990 s | 234 ms / 778 ms / 4.5 s | 0.46 s / 1.7 s / 6.9 s | 28 ms / 324 ms / 2.6 s |
| good, journal | 264 / 316 s | 49 / 105 / 896 ms | 127 ms / 311 ms / 1.6 s | 14 / 79 / 359 ms |

What this means for the screens:

- **Checksum mode with the default hotzone freezes the desktop.** The
  default hotzone here is 617 MiB (`overlay segment lengths`: 1,263,904
  sectors). Any `fsync` that touches the stick waits until the whole
  hotzone is written: 16 s on a good stick, 1.5–2 min on a cheap one, over
  3 min on USB 2 (the maxima match one hotzone's write time). Saving a file,
  the wizard writing its state, a browser profile: each can hang that long.
  The progress bar also moves only once per hotzone (the first line after
  68 s on a cheap stick, 182 s on USB 2, then jumps of 8 %).
- **A small hotzone fixes that.** With 16 MiB (checksum) or the journal's
  own ~15.5 MiB hotzone (31,696 sectors, limited by the 16 MiB keyslot area),
  the worst `fsync` falls to 16–21 s and the typical one to 2–4 s; reads of
  programs and documents stay under 2 s at p95. Sluggish but usable: the
  wizard's questions (decision 3) can be answered while S2 runs, and the
  progress bar moves every few seconds.
- `--use-directio` changed nothing (same rate, same minute-long stalls).
- A 16 MiB hotzone did not slow checksum mode on USB 2 (2.55 MB/s for the
  first 25 % against 2.6 MB/s with the default hotzone).
- Screenshots during S2 couldn't judge responsiveness: the guest blanked the
  display after the idle timeout, so only the measured I/O latency above is
  used.

**The latency probe slows S2.** Its 4 KiB write + `fsync` every second
forces a flush each time. Without it (`NOPROBE=1`) the journal run on the
cheap USB 3 stick did the first 34 % in 550 s, **4.8 MB/s** instead of
3.8 MB/s: a full run of about 28.6 min, about **25 min** for the shipped
root. A user answering the wizard's questions syncs far less often than once
a second, so the table's times are upper bounds and the no-probe figure is
closer to what a user sees.

**Over 30 minutes: what would cut it.** In journal mode (item 1, R2) the
cheap USB 3 stick is at 25–31 min for the shipped root (without/with the
probe) and the cheap stick on USB 2 at about 68 min.

| Change | Tested? | Effect |
|---|---|---|
| Smaller shipped root | projected (the data pass rate is flat across the run, so time scales with size) | allocated + 1 GiB = 6.71 GB: cheap USB 3 journal 25–31 min; allocated + 256 MiB = 5.95 GB: **22–28 min**. USB 2: 61 min. |
| `--hotzone-size 16M` | yes (checksum only) | cheap USB 3: −11 % (990 s against 1114 s) and no more freezes; USB 2: same rate. Journal mode already has a ~15.5 MiB hotzone (the journal's size). |
| `--use-directio` | yes | none |
| Resilience `checksum` | yes | half the time of journal, but ruled out by R2 (item 1, torn blocks) |
| A larger LUKS2 keyslot area at build (`--luks2-keyslots-size 64M`, a 64 MiB journal) | no | little to gain: the journal data pass took almost exactly twice the checksum one (2056 s against 2 × 1002 s), so the double write, not flushing, sets the time. Needs a new header layout at build. |
| Re-encrypt only used space | not proposed | not provably safe (rule given in the brief) |

No setting brings a cheap stick in a USB 2 port under 30 min in journal
mode: it writes every block twice, and 2 × 6.71 GB at 5 MB/s is 45 min of
writes alone. **Proposal (untested):** detect the port before S2. The helper
reads the stick's USB link speed (`/sys/bus/usb/devices/<dev>/speed`: 480 =
USB 2, 5000 or more = USB 3; the guest here reported 5000). If it is 480, the
Check screen (screen 4), which restarts the PC anyway, says "This stick is
in a slow USB port. Securing it will take about an hour here, or 5–30
minutes in a USB 3 port (often blue). You can move it now, while Flint
restarts." Moving the stick during that restart costs nothing; moving it
during S2 is an interruption (safe, but it restarts).

**Verdict: CONFIRMED with changes.** Times (journal mode, shipped root): a
good USB 3 stick **about 5 min**, a cheap USB 3 stick **25–31 min**, a cheap
stick on USB 2 **about 68 min** (over the 30-minute bar; mitigation: the USB 2
notice above and the smaller root). The desktop stays usable in journal
mode: `fsync` p50 0.13 s on a good stick, 1.9 s on a cheap one, 6 s on USB 2;
starting programs and opening documents stays under 1.5 s at p95 on every
stick. Checksum mode with the default hotzone, as the design wrote it,
**froze** the desktop for 16 s to over 3 min at a time; that's moot with
journal mode. The progress bar moves every few seconds in journal mode.
After it reaches 100 %, 18 s (good) to about 100 s (cheap) still follow.
Real sticks could not be tested (QEMU throttling stands in for them, with
the measured figures and sources above).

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
| none, **256 GiB** stick | — | — | P4 273,264,148,480 B, btrfs 273,247,371,264 B, `sgdisk -v` "No problems found"; both `sgdisk` calls rc 0; the same sizes after a reboot | clean |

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

**Verdict: CONFIRMED** (32 GiB with every cut point; 256 GiB and the 64 GiB control stick of item 6 grown without cuts, G2–G7 in 5–10 s).

## Item 6: counterfeit sticks (HO-13)

**Setup.** `mkfake.sh` builds each fake from the re-encrypted stick without
copying it: the "real flash" is a qcow2 overlay of `reenc-done.qcow2` sized to
the real capacity, exported with `qemu-nbd --cache=none`, and a device-mapper
table on top claims 64 GiB. `t-fake.sh NAME CASE design|stride` attaches it as
the usb-storage stick, runs both read-only probes, then phase G with the chosen
G2 probe (`guest/grow.sh`), restarts and runs `verify.sh`.

- `design` = G2 as §4.5 writes it: a read at every 256 MiB boundary from `E`
  (end of P4) compared with 3 reference offsets (0, P4, P4 + 16 MiB), plus the
  blank check every 16 MiB. G7 = the sentinels as written.
- `stride` = the replacement tried here (`guest/capacity-probe.py stride`):
  the **same reads as the blank check** (4 KiB every 16 MiB), but every
  512 B sector read is compared with hashes of every sector of three 16 MiB
  reference windows (disk start, LUKS2 header, first ciphertext). Because the
  stride equals the window size, at least one sample of each wrap period lands
  inside each window, whatever the wrap modulus. No extra reads; 0.4–2.4 s here.

| Fake (claims 64 GiB) | G2 design | G2 stride (read-only) | Phase G with design | Phase G with stride | Data after restart |
|---|---|---|---|---|---|
| `wrap16x4`: 16 GiB shown 4 times (HO-13 as written) | **counterfeit** (wrap at 16 GiB) | counterfeit | not grown, screen 9 | not grown, screen 9 (G2 stride: alias at 17,181,966,336 = 2 MiB, 464 reads, 2.2 s) | clean |
| `oddwrap`: 12 GiB + 100 MiB, wrapping | **ok** (tail "dirty") | **counterfeit** (alias at 14.6 GB = 1.63 GB) | **grown to 64 GiB; G7 sentinels "ok"** | not grown | **design: DAMAGED** (9 file-set files, 31 `/usr` files bad, scrub 30 uncorrectable); stride: clean |
| `limbo`: 16 GiB real, the rest reads zeros and drops writes | ok (tail blank) | ok (tail blank) | G7: counterfeit (48 of 55 sentinels lost), btrfs not grown | the same: G2 ok (tail blank), G7 counterfeit (48 of 55 lost), btrfs not grown | clean |
| `genuine64`: a real 64 GiB stick (control) | ok, blank | ok, blank | grown: P4 67,105,718,272 B, btrfs 67,088,941,056 B, `sgdisk -v` no problems | grown, the same sizes; G7 ok (55 sentinels) | clean |

**What happened on `oddwrap`.** Real fakes don't all wrap at a power of two
(the firmware maps whatever flash it has). G2's wrap check only looks at
256 MiB boundaries, so a 12 GiB + 100 MiB wrap never lines up with a
reference offset. G7 then writes 55 random blocks at every 1 GiB of the
mapper beyond btrfs: each lands on a different real place, so each reads back
correctly and G7 says "ok", but those places are **inside the image and the
root filesystem** (the stick wraps into them). The sentinels themselves did
the damage: 30 uncorrectable btrfs checksum errors and 40 unreadable files
after the restart, before anything else wrote to the new space. (`grow.sh`
then also grew btrfs; the design would leave a "dirty" tail to the
background cleaner, which on this stick would wipe the whole root through the
wrap. Either way the stick is lost.) In setup that means screen 8 at best, or
a user whose personal files later land on aliased blocks.

**Verdict: FAILED** as written: the design's G2 misses a wrap whose modulus
is not a multiple of 256 MiB, and G7's sentinels then write into the image.
**Proven alternative:** the stride probe in G2 (same reads as the blank check,
compare every sector with hashes of three 16 MiB reference windows). It
caught `oddwrap` and `wrap16x4`, passed the genuine 64 GiB stick, and kept the
data clean. Keep G7 as written: it is what catches `limbo` (writes dropped),
and once G2 has excluded wrapping, its writes land beyond the image.

## Item 7: two sticks from one image attached at start-up (HO-17)

**Setup.** `t-twostick.sh`. Every stick is a qcow2 overlay of the
re-encrypted base, so all share the image's LUKS UUID, `/boot` ext4 UUID,
ESP serial and btrfs fsid, as two real sticks from one image do. Each
stick's `grub.cfg` carries `hx.img=<name>` on the kernel command line, so
the guest can tell **whose kernel** started; the USB serials (`HXSTICK1` =
the first stick named, `HXSTICK2` = the second) tell whose root, `/boot` and
ESP are mounted.

- `grown`: re-encrypted (password A), then phase G (G4: new disk and
  partition GUIDs; G5: fstab by PARTUUID), as a finished stick is in the
  design.
- `grown2`: the same, re-encrypted a second time with its own volume key and
  password B (a second user's finished stick).
- `grown2u`: `grown2` after the "own IDs" step (`t-twostick.sh uniq`,
  usb-creator-and-distribution.md §7 step 2 for what boot uses): new LUKS
  UUID (`cryptsetup luksUUID --uuid`), new `/boot` UUID (`tune2fs -U`), and
  every reference rewritten: `/boot/grub/grub.cfg` (`rd.luks.uuid`, `search
  --fs-uuid`), the ESP's `EFI/BOOT/grub.cfg` stub, the root's
  `/etc/default/grub.d/20-flint-root.cfg` (nothing else under `/etc` names
  either ID; the initramfs takes the LUKS UUID from the command line, so it
  needs no rebuild). The ESP serial is left: once fstab uses PARTUUID nothing
  looks it up.
- `fresh`: as shipped (factory key slot, `rd.luks.key` on the command line).

Both sticks attached, UEFI, the firmware's boot order first one stick,
then the other. The harness types the first stick's password, then the
other's, and records what the running system came from.

| Sticks | Firmware starts | Kernel from | Unlocked / root, `/boot`, ESP | Verdict |
|---|---|---|---|---|
| `grown` + `grown2` (same IDs) | `grown2` | **`grown`** | `grown2` with B / all `grown2` | **mixed**: the other stick's kernel and initramfs |
| `grown` + `grown2` | `grown` | — | a password was taken, then the spinner for 7 min | **did not boot** (reruns below) |
| `fresh` + `grown` (same IDs) | `fresh` | `fresh` | key file / all `fresh` | consistent |
| `fresh` + `grown` | `grown` | **`fresh`** (with its `rd.luks.key` command line) | `grown` with A / all `grown` | **mixed** |
| `grown` + `grown2u` (own IDs) | `grown` | `grown` | `grown` with A / all `grown` | consistent |
| `grown` + `grown2u` | `grown2u` | `grown2u` | `grown2u` with B / all `grown2u` | consistent |
| `fresh` + `grown2u` | `fresh` | `fresh` | key file / all `fresh` | consistent |
| `fresh` + `grown2u` | `grown2u` | `grown2u` | `grown2u` with B / all `grown2u` | consistent |

**Why it mixes.** The ESP stub finds `/boot` with `search.fs_uuid <boot
UUID>`, and GRUB takes the first match in its own device order, not the
disk it started from. So whichever stick the firmware starts, GRUB may load
the other stick's `grub.cfg`, kernel and initramfs. Then the initramfs
waits for `rd.luks.uuid`, which both sticks carry: `/dev/disk/by-uuid/<LUKS
UUID>` points at whichever stick udev handled last (after boot it pointed at
the stick that was *not* the root in all 3 shared-ID boots that came up), so
the prompt may belong to either stick. Partition GUIDs (G4) don't help: on
finished sticks fstab found the right `/boot` and ESP in every boot, but
GRUB and the unlock never look at them.

What a mixed boot does: it runs one stick's root with the other's kernel
and initramfs. Once the two sticks are on different kernel versions (one
updated, one not), the root has no modules for the running kernel. Kernel
updates are written to the `/boot` that fstab mounts (the right one), so
the stick that started never gets them while the other stick is attached.
Nothing was corrupted in these runs.

**Rerun** (the same two finished sticks rebuilt, plus two fresh sticks; Esc
on a stuck boot shows the console):

| Sticks | Firmware starts | Result |
|---|---|---|
| `grown` + `grown2` | `grown` | booted, but **`grown`'s kernel with `grown2`'s root**, unlocked with B: the firmware's choice did not decide which stick ran |
| `grown` + `grown2` | `grown2` | **did not boot**: 4 typed passwords (A twice, B twice), spinner, then the PC was back in the firmware (a reboot) |
| `grown` + `grown2` | `grown` | **did not boot**: after 7 min still at `Please enter passphrase for disk Flint root (luks-cb98…)` on the console |
| `grown` + `grown2` | `grown2` | **did not boot**: back in the firmware again |
| `fresh` + `fresh` | stick 1 | booted with the key file, **root from stick 1, `/boot` and ESP from stick 2** (fstab by UUID before G5) |
| `fresh` + `fresh` | stick 1 | booted, all stick 1 |

Taken together: with shared IDs, two finished sticks started cleanly in
**none of 6 starts** (2 mixed, 4 never reached the desktop with either
password within 7 min). With its own IDs a stick started cleanly in 4 of 4.
The harness typed the first stick's password twice, then the other's twice,
45 s apart: a user who types their own password repeatedly does no better,
because the prompt may belong to the other stick. Two fresh sticks start
(both hold the factory key), but setup's first writes to `/boot` can land on
the other stick.

**btrfs with the same fsid twice.** With one stick running, the other
stick was unlocked and mounted as a user would (clicking it in the file
manager). Kernel 6.12 mounted it with a **temporary fsid** (`BTRFS: device
/dev/mapper/hxother using temp-fsid 4bb6e14f-…`), 64 MiB was written to each
and read back after dropping caches, and both scrubs found 0 errors. Same
btrfs fsid does not corrupt anything.

**Order of the "own IDs" step.**

- It protects the stick that has it, whatever the other stick is: a stick
  with its own IDs started correctly next to a finished stick and next to a
  fresh one, in both firmware orders. So it is enough that every stick runs
  it once, during its own setup.
- It must run **before setup writes anything to `/boot` or the ESP** (S4's
  initramfs rebuild, the `rd.luks.key` removal), so that those writes and the
  step itself go to this stick. It must find this stick's `/boot` and ESP
  through the disk that holds the unlocked root (the LUKS device's parent,
  by device number), never by UUID and never through the mounted `/boot`: on
  two fresh sticks the mounted `/boot` came from the other stick (rerun).
- It must not run while S2 is in progress: `cryptsetup luksUUID` writes the
  LUKS2 header, which S2 holds. Before S2 (phase A, as UC §7 step 2 says)
  nothing personal exists yet, so a crash inside the step costs at most a
  rewrite of the stick.
- Order inside the step (proposal; the step's own crash windows were not
  cut here): (1) write the new `/boot` UUID into the ESP stub as `search
  --fs-uuid --set=root NEW || search --fs-uuid --set=root OLD`; (2) `tune2fs
  -U NEW` on the unmounted `/boot`; (3) `luksUUID --uuid` and, in the same
  `/boot` `grub.cfg` write (temp file + rename), `rd.luks.uuid=NEW`;
  (4) `20-flint-root.cfg`; (5) `install-bootloader --self --force` for the
  BIOS core, which embeds the `/boot` UUID; (6) the C2 test reboot proves the
  new IDs. The window between (3)'s two writes is the one B10 worries about;
  before S2 it costs a rewrite, not data.

**Verdict: FAILED** as written (§8.6 keeps the LUKS and `/boot` UUIDs per
build; HO-17's condition "the first stick's password unlocks it and `/`,
`/boot`, ESP are all the first stick's" failed in 6 of 6 starts of two
finished sticks). **Proven alternative:** decision B10's fallback, UC §7
step 2 as tested here (new LUKS UUID and `/boot` UUID, every reference
rewritten; ESP serial not needed once fstab uses PARTUUID): 4 of 4 starts
clean, next to a finished stick and next to a fresh one, both firmware
orders. Run it in phase A before S2, on the stick found through the unlocked
root, before setup writes to `/boot`. Not tested: the step's own crash
windows, the BIOS (CSM) path, and two sticks attached *during* an update
(HO-17's UP-6 part).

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

**Verdict: CONFIRMED.** (Times on slow sticks: see "Extra A" below.)

Notes for the design:

- `keyctl` is not in the M2 image yet (HO §8.4 already lists `keyutils`). The
  helper can also read the key without it (`guest/keyring.py`, the raw
  `keyctl(KEYCTL_SEARCH/READ)` syscall), which avoids a package if wanted.
- HO §4.3 P2 already says the helper must not unlink the entry (decisions
  C13); this test never unlinked it.

## Extra A: the keyring read on a slow stick (`t-slowboot.sh`)

**Why.** P2 relies on systemd-cryptsetup's keyring cache, which lives 150 s
after the last typed attempt. On a slow stick, the time from the unlock to
the moment the setup helper reads the cache grows. If it passed 150 s, every
first start after an interruption would ask for the password twice (P2's
fallback), and an automatic resume (item 1, round 2) would wait for the user.

**Setup.** `t-slowboot.sh NAME PROFILE` boots an overlay of `base.img`
(release command line) with the stick throttled **from power-on**, including
the profile's stalls (`hctl.py stalls`), types the password once, and reads
from the guest: when systemd-cryptsetup finished, when `hx-keyring.service`
(`KeyringMode=shared`, `After=local-fs.target`) read the cache, when
`multi-user.target`, `graphical.target` and the first session were reached.
These three runs used the **first, harsher flash model** (see item 2: every
write under 1 MiB charged as a random write), so they are an upper bound.

| Profile | Unlocked at (s after power-on)¹ | Keyring read | First session | Read, s after unlock | Session, s after unlock |
|---|---|---|---|---|---|
| flash-good | 34.7 | 44.4 | 48.5 | 9.7 | 13.8 |
| flash-cheap | 35.6 | 59.5 | 65.1 | 23.9 | 29.5 |
| flash-cheap-usb2 | 35.3 | 76.0 | 89.8 | 40.7 | 54.5 |

¹ Dominated by when the harness typed (it waits 40 s); the useful numbers are
the two right-hand columns.

The cache held one entry that opened the user's slot in all three runs.

**Verdict: CONFIRMED, with margin.** Even on the slowest stick the read comes
55 s (session) after the unlock, under 40 % of the 150 s lifetime. The design
should still read the cache as early as possible: `flint-setupd` reads it once
when it starts at boot (P1), not when the wizard first asks for it, because
the wizard starts after the session and a resumed S2 slows everything (item
2).

## Extra B: a password typed at the prompt that does not unlock (`t-flake.sh`)

**Why.** In earlier rounds some restarts sat at the Plymouth prompt after the
harness had typed the password. If Plymouth or systemd-cryptsetup lost a
correctly typed password, users would see it too.

**Setup.** `t-flake.sh fl base.img 8`: 8 boots of a fresh overlay, a
screenshot 14 s after power-on (just before typing), one typing, and on a
failure a screenshot, Escape, and up to two more typings.

**Result.** 7 of 8 unlocked on the first typing. Boot 3 did not: its
screenshot at the moment of typing (`flake-fl-3-prompt.png`) still shows GRUB
"Loading initial ramdisk …", so the keys were sent before the prompt existed
and went nowhere; the next screenshot shows the prompt with an empty box, and
one more typing unlocked it. The host was heavily loaded at the time (load
average 14–17, four VMs of two agents).

**Verdict: no product fault found.** Every miss seen is keys typed before the
prompt was drawn, which a person doesn't do. The harness now checks for the
agent before each retype (round 2) and the scripts retry a lost first boot.
Keys typed into Plymouth *while* it starts are not buffered; that is
Plymouth's behaviour and needs no design change.

---

## Changes the design needs

For each change: the document, the section, and the replacement wording.
"HO" is `docs/design/first-boot-handover.md`, "UC" is
`docs/design/usb-creator-and-distribution.md`. Ordered by how much each one
matters. The evidence is in the item named.

### 1. Re-encrypt in journal mode (item 1 round 3, decision R2)

**HO §4.4 S2, the command block:** replace `--resilience checksum` with
`--resilience journal`.

**HO §4.4 S2, the `--resilience checksum` bullet, replace with:**

> - **`--resilience journal`** (decision 2, changed by W0.3). Checksum mode
>   "requires that the device sector write is atomic"; W0.3 simulated a torn
>   4 KiB write at 16 points of S2: in checksum mode the torn block decrypted
>   to random bytes after recovery every time (8 of 8), in journal mode it was
>   restored every time. Journal mode writes every block twice, so it takes
>   about twice as long on a slow stick (§6). Its hotzone is limited by the
>   journal to about 15 MiB, which keeps the desktop usable while S2 runs.

**HO §4.4 S4:** delete "The design copes with a torn sector through check S4
below." from the S2 bullet (journal mode restores it; the scrub stays as the
check after an interruption).

**HO decision 2 (top of the document), replace with:**

> 2. **The securing step uses the safe mode (`journal`) and checks the stick
>    afterwards only if it was interrupted.** The fast mode (`checksum`) loses
>    any block a stick tears when the power goes (W0.3); journal mode is about
>    twice as slow on a slow stick (5 min on a good USB 3 stick, 25–31 min on
>    a cheap one) and keeps the desktop smoother.

**HO "Summary" point 4:** "`checksum` resilience" → "`journal` resilience";
"up to about 35 minutes for a cheap stick in a USB 2 port" → "up to about 30
minutes for a cheap USB 3 stick, about an hour for a cheap stick in a USB 2
port (§6)".

**`docs/decisions.md` B7, replace the second and third bullets with:**

> - Re-encryption uses `--resilience journal` (W0.3: checksum mode loses torn
>   blocks; R2).
> - Measured (W0.3, QEMU throttled to measured stick speeds): about 5 min on a
>   good USB 3 stick, 25–31 min on a cheap USB 3 stick, about 68 min on a
>   cheap stick in a USB 2 port.

**`docs/decisions.md` R2 row, Decision and Reason columns:** "**Switched to
journal** | W0.3 (HO-3, simulated torn writes): in checksum mode the torn
block was garbage after recovery in 8 of 8 cuts; scrub only sees it when
btrfs uses the block; journal mode restored it in every cut".

**`docs/build-plan.md` W0.3 row:** "`cryptsetup reencrypt --resilience
checksum`" → "`cryptsetup reencrypt --resilience journal`".

### 2. A cut in S2's last minutes locks the user out (item 1): the key-less finisher

**HO §4.4, after S3, add:**

> **S3a. Finish a re-encryption that was cut after its data pass (initramfs).**
> After the data pass, cryptsetup 2.7 wipes the old keyslots (a multi-pass
> wipe, then about 600 MB over the reencrypt keyslot area) *before* it writes
> the header without the `online-reencrypt-v2` requirement. A pull or power
> cut in that window (18 s on a good stick, about 100 s on a cheap one, more
> on USB 2) leaves a header that no password opens: activating a device with
> the requirement needs the old volume key, and its keyslot is gone or half
> wiped. All data is already under the new key. So while setup mode is armed
> the initramfs runs `flint-luks-finish` before `cryptsetup-pre.target` on
> every start. It reads the LUKS2 JSON and acts only when the requirement is
> set, the one data segment is identical to the `backup-final` segment, and
> that segment's digest has a luks2 keyslot. It then writes what cryptsetup
> would have written: only that digest's keyslots, the one data segment, no
> requirement, `seqid + 1`, both header copies with fresh checksums, and
> zeroes in the dropped keyslot areas. It needs no key and changes nothing in
> any other state. (W0.3: `tools/exp/handover/guest/luks-finish.py`, proven
> in 7 real-image boots and 5 synthetic cuts.) Report the order to
> cryptsetup upstream; if upstream drops the requirement before wiping the
> old slots, the finisher becomes a no-op.

**HO §8.2, add a bullet:**

> - `95flint-luks-finish` (setup builds; removed with the factory key by the
>   housekeeping): installs `python3` (or a small C helper),
>   `/usr/lib/flint/luks-finish` and `flint-luks-finish.service`
>   (`DefaultDependencies=no`; `After=` and `Requires=` the root partition's
>   device unit; `Before=cryptsetup-pre.target`; `WantedBy=sysinit.target`;
>   a condition on the setup marker). See §4.4 S3a.

**HO §5, add a row after "S2 mid-way":**

> | S2 after the progress bar reached 100 % (old keyslots being wiped, last header writes) | requirement still set; old password slot gone or half wiped; no password opens it | normal entry: the initramfs finisher (S3a) completes the header, then the password prompt | S3 finds no requirement and a new segment-0 digest: record `reencrypted`, run S4 |

**HO §4.4 S2, "Progress" bullet, add:**

> `--progress-json` reaches 100 % before cryptsetup is done: the wipe of the
> old keyslots and the last header writes follow (18 s on a good stick, about
> 100 s on a cheap one, about 3–4 min on USB 2). From 100 % until the command
> exits the wizard shows "Finishing securing…", not "done".

### 3. S3 misses a cut while the new keyslot is being added (item 1)

**HO §4.4 S1, first bullet, replace with:**

> - Read the salt of the digest bound to segment `0` (the entry of `digests`
>   whose `segments` contains `"0"`) from `luksDump --dump-json-metadata` and
>   record it as `vk_digest`.

**HO §4.4 S3, replace the table with:**

> | Header shows | Meaning | Helper runs |
> |---|---|---|
> | a mandatory requirement starting `online-reencrypt` | re-encryption is in progress | `⟨pw⟩ \| cryptsetup reencrypt --resume-only --key-file - --progress-json --progress-frequency 1 P4` |
> | no such requirement; the digest bound to segment `0` still has salt `vk_digest`; a luks2 keyslot belongs to a digest bound to no segment | S2 was cut after adding its new keyslot, before its re-encryption metadata | `cryptsetup luksKillSlot -q P4 <n>` for each such keyslot, then S2 again (S2's `--key-file -` refuses to run with two active keyslots) |
> | no such requirement; the digest bound to segment `0` still has salt `vk_digest`; one keyslot | re-encryption never started | S2 again |
> | no such requirement; the digest bound to segment `0` has another salt | re-encryption finished, the state file is behind | record `reencrypted` |
>
> Compare the digest bound to segment `0`, never "is there a new digest": a
> new, unbound digest exists from the first seconds of S2, while every block
> is still under the factory key.

### 4. Two sticks from one image (item 7, HO-17, decision B10)

**HO §8.6, replace the section with:**

> ### 8.6 Identities (decision 5, changed by W0.3/HO-17)
>
> What changes per stick, in phase A before the proof boot: the LUKS UUID and
> the `/boot` ext4 UUID (A3 step 3a), and in phase G the GPT disk GUID and
> the four partition GUIDs (G4); fstab finds `/boot` and `/boot/efi` by
> PARTUUID.
>
> | ID | Changed? | Why |
> |---|---|---|
> | LUKS UUID | yes, A3 step 3a | the initramfs unlocks `rd.luks.uuid`; with two sticks from one image it may prompt for, or open, the other stick (W0.3: 0 of 6 clean starts) |
> | ext4 `/boot` UUID | yes, A3 step 3a | the EFI stub finds `/boot` with `search --fs-uuid`; GRUB loaded the other stick's kernel and initramfs in 2 of the 3 shared-ID starts that came up |
> | FAT serial | no | nothing looks it up once fstab uses PARTUUID |
> | btrfs fsid | no | Linux 6.12 mounts a second btrfs with the same fsid under a temporary fsid (W0.3: both written and scrubbed clean); spares made by Back up Flint get new ones anyway |
>
> Remaining risk: two *fresh* sticks plugged in together at the first start
> may mix (W0.3: one start mounted the other stick's `/boot`). A3 step 3a
> therefore works on the disk that holds the unlocked root, never on what a
> UUID or the mounted `/boot` points to. The help page still says "start with
> one Flint stick plugged in".

**HO §4.2 A3, add before step 4 (the initramfs rebuild):**

> 3a. **Give this stick its own IDs** (UC §7 step 2, adopted after HO-17).
>     Find this stick as the parent disk of the unlocked root's LUKS device
>     (by device number); its `/boot` and ESP are partitions 3 and 2 of that
>     disk. In this order: (1) write the ESP stub to search the new `/boot`
>     UUID, falling back to the old one (`search --fs-uuid --set=root NEW ||
>     search --fs-uuid --set=root OLD`); (2) `tune2fs -U NEW` on the unmounted
>     `/boot`; (3) `cryptsetup luksUUID --uuid NEW P4`, then rewrite
>     `rd.luks.uuid` and `search --fs-uuid` in `/boot/grub/grub.cfg` (temp
>     file + rename); (4) `/etc/default/grub.d/20-flint-root.cfg`; (5)
>     `install-bootloader --self --force` (the BIOS core embeds the `/boot`
>     UUID). The proof boot then proves the new IDs. Nothing personal exists
>     yet: a crash between (3)'s two writes costs a rewrite of the stick. This
>     step runs before S2, because `luksUUID` writes the header S2 holds.

**`docs/decisions.md` B10, replace "Decided" with:**

> - **Decided (changed by W0.3, HO-17 failed):** setup gives each stick its
>   own LUKS and `/boot` IDs in phase A, before the proof boot and before any
>   personal data exists (HO §4.2 A3 step 3a, UC §7 step 2). Phase G still
>   gives new partition-table IDs, and `/boot` and the ESP are found by them.
>   The btrfs fsid stays (Linux mounts a duplicate under a temporary fsid).
>   Back up Flint gives spares fully new IDs (F7).

**HO note 9 (top) and UC note 3:** "decision 5 stands" / "is narrowed for v1
to new GPT GUIDs" → "decision 5 is extended by HO-17 (W0.3): the LUKS and
`/boot` IDs also change, in phase A (§8.6)".

**`docs/design/backup.md` §11.4** is right once this change is made ("each
stick's GRUB finds its own `/boot` by its unique UUID") — today it is not.

### 5. Counterfeit sticks (item 6)

**HO §4.5 G2, replace the "Wrap check" bullet with:**

> - **Wrap check (stride probe).** Hash every 512-byte sector of three 16 MiB
>   reference windows: the start of the disk, the start of P4 (the LUKS2
>   header) and P4 + 16 MiB (the first ciphertext). Then read 4 KiB every
>   16 MiB from `E` to the disk end (the same reads as the blank check) and
>   look each 512-byte sector up in those hashes. A hit means the stick wraps:
>   it's counterfeit. Because the stride equals the window size, every wrap
>   period puts at least one sample inside each window, whatever the modulus.
>   A read error counts the same. (W0.3: caught a 12 GiB + 100 MiB wrap that
>   the 256 MiB check missed and whose G7 sentinels then destroyed the root;
>   1.6–3.7 s on a 64 GiB fake.)

and "A 128 GB stick needs about 7,600 reads, 10–20 s on USB 2." → "A 128 GB
stick needs about 7,600 reads, 10–20 s on USB 2; the wrap check uses the same
reads."

**HO §10 HO-13, add to Steps:** "Also a wrap whose modulus is not a multiple
of 256 MiB (for example 12 GiB + 100 MiB shown as 64 GiB)."

### 6. Times, progress and the USB 2 port (item 2)

**HO §6, replace the "Securing time" paragraph and table with:**

> **Securing time** (W0.3, journal mode, the shipped root of about 6.7 GB,
> QEMU throttled to measured stick speeds; the lower figure is without the
> test's once-a-second `fsync`, the upper with it):
>
> | Stick and port | Securing | Whole setup, start to desktop |
> |---|---|---|
> | Good USB 3 stick in a USB 3 port | about 5 min | about 12–15 min |
> | Cheap USB 3 stick, USB 3 port | 25–31 min | about 35–40 min |
> | Cheap stick in a USB 2 port | about 1 hour (68 min with the test's `fsync`) | about 1 hour 15 min |
>
> "Whole setup" adds this document's earlier estimates for the other steps.
> After the bar reaches 100 % securing still needs 20 s (good stick) to
> 2 min (cheap stick) to finish (§4.4 S2).

**HO §6, the last paragraph, replace with:** "The wizard shows `eta_ms` from
`--progress-json` once 2 % is done. Before that it shows "about 5–30 minutes"
(USB 3) or "about an hour" (USB 2 port)."

**HO §6 screen 4 (Check), add to the words, shown only when the stick's USB
link is 480 Mbit/s:**

> "This stick is in a slow USB port. Securing it will take about an hour
> here, or 5–30 minutes in a USB 3 port (often blue). You can move it to
> another port now, while Flint restarts."

**HO §4.2 A3, add to the last step (before the proof restart):** "Read the
stick's link speed from `/sys/bus/usb/devices/<dev>/speed` (the USB device
above the root's disk) and pass `slow_port=true` to the wizard when it is
480." *(Proposal, not tested.)*

**`docs/build-plan.md` §8.1 / HO §8.1 step 1 (root size):** consider
allocated + 256 MiB instead of + 1 GiB: 5.95 GB instead of 6.71 GB, about
11 % less securing time (W0.3 item 2). The cleaner and the grow give the
space back on every stick bigger than the image.

### 7. The keyring read (extra A)

**HO §4.3 P2, add after the first paragraph:**

> The helper reads the cache once, when it starts (P1), and keeps the
> passphrase in locked memory until phase G ends; it does not wait for the
> wizard to ask. On the slowest sticks measured the session starts 55 s after
> the unlock, and a resumed S2 slows everything further; the cache lives
> 150 s.

**HO §8.4, `hooks/20-services.sh` bullet:** "enable `flint-setupd`
(D-Bus-activated, guarded by `A`)" → "enable `flint-setupd` so that
`flint-setup.target` starts it at boot (it stays D-Bus-activatable),
guarded by `A`".

### 8. S4's keyslot number (item 3)

**HO §4.4 S4, replace the first bullet with:**

> - one keyslot, with the pinned argon2id parameters. Read its number from
>   `luksDump`: after P4 and S2 it is `0` (re-encryption creates the new slot
>   in the first free number), not the user's old `1`. Re-encryption resets
>   the slot's priority to `normal`; if the password design wants `prefer`,
>   run `cryptsetup config --priority prefer --key-slot <n> P4` here.

**`docs/build-plan.md` W0.3 row:** "The surviving keyslot number after
`--key-slot 1` is recorded" → "The surviving keyslot number is recorded: 0
in the design's flow (P4, then S2)".

### 9. Old-key copies in remapped flash (item 4)

**HO §9, after the moments table, add:**

> Re-encryption rewrites every logical block (W0.3 item 4: 0 of 1,900,544
> data blocks unchanged, no old key material in the header), but a USB stick
> writes each block to a fresh flash page, so ciphertext under `VK0` can
> survive in remapped pages that no software can reach. Only the image and
> the language/keyboard choice can be there, because nothing personal is
> written before `reencrypted` (rule 1, §4.6).

### 10. Build checks (items 5 and 8)

**HO §8.4, "Add to `config/packages`" bullet, add:** "A build hook fails the
build if `sgdisk` or `keyctl` is missing from the image: the M2 image had
neither, and G4 fails without `sgdisk`." (Or drop `keyutils`: W0.3's
`guest/keyring.py` reads the cache with the raw `keyctl` syscall.)

### 11. Tests (§10)

**HO-1, Steps:** add "Throttle as W0.3 does (`tools/exp/handover/env.sh`
`flash-*`: sequential speed, a cost of one 128 KiB write per request, and 2–4
s stalls every 30 s); report the time after 100 % and the `fsync` latency
during S2."

**HO-3, Steps:** add "Simulate torn writes as W0.3 does (`t-syn.sh`: tear the
first 4 KiB block of the cut write) and compare that block's plaintext after
recovery, because scrub only sees blocks btrfs uses. Add 10 reboots
(`systemctl reboot`) during S2: W0.3 saw one shutdown hang over 5 min (in
checksum mode) in 3."

**HO-17, Pass:** add "Also two fresh sticks: `/`, `/boot` and the ESP must be
one stick's."
