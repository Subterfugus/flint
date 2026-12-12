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
went on, without ALLOW_EXPIRING_KEYS. build-info: see section 10.

### 9. By hand, release image as it is, uefi, one VM (from 12:24)
Question: does it go from "Choose your language" to the desktop, does an app from
the App Store install, and does it start again with one password?
Stick: `out/vm/rel-stick.qcow2` (32 GB on top of the image). Screenshots
`out\screenshots\final-pass\r-*`. Stop: signed in after the restart. Budget: 40 min.

## Now / Next
Now: section 9.
Next: test-tools.sh and export-image.sh, then the report.

## Open
- `grub-common.service` (Debian's) does nothing Flint needs (`recordfail` isn't
  used), but empties and rewrites `grubenv` at every start. A power cut in that
  moment could leave it empty; GRUB then can't count failed starts until
  `install-bootloader` makes the file again. Worth switching off in the next
  change of the image (not done here: it would need the whole round again).
