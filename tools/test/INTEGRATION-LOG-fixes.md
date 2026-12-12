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
Budget: 5 hours (started 06:20, so ends 11:20) and 6 image builds.

Counts: builds 1, smoke runs 2 (each one VM start).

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

## Now / Next
Now: run 2 (section 5) in uefi.
Next: stage-2 check 56 in uefi; then 14 in uefi; then agent A's list.
