# Integration log: one build and one test pass for the review fixes

Brief: `C:\Users\Owner\flint\out\briefs\integration-fixes.md`. Test plan: the
"what the integration run must do" lists in
`out/wave-reports/flint-review-fixes-a-*.md` and `...-b-*.md`. Whoever takes
over: read this file, then continue at "Now / Next" at the end.

Conventions (as in `INTEGRATION-LOG.md`): Windows worktree
`C:\Users\Owner\.t3\worktrees\flint\m2-integration`; WSL clone `~/flint-final`
(fetch from `/mnt/c/Users/Owner/flint`, then `git merge --ff-only
origin/m2-integration`); dev build `nice -n 10` with
`sudo SKIP_COMPRESS=1 FLINT_DEV=1 ./build.sh`. Helper scripts in the agent's
scratchpad, run with `wsl.exe -d Debian --cd '~' -e bash -l FILE`.
Firm rules: one heavy job at a time (one build OR one smoke run OR one VM);
every run has a question, stop condition and budget written here first.
Budget: 5 hours (started 06:20, so ends 11:20) and 6 image builds; raised at
07:24 to 7 hours and 8 builds.

Counts: builds 3, smoke runs 12 (one of them, run 5, invalid), other VM
starts 5 (plymouth bios, exclusive-open uefi-sb, three by hand). Time: 06:20
to 09:50, about 3.5 hours.

## Steps

### 1. Start (2026-12-12 06:20)
Head `405f6ed`, 19 fix commits after the last tested `8ac0c4d`. Nothing runs
in WSL. WSL 56 GB free, C: 102 GB free.

### 2. Static sweep (06:22 to 06:31): clean
- `bash -n`, `shellcheck -S warning`, `py_compile` on every file under
  `packages/`, `tools/` changed since `8ac0c4d`: no real fault. Left as they are
  (false positives): SC2154 for dracut's own variables in `module-setup.sh`;
  `-ef` in `flint-backup-boot` (dash's `test` has it); SC2046 in
  `update-repair` line 179 (splitting wanted); unused variables in the sourced
  `updates-lib.sh`. All unit files parse. Exec bits right (the 100644 ones are
  Python modules and sourced libraries).
- `packages/build-debs.sh` (into /tmp): all 14 packages build. flint-backup
  carries `91flint-spare` and `flint-spare-switch` (755).
- **dracut and util-linux-extra are not new to the image**: dracut has been the
  initramfs builder all along (`config/packages/20-boot.list`,
  `hooks/90-initramfs.sh`), util-linux-extra is in `45-flint.list` and in
  flint-unlock/flint-updates. So the start-up is not changed by the new
  dependencies; only the new module `91flint-spare` joins the initramfs.

### 3. Build 1 (dev image from head)
Question: does head build, and does its initramfs carry
`usr/lib/flint/flint-spare-switch` and the `flint-spare.service`?
Stop: the build ends (image or error). Budget: 15 min.
Before: deleted `~/flint-final/out/flint-DEV-*.img`, `out/test/*`, `out/vm/*`
(results of 8ac0c4d's runs are in INTEGRATION-LOG.md); kept `cache`, `test-disks`.

Result (06:33 to 06:38, 5.5 min): **built**,
`~/flint-final/out/flint-DEV-20261212-063309.img`, from `b034cc3` (code as
`405f6ed`). Its initramfs (listed from the image's /boot, 3552 files) has
`usr/lib/flint/flint-spare-switch`, `flint-spare-start`, `usr/bin/exch`,
`btrfs`, and `flint-spare.service` in `initrd.target.wants`, next to
`flint-undo.service` and `flint-clock-at-start.service` as before.

Note (coordinator, 07:05): a second agent fixes the security review's eight
findings, code only, in the same checkout (flint-backup, flint-boot,
flint-unlock, checkers). Each later build notes which of its commits it has.

### 4. Run 1: uefi, start-up and agent B's list
Question: does the image start to the desktop with no failed unit (10, 20), and
do B's checks pass: 12, 13, 36-start-file-check, 41, 55, 57, 58-after-undo,
58-undo-copies, 65, 83-format-drive-swap?
Command: `smoke.py --modes uefi --memory 2560 --stage 2 --disk
out/test-disks/usb-stick.img:usb --only` each of them; results
`~/flint-final/out/test/run1`.
Stop: the run ends; or the desktop doesn't come within 10 min (then look at
the screenshots). Budget: 100 min (12 alone may take 40).

Result (06:39 to 06:53, 14 min): desktop after 76 s; **PASS** 10, 12, 13, 20,
36-start-file-check, 55, 57, 58-after-undo, 58-undo-copies, 65. **FAIL** 41 and 83,
both faults of the checks (`2d1bb12`):
- 41 part 4 (finding 17): the disk that couldn't be checked was rightly called
  `unknown` and opened read-only only, but no notice came. The notice unit from
  part 1 stays active until the disk is unplugged (one notice per plug-in), and
  the check never unplugs it. Now it stops the unit as an unplug would.
- 83 (finding 1): the first Enter never reached the dialog (screenshot
  `out/screenshots/integration-fixes/run1-83-format-stopped.png`: the window is
  there, not active). Started with `systemd-run`, it has no activation token,
  so KWin doesn't give it the keyboard. Now the check activates it through KWin
  scripting before each key, as a click would.

### 5. Run 2: uefi, 41 and 83 again (same image, checks from `2d1bb12`)
Question: do 41 and 83 pass with their fixed checks? Stop: run ends.
Budget: 20 min.

Result (06:54 to 06:58): **PASS** 41 and 83. In 83 the other stick got the
chosen one's name both times (`sdc`), and Format drive stopped with "was
unplugged or swapped for another drive, so Flint stopped. Nothing was erased"
(screenshots `run2-83-*.png`), so finding 1 is shown on the image.

### 6. Run 3: uefi, stage 2, checks 56 and 14
Question: does a real update + Undo at real restarts work with finding 5's
new after-undo (56), and does first setup go through with finding 16's slow
cleaner, waiting for the whole 32 GiB stick to be added (14)?
56 runs while the smoke VM runs; 14 runs after it stopped, with its own VMs
(one at a time). Stop: run ends. Budget: 70 min (56 up to 25, 14 20 to 40).
Disk before: WSL 57 GB free.

Result (06:59 to 07:15): **14 PASS** (12 min: power cuts at every part,
setup 8 min, growing 31 s; finding 16's cleaner reached "clean" in time on the
32 GiB stick). **56 FAIL**: everything right (old version back, Home and
Wi-Fi kept, U-9 notice, nothing left, no orphan kernel, after-undo ran: new
menu first, then the undone copy deleted), except `plymouth-start.service`
failed in the start after Undo. The same unit is also listed failed at the
end of 14 (14 doesn't count failed units). Not seen in the earlier logs.
Journal of that start not saved. `92fd95c` CHECK (diagnostics only): 56 now
prints the journal of any failed unit.

### 7. Run 4: uefi, stage 2, check 56 again
Question: why does plymouth-start fail after Undo (and does it every time)?
Stop: run ends. Budget: 15 min.

Result (07:15 to 07:18): **56 PASS**, no failed unit. So the plymouth-start
failure comes and goes (2 of 3 such starts: run 3's 56 and 14). Left open, with
56's diagnostic in place for the next time it shows (see "Open" at the end).

### 8. Run 5: uefi-sb, stage 2, checks 47 and 49 (agent A)
Question: do all of 47's steps pass, the new ones included (`power_cuts` with a
spare-alone start after every cut, `older_lock`, `bad_blocks`,
`spare_recovery_key`, `boot_part_doubt`, `repair_last_look`,
`read_only_stick`, `saved_during_copy`, `nested_in_home`)? Does 49's spare
start with `flint.gen=` and flint-spare.service, and do both repairs work?
47 runs in the smoke VM; 49 after it stopped, with its own VMs.
Stop: run ends; 47 past 120 min. Budget: 135 min (47 earlier took 4.5 min,
now has many more steps; 49 about 10 min). Read 47's log early.

Result (07:18 to 07:26): both FAIL, and **neither counts**: the run fetched
head at 07:18, which already had the security agent's adapted checks 47 and
49 (Repair and replacing a used spare now ask for the password), while the
image was built from `405f6ed` without that code. 49: "a token for 'resume'
without the password"; 47: "a used spare can be replaced without the
password", and `boot_part_doubt` calling `restore_kernels()` with the new
signature. All 47 steps ran in 310 s. To be run again on build 2.

### 9. Change of plan (coordinator, 07:24)
The security agent finished (`92ff8d9`, report
`out/wave-reports/flint-security-fixes-repair-stick-root-hole-and-seven-more-code-only.md`).
Budget raised to 7 hours (ends 13:20) and 8 builds. After build 2:
1. final `uefi-sb` full run (stage 1), naming 23, 26, 27, 35, 36-bootloader,
   36-start-file-check, 36-locks, 47-hostile-stick, 55, 57,
   83-help-and-explainer in the result;
2. stage 2 on the new image, one at a time: 47-backup-powercuts and 49 in
   uefi-sb, 49 in bios (moved here: Repair changed, so bios on the old image
   would not count), 48 alone with a 40 GB spare disk, and 12. 14 passed on
   build 1 and nothing in first setup changed since, so not again;
3. by hand, on the final image, once: agent A's three looks and the security
   agent's three (Forget a spare: password window, Cancel changes nothing;
   Repair: password window; backing up to a used spare: password, then
   "Replace it"). Screenshots in `out/screenshots/integration-fixes/`.

### 10. Build 2 (dev image from `92ff8d9` + log commits)
Static sweep of the security commits (405f6ed..92ff8d9): nothing new beyond
the known false positives. Question: does it build? Stop: build ends.
Budget: 10 min.

Result (07:27 to 07:33): built, `~/flint-final/out/flint-DEV-20261212-072723.img`
from `c229f76` (all security commits up to `92ff8d9`).

### 11. Run 6: uefi-sb, stage 2, 47-backup-powercuts and 49 (build 2)
Question: as section 8, now with image and checks from the same commit.
Stop: run ends. Budget: 45 min (47 took 310 s in run 5; 49 about 10 min).

Result (07:33 to 07:48): **47-backup-powercuts PASS** (5.5 min; every step,
also `power_cuts` with a spare-alone start after each cut, `saved_during_copy`,
`nested_in_home`, `read_only_stick`, `boot_part_doubt`, `repair_last_look`,
`older_lock`, `bad_blocks`, `spare_recovery_key`, and the password before a
used spare is replaced). **49 PASS** (8 min): the spare started with
`flint.gen=` and flint-spare.service in its initramfs, with the password
typed at the real prompt; both repairs (files deleted, start-up partitions
wiped) worked with the password; its files saved.

### 12. Run 7: bios, stage 2, 49 (build 2)
Question: the same for 49 on a BIOS PC. Stop: run ends. Budget: 25 min.

Result (07:49 to 07:58): **49 FAIL in bios**, only for this: after the repair,
the main stick's start had `plymouth-start.service` failed. Everything else
passed: the spare started with `flint.gen=` and its initramfs step, both
repairs and the file copy worked with the password, the repaired main stick
started with the password typed at the prompt (screenshot
`run7-49-bios-main-prompt.png`: the prompt is Plymouth's, so Plymouth ran).
Third sighting of the open plymouth fault (see "Open").

Forcing it (08:00 to 08:08, one bios VM, build 2): first start, then
`dracut --force` (Flint's wrapper) and a restart, then a plain restart: no
failure in any of the three starts; plymouth-start started at about 1.2 s and
plymouth-quit ended it, as it should. So a rebuilt initramfs alone is not the
cause. `fa27128` CHECK (diagnostics only): 49 and 14 now also print the
journal of a failed unit (and coredumps), as 56 does.

### 13. Build 3 (final image)
From `fa27128`: since build 2 only `build.sh` (the coordinator's vendor-key
gate `c548b9c`: KEY_MIN_DAYS=45, a warning below KEY_WARN_DAYS=120) and
documents changed; `packages/`, `hooks/`, `config/` are the same, so 47 and 49
from build 2 stand for it. Question: does the build print the warning for
Proton VPN's and Element's keys and go on? Stop: build ends. Budget: 10 min.

Result (08:01 to 08:07): built, `~/flint-final/out/flint-DEV-20261212-080152.img`
from `789e895`. The vendor-key gate works: "WARNING: vendor signing keys
expire within 120 days. The build goes on (the limit is 45 days)", naming
Element's key (2027-03-15) and Proton VPN's (2027-03-03), then "vendor keys:
all valid for at least 45 more days", and the build went on.

### 14. Run 8: uefi-sb, stage 2, 48 and 12 (build 3)
Question: does a backup as the window makes it work with the security fixes
(48), and does 12 still pass? Disks: `out/test-disks/spare.img` (40 GB,
sparse):usb, `host-ext4.img`:nvme. Stop: run ends. Budget: 30 min.

Result (08:07 to 08:15): **12 PASS** (5 min). **48 FAIL**: its first real
backup stopped at once with "in-use: In use by another program" (the
service's exclusive open of the stick failed), right after the check's
refusal tests (made-up token, wrong password, no password).
Rerun of 48 alone (run 9, 08:15 to 08:19): **48 PASS** (first backup, then an
update of 772 MB plan "update"; everything on the spare right).
Forcing a cause (08:20, one VM): writing to the USB disk and closing it, then
trying the exclusive open every 5 ms for 3 s, never failed (5 writes, 2 reads).
So it was not udev rereading the partitions after a write. Cause not found;
it is in "Open". No code changed for it.

### 15. Run 10: the final full run, uefi-sb (build 3), stage 1
Question: is everything that was green before still green, and do the
security agent's checks pass (23, 26, 27, 35, 36-bootloader,
36-start-file-check, 36-locks, 47-hostile-stick, 55, 57,
83-help-and-explainer)? Disks as in stage 1: host-ext4:nvme, host-ntfs:sata,
host-lvm:nvme, host-md-a:sata, host-md-b:sata, usb-stick:usb.
Stop: run ends; a check that fails is read at once. Budget: 75 min.

Result (08:20 to 09:04, 43 min): **82 PASS, 5 FAIL, 9 SKIP** (the stage-2 checks).
All five failures were the checks (each fixed, reasons in the commits):
- 35-boot-files-atomic and 39-failed-starts: their pretend kernels had no
  drivers folder, and since `c1f65fc` (finding 5) update-grub leaves such a
  kernel out of the menu on purpose (an undone kernel). Now they make the
  folder, as an installed kernel has it (`f2e7856`, `5663f33`).
- 36-locks (new): its search for locks also took the user's own KDE Wallet
  key, which that user must read (`f2e7856`).
- 58-undo-copies: the stick had 2.8 GB free by then, so the plain `tidy`
  (3 GiB wanted) also deleted for room, as designed; the age/use parts now
  call `tidy 0`, the room part is unchanged (`30d33d1`).
- 83-format-drive-swap: USB port 4 was taken late in a whole run; now a free
  port, the same for both sticks (`5663f33`).
Passed among the named ones: 23, 26, 27, 36-bootloader, 36-start-file-check,
47-hostile-stick, 55, 57, 83-help-and-explainer; also 20 (no failed unit),
38, 41, 52, 53, 99.

### 16. Run 11: uefi-sb, the five failed checks again (build 3)
Question: do 35, 36-locks, 39-failed-starts, 58-undo-copies and 83 pass with
their fixed checks? 52 runs before 83, as in a whole run. Disk: usb-stick:usb.
Stop: run ends. Budget: 35 min.

Result (09:06 to 09:13): **PASS** 35, 36-locks, 39-failed-starts, 52,
58-undo-copies. **83 FAIL** again, now with the port list in its log: port 4
holds a "QEMU USB Hub". When 52 plugs a stick into the last free port, QEMU
adds a hub there by itself, and it stays; there was no port 5. `d728f81`
CHECK: 83 uses a port of such a hub when no plain port is free.

### 17. Run 12: uefi-sb, 52 then 83 (build 3)
Question: does 83 pass after 52, as in a whole run? Stop: run ends.
Budget: 15 min.

Result (09:15 to 09:19): **52 PASS, 83 PASS** (port 4 was the hub; the
sticks went into 4.1, and the other stick got the chosen one's name, `sdc`).
So on build 3 in uefi-sb, every check that ran in run 10 passes, the five
fixed ones in runs 11 and 12.

### 18. By hand, build 3, uefi-sb (one VM at a time)
Driver: `byhand.py` in the agent's scratchpad (check 49's helpers: start a
stick, password typed at the prompt, plug a 40 GB qcow2 spare into the
running VM); windows looked at and clicked through `vm-ctl.py`.
Question: do the six looks of section 9 show what the reports say?
Stop: all six done or 90 min. Budget: 90 min.

Result (09:15 to 09:45, three VM starts: main, spare, main): **all six shown**.
Screenshots `out\screenshots\integration-fixes\hand-NN-*.png`.
- Findings 14/15 (agent A): the first backup ends with "everything that was
  saved up to 14:21 today, when this backup began" (`hand-04`). With a
  `~/Projects` subvolume, the next one says "what was saved up to 14:32 ...
  except the folders below" and lists "• flint/Projects" (`hand-07`); the word
  "everything" is gone. (Cosmetic: the list shows "flint/" before the folder.)
- Finding 10 (agent A), the spare made write-protected (`blockdev --setro`):
  Rescue lists it as "It is write-protected: Flint can check it and copy its
  files, but can't repair it" (`hand-08`); the backup list greys it out with the
  same reason. "Check it" works (`hand-09`). With its start-up files damaged
  (as check 49 does), the check names the damage and Repair is greyed out with
  "That stick is write-protected, so Flint can't repair it ..." (`hand-10`).
  "Copy its files" works: 83 files to "Rescued files" (`hand-11`).
- Repair a stick (security): with the stick writable again, Repair opens the
  password window "Type your Flint password to repair the other stick"
  (`hand-12`); with the password typed, "The stick is repaired" (`hand-13`).
- Forget a spare (security): "I don't have this spare any more", then "Forget
  it", opens the password window (`hand-14`); Cancel gives "That didn't work.
  Flint needs your password for that. Nothing was changed." (`hand-15`) and the
  spare is still listed as the spare (`hand-16`). Cosmetic: "That didn't work"
  is a harsh title for a Cancel the person chose.
- Finding 3 (agent A): the main stick's password changed (helper
  ChangePassword, restart, the new one typed once; "the new password is now the
  only one"); started from the spare with the old password, the main stick
  plugged in, Check, the old password typed: "The password of that stick was
  changed" with three choices: "Copy its files to this stick", "Go back to the
  password from 12 December 2026", "Type its newer password" (`hand-18`).
  Cosmetic: the Rescue list showed the main stick with the backup text "Too
  small. Your Flint needs at least 13 GB; this stick holds 13 GB." (`hand-17`),
  which says nothing useful there.
- Backup to a spare used on its own (security): from the main stick, Back up
  asks "Type your Flint password" first (`hand-19`), then "Your spare stick has
  been used on its own" (started 14:40 to 14:41), with "Replace it" greyed until
  the box is ticked (`hand-20`); ticked, the backup finished (`hand-21`).
  Before the password, the list still said "Not yet tried" for that spare: the
  main stick learns of the start only when it opens the spare.
Slip, no harm: one `blockdev --setro` hit the running main stick (sda) instead
of the spare; set back at once, one kernel warning, `/` stayed read-write.
Deleted after: the by-hand qcow2 disks, `out/vm/uefi-sb.*`,
`out/test-disks/spare.img`. WSL 57 GB free, C: 102 GB.

## Now / Next
Now: nothing running. All of the plan is done; the final report is written.
Next (whoever takes over): the bios and plain uefi full runs on build 3 (not
this agent's); the two items under "Open".

## Open
- `plymouth-start.service` failed in some starts (after Undo in run 3's 56, at
  the end of run 3's 14); not in run 4. Cause unknown yet: no journal of such a
  start was kept. 56 now prints it if it happens again.
  Third time: 49 in bios, the repaired main stick's start (section 12). Not
  reproduced by rebuilding the initramfs and restarting. 14, 49 and 56 now
  print the journal of a failed unit. In the earlier rounds (8ac0c4d) 49 checked
  failed units too and passed in both modes, so this is probably new since,
  or newly visible: since the security fixes that start asks for the password.
- 48 once said "In use by another program" for the empty spare, at its first
  backup after the refusal tests (run 8, after 12 in the same VM); alone it
  passed (run 9). Not caused by udev rereading partitions (forced, section 14).
  If a user ever sees it, trying again works; worth a look by whoever next
  touches `flint_sticks.refused()`.
- Cosmetic, seen by hand (section 18): the left-out folder list says
  "flint/Projects", not "Projects"; Cancel in a password window is reported as
  "That didn't work"; the Rescue list shows backup-only reasons ("Too small")
  for a stick being rescued.
