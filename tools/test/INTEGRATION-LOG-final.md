# Integration log (final pass: three wording fixes, three-mode run, release image)

Brief: `C:\Users\Owner\flint\out\briefs\final-pass.md`. Started 2026-12-12 09:48.
Budget: 4 hours (until 13:48), 3 image builds. WSL clone `~/flint-final`;
WSL has 12 threads and 14 GB since this morning. Whoever takes over: read this,
then go on at "Now / Next" at the end.

## Steps

### 1. Wording fixes (09:50 to 10:05), code only
- Left-out folders: "Projects", not "flint/Projects" (the window takes the
  person's own name off; another account's folder keeps its name).
- Cancel in the password window: back to the page they were on, nothing said.
  The service looked for `polkit.dismissed`, which was not in the answer the
  previous agent saw.
- Rescue list: "Too small ..." is its own field (`too_small`), shown only in the
  lists of sticks to back up to.
- No check looked at the window, so a small new one, `47-backup-window`: the
  real window off screen with made-up answers, one assertion for each.

### 2. The boot-splash fault: the evidence so far (10:00)
- Flint's "this start was good" logic (`boot-ok`) looks only at the sign-in
  screen or the session being up for 2 minutes; nothing in `packages/` reads
  failed units except the hardware report. So a failed splash unit never counts
  as a failed start. Only checks look at it: 20, 49, 56 (14 prints it).
- None of the three failing starts left a journal (the runs since have none
  with a failure), so whether it is the crash of `session-flake` is not shown.
  Left open here; if one of the runs of step 4 has it, its journal is printed.

### 3. Run A: one VM (uefi-sb, dev image 080152 with the two new files)
Question: what does polkit really answer after Cancel, after three wrong
passwords, and with no password window at all; and does 47-backup-window pass?
Stop: all four answers seen. Budget: 12 min.

Result (09:51 to 09:53): all seen. Plasma's window gives "no" without
`polkit.dismissed` after Cancel and after three wrong passwords alike (it says
"Authentication failure, please try again" each time), and "it could be asked"
(is_challenge) only when no window can be shown. So the new code is right: the
first two go back quietly, the last one is said. **47-backup-window PASS.**

### 4. Build 1 (dev image) from head
Question: does it build, and does `check_vendor_keys` warn about Proton VPN's and
Element's keys and go on? Stop: build ends. Budget: 12 min. WSL 57 GB free.

Result (09:52 to 09:59): built, `~/flint-final/out/flint-DEV-20261212-095255.img`
from `f9ef83b`. The warning names Element's key (2027-03-15) and Proton VPN's
(2027-03-03), then "vendor keys: all valid for at least 45 more days"; the build
went on.

### 5. Runs uefi-sb, uefi, bios: the whole smoke test (stage 1), build 1
Question: does every ordinary check pass in each mode, and if
`plymouth-start.service` fails somewhere, what does its journal say?
Disks: host-ext4:nvme, host-ntfs:sata, host-lvm:nvme, host-md-a:sata,
host-md-b:sata, usb-stick:usb. 2560 MB, `nice`, one mode at a time.
Stop: each run ends by itself; more than 90 min in one mode: stop and think.
Budget: 50 min each. Commands: `smoke.sh`, output `~/flint-pass-full-MODE.out`,
results `~/flint-final/out/test/full-MODE`.

- **uefi-sb** (09:59 to 10:46, 47 min): **everything passed**, nothing failed;
  88 passed; 9 skipped: the 8 stage-2 checks, and 54, which is for uefi only. 47-backup-window
  ran in it. No `plymouth-start` failure.

- **uefi** (10:46 to 11:28, 42 min): 87 passed, 9 skipped (the 8 stage-2
  checks, and 38, which is for uefi-sb only), **1 failed: 39-failed-starts**, "GRUB
  didn't count the first start". The CHECK's fault: its read of `grubenv` gave
  "invalid environment block" (so no value), and the next start's count was 2,
  so GRUB had counted. Debian's `grub-common.service` ("Record successful boot")
  writes that file anew at about 7 s of every start, and `grub-editenv` empties it
  first. Shown directly: reading while `grub-editenv unset recordfail` runs in a
  loop fails with the same words (2 of 376 reads). Now 39 reads again after a
  failed read; no good read in 5 tries is still a failure.

### 6. Run uefi-39: that one check again, uefi, build 1
Question: does 39-failed-starts pass with the fixed read? Stop: run ends.
Budget: 12 min.

Result (11:29 to 11:33): **39-failed-starts PASS.** So in uefi too, every check
that applies passes on build 1 (the fix is in the check, not in the image).

### 7. bios, the whole smoke test (11:33 to 12:17, 44 min)
**Everything passed**: 86 passed, none failed, 11 skipped (the 8 stage-2 checks;
38 for uefi-sb only, 54 for uefi only, 42 has nothing to look at on a BIOS PC).
`plymouth-start` did not fail in any start whose checks look at it, in any mode.

| build 1 (`flint-DEV-20261212-095255.img`) | passed | failed | skipped |
|---|---|---|---|
| uefi-sb | 88 | 0 | 9 |
| uefi | 87, and 39 in its rerun: 88 | 0 (1 before the check was fixed) | 9 |
| bios | 86 | 0 | 11 |

Step 6's document sentences are written with this (own commit).

### 8. Build 2: the release image
`sudo FLINT_DEV=0 SKIP_COMPRESS=1 nice -n 10 ./build.sh`, no ALLOW_EXPIRING_KEYS.
Question: does it go on with the key warning, and is build-info free of
FLINT_TEST_ONLY? Stop: build ends. Budget: 15 min. WSL 57 GB free.

Result (12:17 to 12:23): built, `~/flint-final/out/flint-20261212-121716.img`
from `bbac5f2` (8.6 GB, 5.1 GB used). The same warning for the two keys, then it
went on, without ALLOW_EXPIRING_KEYS. build-info, read on the
running stick: `FLINT_DEV=0`, commit `bbac5f2`, no `FLINT_TEST_ONLY`.

### 9. By hand, release image as it is, uefi, one VM (from 12:24)
Question: does it go from "Choose your language" to the desktop, does an app from
the App Store install, and does it start again with one password?
Stick: `out/vm/rel-stick.qcow2` (32 GB on top of the image). Screenshots
`out\screenshots\final-pass\r-*`. Stop: signed in after the restart. Budget: 40 min.

Result (12:24 to 12:45), **all seen**: from "Choose your language" to the desktop in
about 6 1/2 minutes; the space check says "All space is available" (`/` is 30 GB).
KMines installed from the App Store (with the password) and runs. Restart from the
Start menu, one password, the desktop again, KMines still there and runs. Signal
opens. No failed unit in the first start on the desktop. Not done by hand here: Wi-Fi,
sound, Back up Flint, the rescue, updates (the dev image's checks cover those that a VM can).

Found, and not fixed (a fix would change the image):
- **App Store, first opening on a new stick:** the first page says "Unable to load
  applications. Please verify Internet connectivity", though the internet works,
  and stays so until the store is closed and opened again; search works meanwhile.
  Opened at 12:31:07, about 95 s after the desktop came; the lists arrived only then
  (Flathub's 12:31:13 to 12:31:15, Debian's 12:31:40) and the open page doesn't look
  again. Not the clock fault of before: `flint-app-catalog` ran properly at 12:29:51.
- **The plain text password prompt** (known from some BIOS starts) came once in
  uefi too, at the restart that tries the new password. It took the password
  (`r-08-prompt-b.png`). The later starts had the picture.
- **The boot-splash fault, with its journal**, see section 10.

### 10. The boot-splash fault: answered (12:41, then the checks)
It came by itself in the restart of section 9 (`r-33` to `r-36`):
`plymouth-start.service` failed with `Result=core-dump`, plymouthd (pid 397) ended by
signal 11 (SEGV) at 37.6 s of the start. That is 0.5 s after the main system took
over and 2.4 s before anything told it to quit. The sign-in went on as usual.
**The same crash as in `tools/exp/session-flake/RESULTS.md`**: same signal, same place
(main system, before `plymouth quit`), there in 14 of 90 starts of an image that had
no flint-unlock, flint-boot, flint-updates or flint-backup yet. So those don't cause it.
What isn't shown: there is no stack trace, and the three earlier failed starts left
no journal, so for those three it is the best reading, not proof.

So it no longer counts in checks 20, 49 and 56 (`lib/failed-units.sh`, reason written
there): only `plymouth-start`, and only when it ended by signal 11 or 6 with a core
dump. 14 only prints failed units. `boot-ok` never looked at it: no code changed.

Proof (dev image, `lib/failed-units.sh` as committed, real plymouthd started and ended by
hand in the VM): ended by SEGV and by ABRT: check 20 passes and says why; ended by KILL:
check 20 **fails**; the SEGV crash plus another failed service: check 20 **fails**.
- Run `prove` (uefi, stage 2, 12:47 to 12:50): 20 and **56 PASS** with the new text; my
  own proof script was wrong (it started a unit that was still "active") and ran again in
- Run `prove2` (uefi-sb, stage 2, 12:50 to 13:00): 20 PASS, the proof as above, and
  **49 FAIL**, for another reason: section 11.

### 11. Check 49: "In use by another program", a fault in the code (13:00 to 13:06)
49 stopped in its last step, when the second of two jobs in a row was refused with
`in-use`. It is the open point of the round before (48, run 8). **Cause found:** the
service opens each stick exclusively for a moment both when it lists the sticks (its
background look) and when a job begins. The end of a job makes the next status question
start a look, so a job that begins at once can collide with Flint's own look.
Measured (two VMs, empty spare; first a try of 60 jobs whose pause kept the two
opens 100 ms apart and so showed nothing): one look holds the stick about 0.7 ms;
150 jobs one right after the other: **6 refused with the old file, 0 with the new**.
Fixed in `flint-backupd` (`7c66fd7`): a job waits for a look that is under way.
A person could meet it too, rarely; trying again worked.

**The fix is NOT in build 1 or build 2.** It is tested on build 1 with that one file
copied in (below), not in a built image.

Run `fix49` (uefi-sb, stage 2; that patched stick; from 13:08): question: do
47-backup-window, 48 and 49 pass with the fixed file? Stop: run ends. Budget: 20 min.

Result (13:07 to 13:19): **47-backup-window, 48 and 49 PASS**. In two of 49's starts
plymouthd crashed by itself (signal 11): noted, not counted, and the desktop came. So
the crash still happens in starts after a repair, as seen before.

### 12. Release tools (13:06 to 13:08)
- `tools/release/test-tools.sh`: "Everything as it should be."
- `tools/export-image.sh` on build 2 as it was built: stops at once, "... .img.zst is
  missing. Build again without SKIP_COMPRESS=1." Expected: step 5 builds without it.
- So the image was compressed by hand with build.sh's own settings (`zstd -T0 -9`, 5.3 GB)
  and export ran to its end: `out/release/flint-20261212-121716/` has three parts,
  the list, the bill of materials, the checkers and the card. It ends with "there is no release key
  yet, so this can't be signed" and "Next: tools/sign-release.sh". **That is the
  expected place to stop**: the key is the owner's. Nothing was signed or published.
  It also reminds of decision O8 before a public page.

### 13. Counts and what is kept
Image builds: 2 of 3 (dev, release). Smoke runs: 7 (three whole modes; uefi-39, prove,
prove2, fix49). Other VMs: 6 (run A, the release image by hand, four for section 11).
09:48 to 13:25. Kept in `~/flint-final/out`: the dev image (build 1), the release image
(build 2) and `release/flint-20261212-121716/` (unsigned). Deleted: all test disks of
this round, and the older tests-only release image `flint-20261212-053248.img`.

## Now / Next
Now: nothing runs. The round is closed for builds 1 and 2.
Next, for whoever builds the next image: it must be built from head, because build 2
lacks the in-use fix (`7c66fd7`). Consider the first two points of "Open" for the same
build, then one whole mode, 48, 49 and first setup on it.

## Open
- App Store's first page on a new stick (section 9). Idea: fetch the lists right
  after the first sign-in, or ship them in the image.
- `grub-common.service` (Debian's) does nothing Flint needs (`recordfail` isn't
  used), but empties and rewrites `grubenv` at every start. A power cut in that
  moment could leave it empty; GRUB then can't count failed starts until
  `install-bootloader` makes the file again. Worth switching off in the next
  change of the image (not done here: it would need the whole round again).
